"""An emulated EV3 brick speaking the communication protocol.

System commands work on an in-memory file system; direct commands are
assembled into a byte code image and executed by the simulator (so they
are validated exactly like on the brick); the user program runs in the
simulator in a background thread.  Used by "impactor --emulator" and the
test suite to exercise Impactor without hardware.
"""

import hashlib
import io
import posixpath
import struct
import threading
import time

from .. import isa
from ..vm import VM, VMError, _s8
from . import ev3com as C

SYS_ROOT = "/home/root/lms2012/sys"


class ProgramVM(VM):
    """User program: timers follow the wall clock, blocking waits yield."""

    def __init__(self, image):
        self.t0 = time.time()
        super().__init__(image, stdout=io.StringIO())
        self.ops["TIMER_READY"] = self._timer_ready
        self.busy = False

    @property
    def clock_ms(self):
        return (time.time() - self.t0) * 1000.0

    @clock_ms.setter
    def clock_ms(self, v):
        pass

    def step(self):
        self._start = self.ip
        return super().step()

    def _timer_ready(self):
        buf, off = self.par()
        target = struct.unpack_from("<I", buf, off)[0]
        if target > self.clock_ms:
            self.ip = self._start          # re-execute later (BUSYBREAK)
            self.busy = True


class DirectVM(VM):
    """Executes one direct command in the command slot."""

    def __init__(self, brick, code, nglobals, nlocals):
        body = bytes(code) + bytes([isa.OPCODES["OBJECT_END"][0]])
        img = b"LEGO" + struct.pack("<IHHI", 28 + len(body), isa.BYTECODE_VERSION, 1, nglobals)
        img += struct.pack("<IHHI", 28, 0, 0, nlocals) + body
        super().__init__(img, stdout=io.StringIO(), max_steps=100000)
        self.brick = brick
        self.slot = 2
        self.ops["MEMORY_READ"] = lambda: self._memory(False)
        self.ops["MEMORY_WRITE"] = lambda: self._memory(True)
        self.ops["FILE"] = self._file
        self.ops["PROGRAM_START"] = self._program_start
        self.ops["PROGRAM_STOP"] = self._program_stop
        self.ops["PROGRAM_INFO"] = self._program_info
        self.ops["UI_READ"] = self._ui_read
        self.ops["COM_GET"] = self._com_get

    def _memory(self, write):
        prg = self.g16() & 0xFFFF
        obj = self.g16() & 0xFFFF
        off = self.g32() & 0xFFFFFFFF
        size = self.g32() & 0xFFFFFFFF
        buf, aoff = self.par()
        vm = self.brick.programs.get(prg)
        if vm is None or vm.halted:
            return
        ram = vm.globals if obj == 0 else vm.locals if obj == 1 else None
        if ram is None:
            return
        for k in range(size):
            if write:
                if off + k < len(ram):
                    ram[off + k] = buf[aoff + k]
            else:
                buf[aoff + k] = ram[off + k] if off + k < len(ram) else 0

    def _file(self):
        cmd = self.g8()
        sub = isa.SUBNAMES[4][cmd]
        if sub != "LOAD_IMAGE":
            raise VMError("emulator: FILE %s not supported" % sub)
        self.g16()
        name = self.gstr()
        data = self.brick.fs.get(self.brick.norm(name))
        handle = 0
        if data is not None:
            self.brick.images.append(data)
            handle = len(self.brick.images)
        self.p32(len(data) if data else 0)
        self.p32(handle)

    def _program_start(self):
        prg = self.g16()
        self.g32()
        handle = self.g32()
        self.g8()
        if 1 <= handle <= len(self.brick.images):
            self.brick.start(prg, self.brick.images[handle - 1])

    def _program_stop(self):
        prg = self.g16()
        self.brick.stop(prg)

    def _program_info(self):
        cmd = self.g8()
        sub = isa.SUBNAMES[5][cmd]
        if sub == "GET_STATUS":
            prg = self.g16()
            vm = self.brick.programs.get(prg)
            self.p8(0x10 if vm is not None and not vm.halted else 0x40)
        else:
            for _ in isa.SUBCODES[5][sub][1]:
                self.par()

    def _string_result(self, s):
        n = self.g8()
        buf, off = self.par()
        data = s.encode()[:max(n - 1, 0)] + b"\0"
        buf[off:off + len(data)] = data

    def _ui_read(self):
        cmd = self.g8()
        sub = isa.SUBNAMES[0][cmd]
        if sub == "GET_VBATT":
            self.pf(7.95)
        elif sub == "GET_LBATT":
            self.p8(87)
        elif sub == "GET_FW_VERS":
            self._string_result("V1.10E-emu")
        elif sub == "GET_OS_VERS":
            self._string_result("Linux emulator")
        else:
            for _ in isa.SUBCODES[0][sub][1]:
                self.par()

    def _com_get(self):
        cmd = self.g8()
        sub = isa.SUBNAMES[14][cmd]
        if sub == "GET_BRICKNAME":
            self._string_result("EV3-emulator")
        else:
            for _ in isa.SUBCODES[14][sub][1]:
                self.par()


class FakeBrick:
    def __init__(self):
        self.fs = {}
        self.dirs = {SYS_ROOT, posixpath.dirname(SYS_ROOT) + "/prjs",
                     posixpath.dirname(SYS_ROOT) + "/apps", posixpath.dirname(SYS_ROOT) + "/tools"}
        self.handles = {}
        self.images = []
        self.programs = {}
        self.lock = threading.RLock()
        self.next_handle = 1
        self.thread = threading.Thread(target=self._runner, daemon=True)
        self.thread.start()

    @staticmethod
    def norm(path):
        if not path.startswith("/"):
            path = posixpath.join(SYS_ROOT, path)
        return posixpath.normpath(path)

    # -- programs -------------------------------------------------------------
    def start(self, prg, image):
        with self.lock:
            try:
                self.programs[prg] = ProgramVM(image)
            except VMError:
                self.programs.pop(prg, None)

    def stop(self, prg):
        with self.lock:
            vm = self.programs.get(prg)
            if vm is not None:
                vm.halted = True

    def output(self, prg=1):
        vm = self.programs.get(prg)
        return vm.out.getvalue() if vm else ""

    def _runner(self):
        while True:
            busy = True
            with self.lock:
                for vm in list(self.programs.values()):
                    if vm.halted:
                        continue
                    vm.busy = False
                    try:
                        for _ in range(3000):
                            if not vm.step() or vm.busy:
                                break
                    except VMError as e:
                        vm.out.write("\n[emulator: %s]\n" % e)
                        vm.halted = True
                    busy = busy and vm.busy
            time.sleep(0.002 if busy else 0.0005)   # let the protocol thread in

    # -- protocol -------------------------------------------------------------
    def handle(self, pkt):
        size, counter, ctype = struct.unpack_from("<HHB", pkt)
        body = pkt[5:2 + size]
        if ctype in (C.SYSTEM_COMMAND_REPLY, C.SYSTEM_COMMAND_NO_REPLY):
            reply = self.system(body)
            rtype = C.SYSTEM_REPLY if reply[1] in (C.SUCCESS, C.END_OF_FILE) else C.SYSTEM_REPLY_ERROR
            if ctype == C.SYSTEM_COMMAND_NO_REPLY:
                return None
            payload = struct.pack("<HB", counter, rtype) + reply
        else:
            hdr = struct.unpack_from("<H", body)[0]
            nglobals, nlocals = hdr & 0x3FF, hdr >> 10
            with self.lock:
                try:
                    vm = DirectVM(self, body[2:], nglobals, nlocals)
                    vm.run()
                    rtype, data = C.DIRECT_REPLY, bytes(vm.globals)
                except VMError:
                    rtype, data = C.DIRECT_REPLY_ERROR, bytes(nglobals)
            if ctype == C.DIRECT_COMMAND_NO_REPLY:
                return None
            payload = struct.pack("<HB", counter, rtype) + data
        return struct.pack("<H", len(payload)) + payload

    def system(self, body):
        cmd = body[0]
        args = body[1:]
        S = lambda status, extra=b"": bytes([cmd, status]) + extra
        if cmd == C.BEGIN_DOWNLOAD:
            size = struct.unpack_from("<I", args)[0]
            path = self.norm(args[4:].split(b"\0")[0].decode())
            h = self.next_handle
            self.next_handle += 1
            self.handles[h] = {"path": path, "size": size, "data": bytearray()}
            if size == 0:
                self._finish(h)
            return S(C.SUCCESS, bytes([h]))
        if cmd == C.CONTINUE_DOWNLOAD:
            h = args[0]
            st = self.handles.get(h)
            if st is None:
                return S(0x01, bytes([h]))
            st["data"] += args[1:]
            if len(st["data"]) >= st["size"]:
                self._finish(h)
                return S(C.END_OF_FILE, bytes([h]))
            return S(C.SUCCESS, bytes([h]))
        if cmd in (C.BEGIN_UPLOAD, C.LIST_FILES):
            n = struct.unpack_from("<H", args)[0]
            path = self.norm(args[2:].split(b"\0")[0].decode())
            if cmd == C.BEGIN_UPLOAD:
                data = self.fs.get(path)
                if data is None:
                    return S(0x06, bytes(5))
            else:
                if path not in self.dirs:
                    return S(0x06, bytes(5))
                data = self._listing(path)
            h = self.next_handle
            self.next_handle += 1
            chunk = data[:n]
            self.handles[h] = {"data": data, "pos": len(chunk)}
            st = C.END_OF_FILE if len(chunk) >= len(data) else C.SUCCESS
            return S(st, struct.pack("<IB", len(data), h) + chunk)
        if cmd in (C.CONTINUE_UPLOAD, C.CONTINUE_LIST_FILES):
            h = args[0]
            n = struct.unpack_from("<H", args, 1)[0]
            st = self.handles.get(h)
            if st is None:
                return S(0x01, bytes([h]))
            chunk = st["data"][st["pos"]:st["pos"] + n]
            st["pos"] += len(chunk)
            status = C.END_OF_FILE if st["pos"] >= len(st["data"]) else C.SUCCESS
            return S(status, bytes([h]) + chunk)
        if cmd == C.CREATE_DIR:
            path = self.norm(args.split(b"\0")[0].decode())
            if path in self.dirs:
                return S(C.FILE_EXISTS)
            self._mkdirs(path)
            return S(C.SUCCESS)
        if cmd == C.DELETE_FILE:
            path = self.norm(args.split(b"\0")[0].decode())
            if path in self.fs:
                del self.fs[path]
                return S(C.SUCCESS)
            if path in self.dirs and not any(p.startswith(path + "/") for p in self.fs):
                self.dirs.discard(path)
                return S(C.SUCCESS)
            return S(0x06)
        if cmd == C.CLOSE_FILEHANDLE:
            self.handles.pop(args[0], None)
            return S(C.SUCCESS)
        return S(0x0A)

    def _mkdirs(self, path):
        while path and path not in self.dirs and path != "/":
            self.dirs.add(path)
            path = posixpath.dirname(path)

    def _finish(self, h):
        st = self.handles.pop(h)
        self._mkdirs(posixpath.dirname(st["path"]))
        self.fs[st["path"]] = bytes(st["data"])

    def _listing(self, path):
        lines = []
        for d in sorted(self.dirs):
            if posixpath.dirname(d) == path:
                lines.append(posixpath.basename(d) + "/")
        for f in sorted(self.fs):
            if posixpath.dirname(f) == path:
                data = self.fs[f]
                lines.append("%s %08X %s" % (hashlib.md5(data).hexdigest().upper(), len(data),
                                             posixpath.basename(f)))
        return ("\n".join(lines) + "\n").encode()


class EmulatorTransport(C.Transport):
    def __init__(self, brick=None):
        self.brick = brick or FakeBrick()
        self.replies = []

    def send(self, packet):
        r = self.brick.handle(bytes(packet))
        if r is not None:
            self.replies.append(r)

    def recv(self):
        if not self.replies:
            raise C.EV3Error("emulator: no reply pending")
        return self.replies.pop(0)
