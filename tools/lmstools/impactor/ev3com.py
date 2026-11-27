"""EV3 communication protocol (LEGO MINDSTORMS EV3 Communication Developer Kit).

Packets are the same for USB, Bluetooth and WiFi:

    u16 size (excluding itself) | u16 counter | u8 type | payload

System commands (type 0x01 / 0x81) transfer files; direct commands (type
0x00 / 0x80) are small byte code programs executed by the VM in its
command slot, with a reply buffer made of the command's global variables.
"""

import os
import socket
import struct
import time

from .. import isa

# command / reply types
DIRECT_COMMAND_REPLY = 0x00
DIRECT_COMMAND_NO_REPLY = 0x80
SYSTEM_COMMAND_REPLY = 0x01
SYSTEM_COMMAND_NO_REPLY = 0x81
DIRECT_REPLY = 0x02
DIRECT_REPLY_ERROR = 0x04
SYSTEM_REPLY = 0x03
SYSTEM_REPLY_ERROR = 0x05

# system commands
BEGIN_DOWNLOAD = 0x92
CONTINUE_DOWNLOAD = 0x93
BEGIN_UPLOAD = 0x94
CONTINUE_UPLOAD = 0x95
BEGIN_GETFILE = 0x96
CONTINUE_GETFILE = 0x97
CLOSE_FILEHANDLE = 0x98
LIST_FILES = 0x99
CONTINUE_LIST_FILES = 0x9A
CREATE_DIR = 0x9B
DELETE_FILE = 0x9C
LIST_OPEN_HANDLES = 0x9D
WRITEMAILBOX = 0x9E

STATUS_NAMES = {
    0x00: "SUCCESS", 0x01: "UNKNOWN_HANDLE", 0x02: "HANDLE_NOT_READY",
    0x03: "CORRUPT_FILE", 0x04: "NO_HANDLES_AVAILABLE", 0x05: "NO_PERMISSION",
    0x06: "ILLEGAL_PATH", 0x07: "FILE_EXISTS", 0x08: "END_OF_FILE",
    0x09: "SIZE_ERROR", 0x0A: "UNKNOWN_ERROR", 0x0B: "ILLEGAL_FILENAME",
    0x0C: "ILLEGAL_CONNECTION",
}
SUCCESS, FILE_EXISTS, END_OF_FILE = 0x00, 0x07, 0x08

USER_SLOT = 1
# Program status values (firmware OBJSTAT)
PROGRAM_STATUS = {0x10: "running", 0x20: "waiting", 0x40: "stopped", 0x80: "halted"}

MAX_REPLY_GLOBALS = 1019      # 1024 byte packets minus the reply header
CHUNK = 1000


class EV3Error(Exception):
    pass


class ProgramNotRunning(EV3Error):
    """Memory of a stopped program cannot be read: the firmware leaves the
    reply buffer untouched (stale bytes), so reads check the status."""


# ---------------------------------------------------------------------------
# Transports
# ---------------------------------------------------------------------------

class Transport:
    def send(self, packet):
        raise NotImplementedError

    def recv(self):
        raise NotImplementedError

    def close(self):
        pass


class HidTransport(Transport):
    VENDOR, PRODUCT = 0x0694, 0x0005

    def __init__(self):
        try:
            import hid
        except ImportError:
            raise EV3Error("USB needs the 'hid' module (pip install hidapi), "
                           "or use --bt / --wifi")
        self.dev = hid.device()
        for attempt in range(5):
            try:
                self.dev.open(self.VENDOR, self.PRODUCT)
                break
            except OSError:
                # the device is briefly unavailable right after another
                # process closed it
                if attempt == 4:
                    raise EV3Error("no EV3 brick found on USB")
                time.sleep(0.4)

    def send(self, packet):
        self.dev.write(b"\x00" + packet + bytes(1024 - len(packet)))

    def recv(self):
        data = bytes(self.dev.read(1024, 5000))
        if len(data) < 2:
            raise EV3Error("timeout waiting for the brick")
        n = struct.unpack_from("<H", data)[0]
        return data[:n + 2]

    def close(self):
        self.dev.close()


class StreamTransport(Transport):
    """Length prefixed packets over a byte stream."""

    def read_exact(self, n):
        raise NotImplementedError

    def recv(self):
        n = struct.unpack("<H", self.read_exact(2))[0]
        return struct.pack("<H", n) + self.read_exact(n)


class SerialTransport(StreamTransport):
    """Bluetooth serial port profile, e.g. /dev/tty.EV3-SerialPort."""

    def __init__(self, path):
        import termios
        import tty
        self.fd = os.open(path, os.O_RDWR | os.O_NOCTTY)
        tty.setraw(self.fd)
        attrs = termios.tcgetattr(self.fd)
        attrs[6][termios.VMIN] = 1
        attrs[6][termios.VTIME] = 0
        termios.tcsetattr(self.fd, termios.TCSANOW, attrs)

    def send(self, packet):
        os.write(self.fd, packet)

    def read_exact(self, n):
        out = b""
        deadline = time.time() + 10
        while len(out) < n:
            if time.time() > deadline:
                raise EV3Error("timeout waiting for the brick")
            out += os.read(self.fd, n - len(out))
        return out

    def close(self):
        os.close(self.fd)


class WifiTransport(StreamTransport):
    """WiFi: wait for the brick's UDP beacon (port 3015), then TCP."""

    def __init__(self, ip=None, timeout=15):
        serial, port = "", 5555
        udp = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        udp.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        udp.bind(("", 3015))
        udp.settimeout(timeout)
        try:
            while True:
                data, addr = udp.recvfrom(1024)
                if ip and addr[0] != ip:
                    continue
                fields = dict(l.split(": ", 1) for l in data.decode("latin-1").split("\r\n")
                              if ": " in l)
                serial = fields.get("Serial-Number", "")
                port = int(fields.get("Port", 5555))
                ip = addr[0]
                udp.sendto(b"\x00", (ip, addr[1]))
                break
        except socket.timeout:
            raise EV3Error("no EV3 WiFi beacon received")
        finally:
            udp.close()
        self.sock = socket.create_connection((ip, port), timeout=10)
        self.sock.sendall(("GET /target?sn=%s VMTP1.0\r\nProtocol: EV3\r\n\r\n" % serial).encode())
        reply = self.sock.recv(128)
        if b"Accept" not in reply:
            raise EV3Error("brick refused the connection: %r" % reply)

    def send(self, packet):
        self.sock.sendall(packet)

    def read_exact(self, n):
        out = b""
        while len(out) < n:
            chunk = self.sock.recv(n - len(out))
            if not chunk:
                raise EV3Error("connection closed by the brick")
            out += chunk
        return out

    def close(self):
        self.sock.close()


# ---------------------------------------------------------------------------
# Direct command builder
# ---------------------------------------------------------------------------

def enc_const(v):
    if not -2147483647 <= v <= 2147483647:
        raise EV3Error("constant %d cannot be encoded (validator range)" % v)
    if -31 <= v <= 31:
        return bytes([v & 0x3F])
    if -127 <= v <= 127:
        return bytes([0x81, v & 0xFF])
    if -32767 <= v <= 32767:
        return bytes([0x82]) + struct.pack("<h", v)
    return bytes([0x83]) + struct.pack("<i", v)


def enc_var(off, glob):
    flag = 0x20 if glob else 0
    if off < 32:
        return bytes([0x40 | flag | off])
    if off < 256:
        return bytes([0xC1 | flag, off])
    return bytes([0xC2 | flag]) + struct.pack("<H", off)


class GV:
    """Global variable (reply buffer) operand of a direct command."""

    def __init__(self, off):
        self.off = off


class LV:
    def __init__(self, off):
        self.off = off


class DirectCommand:
    """Build the byte codes of a direct command.

        dc = DirectCommand(globals=4)
        dc.op("INPUT_DEVICE", "READY_SI", 0, 2, 0, 0, 1, GV(0))
    """

    def __init__(self, globals=0, locals=0):
        if globals > 1023 or locals > 63:
            raise EV3Error("too many variables for a direct command")
        self.globals = globals
        self.locals = locals
        self.code = bytearray()

    def op(self, name, *params):
        opcode, types = isa.OPCODES[name]
        self.code.append(opcode)
        params = list(params)
        if types and types[-1].startswith("SUBP:"):
            table = int(types[-1][5:])
            sub = params[0]
            if isinstance(sub, str):
                params[0] = isa.SUBCODES[table][sub][0]
        for p in params:
            if isinstance(p, GV):
                self.code += enc_var(p.off, True)
            elif isinstance(p, LV):
                self.code += enc_var(p.off, False)
            elif isinstance(p, (bytes, str)):
                s = p.encode("latin-1") if isinstance(p, str) else p
                self.code += b"\x84" + s + b"\0"
            else:
                self.code += enc_const(int(p))
        return self

    def payload(self):
        header = struct.pack("<H", (self.globals & 0x3FF) | (self.locals << 10))
        return header + bytes(self.code)


# ---------------------------------------------------------------------------
# Brick
# ---------------------------------------------------------------------------

class Brick:
    def __init__(self, transport, verbose=False):
        self.t = transport
        self.counter = 0
        self.verbose = verbose

    def close(self):
        self.t.close()

    # -- raw packets --------------------------------------------------------
    def packet(self, ctype, body, reply=True):
        self.counter = (self.counter + 1) & 0xFFFF
        payload = struct.pack("<HB", self.counter, ctype) + body
        pkt = struct.pack("<H", len(payload)) + payload
        if self.verbose:
            print("> %s" % pkt.hex())
        self.t.send(pkt)
        if not reply:
            return None
        while True:
            r = self.t.recv()
            if self.verbose:
                print("< %s" % r.hex())
            if len(r) >= 4 and struct.unpack_from("<H", r, 2)[0] == self.counter:
                return r

    def system(self, cmd, body=b"", ok=(SUCCESS,)):
        r = self.packet(SYSTEM_COMMAND_REPLY, bytes([cmd]) + body)
        if len(r) < 7 or r[5] != cmd:
            raise EV3Error("unexpected reply %s" % r.hex())
        if r[6] not in ok:
            raise EV3Error("system command 0x%02X failed: %s"
                           % (cmd, STATUS_NAMES.get(r[6], hex(r[6]))))
        return r

    def direct(self, dc, reply=True):
        if not reply:
            self.packet(DIRECT_COMMAND_NO_REPLY, dc.payload(), reply=False)
            return None
        r = self.packet(DIRECT_COMMAND_REPLY, dc.payload())
        if r[4] == DIRECT_REPLY_ERROR:
            raise EV3Error("direct command failed")
        if r[4] != DIRECT_REPLY:
            raise EV3Error("unexpected reply %s" % r.hex())
        return r[5:5 + dc.globals]

    # -- files (system commands) ---------------------------------------------
    def download(self, path, data, progress=None):
        """Copy DATA to PATH on the brick (relative to lms2012/sys)."""
        first = data[:CHUNK]
        r = self.system(BEGIN_DOWNLOAD, struct.pack("<I", len(data)) + path.encode() + b"\0")
        handle = r[7]
        for off in range(0, len(data), CHUNK):
            self.system(CONTINUE_DOWNLOAD, bytes([handle]) + data[off:off + CHUNK],
                        ok=(SUCCESS, END_OF_FILE))
            if progress:
                progress(min(off + CHUNK, len(data)), len(data))
        del first

    def upload(self, path):
        """Read a file from the brick."""
        r = self.system(BEGIN_UPLOAD, struct.pack("<H", CHUNK) + path.encode() + b"\0",
                        ok=(SUCCESS, END_OF_FILE))
        size = struct.unpack_from("<I", r, 7)[0]
        handle = r[11]
        data = bytearray(r[12:])
        status = r[6]
        while status != END_OF_FILE and len(data) < size:
            r = self.system(CONTINUE_UPLOAD, bytes([handle]) + struct.pack("<H", CHUNK),
                            ok=(SUCCESS, END_OF_FILE))
            status = r[6]
            data += r[8:]
        return bytes(data[:size])

    def list_files(self, path):
        """-> (folders, [(name, size, md5)])"""
        r = self.system(LIST_FILES, struct.pack("<H", CHUNK) + path.encode() + b"\0",
                        ok=(SUCCESS, END_OF_FILE))
        size = struct.unpack_from("<I", r, 7)[0]
        handle = r[11]
        data = bytearray(r[12:])
        status = r[6]
        while status != END_OF_FILE and len(data) < size:
            r = self.system(CONTINUE_LIST_FILES, bytes([handle]) + struct.pack("<H", CHUNK),
                            ok=(SUCCESS, END_OF_FILE))
            status = r[6]
            data += r[8:]
        folders, files = [], []
        for line in data[:size].decode("latin-1").split("\n"):
            if not line:
                continue
            if line.endswith("/"):
                folders.append(line[:-1])
            else:
                parts = line.split(" ", 2)
                if len(parts) == 3:
                    files.append((parts[2], int(parts[1], 16), parts[0]))
                else:
                    files.append((line, None, None))
        return folders, files

    def mkdir(self, path):
        self.system(CREATE_DIR, path.encode() + b"\0", ok=(SUCCESS, FILE_EXISTS))

    def delete(self, path):
        self.system(DELETE_FILE, path.encode() + b"\0")

    # -- programs (direct commands) ------------------------------------------
    def start_program(self, path, slot=USER_SLOT):
        dc = DirectCommand(globals=8)
        dc.op("PROGRAM_STOP", slot)
        dc.op("FILE", "LOAD_IMAGE", slot, path, GV(0), GV(4))
        dc.op("PROGRAM_START", slot, GV(0), GV(4), 0)
        self.direct(dc)

    def stop_program(self, slot=USER_SLOT):
        self.direct(DirectCommand().op("PROGRAM_STOP", slot))

    def program_status(self, slot=USER_SLOT):
        r = self.direct(DirectCommand(globals=1).op("PROGRAM_INFO", "GET_STATUS", slot, GV(0)))
        return PROGRAM_STATUS.get(r[0], "unknown (0x%02x)" % r[0])

    def memory_read(self, objid, offset, size, slot=USER_SLOT):
        """Read SIZE bytes of the program's globals (objid 0) or the locals
        of object OBJID."""
        out = bytearray()
        while size > 0:
            n = min(size, CHUNK)
            dc = DirectCommand(globals=n + 1)
            dc.op("MEMORY_READ", slot, objid, offset, n, GV(0))
            dc.op("PROGRAM_INFO", "GET_STATUS", slot, GV(n))
            r = self.direct(dc)
            if r[n] not in (0x10, 0x20):
                raise ProgramNotRunning("program in slot %d is not running" % slot)
            out += r[:n]
            offset += n
            size -= n
        return bytes(out)

    def memory_write(self, objid, offset, data, slot=USER_SLOT):
        data = bytes(data)
        while data:
            part, data = data[:200], data[200:]
            n = len(part)
            padded = part + bytes(-n % 4)
            dc = DirectCommand(globals=len(padded))
            for i in range(0, len(padded), 4):
                v = struct.unpack_from("<i", padded, i)[0]
                # every word explicitly: the firmware does not clear the
                # variables of a direct command (they hold stale bytes)
                if v == -2147483648:
                    dc.op("SUB32", -1, 2147483647, GV(i))
                else:
                    dc.op("MOVE32_32", v, GV(i))
            dc.op("MEMORY_WRITE", slot, objid, offset, n, GV(0))
            status = len(padded)
            dc.globals += 1
            dc.op("PROGRAM_INFO", "GET_STATUS", slot, GV(status))
            r = self.direct(dc)
            if r[status] not in (0x10, 0x20):
                raise ProgramNotRunning("program in slot %d is not running" % slot)
            offset += n

    def info(self):
        dc = DirectCommand(globals=4 + 1 + 16 + 16 + 16)
        dc.op("UI_READ", "GET_VBATT", GV(0))
        dc.op("UI_READ", "GET_LBATT", GV(4))
        dc.op("UI_READ", "GET_FW_VERS", 16, GV(5))
        dc.op("UI_READ", "GET_OS_VERS", 16, GV(21))
        dc.op("COM_GET", "GET_BRICKNAME", 16, GV(37))
        r = self.direct(dc)
        s = lambda b: b.split(b"\0")[0].decode("latin-1")
        return {
            "battery_voltage": round(struct.unpack_from("<f", r, 0)[0], 2),
            "battery_level": r[4],
            "firmware": s(r[5:21]),
            "os": s(r[21:37]),
            "name": s(r[37:53]),
        }

    def tone(self, volume=2, freq=1000, ms=1000):
        self.direct(DirectCommand().op("SOUND", "TONE", volume, freq, ms), reply=False)


def connect(usb=False, bt=None, wifi=None, emulator=None, verbose=False):
    if emulator is not None:
        from .fakebrick import EmulatorTransport
        t = emulator if isinstance(emulator, Transport) else EmulatorTransport()
    elif bt:
        t = SerialTransport(bt)
    elif wifi is not None:
        t = WifiTransport(wifi or None)
    else:
        t = HidTransport()
    return Brick(t, verbose)


def brick_path(name):
    """Default location of project NAME on the brick (relative to lms2012/sys)."""
    return "../prjs/%s/%s.rbf" % (name, name)
