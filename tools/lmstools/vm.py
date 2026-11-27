"""LMS2012 virtual machine simulator, validator and disassembler.

This is an independent re-implementation, written from the EV3 Firmware
Developer Kit, of the parts of the VM that compiled C programs use: parameter
decoding, arithmetic / move / branch / compare opcodes, memory access and a
simulated set of firmware services (LCD, terminal, motors, sensors, sound,
timers, buttons).  It exists to test the toolchain without a physical brick.
Semantics deliberately follow the firmware, including its quirks:

* constants are decoded into a single shared 32 bit "Value" buffer,
* MOVEx_y conversions saturate and map the NaN patterns (DATA8 -128, DATA16
  -32768, DATA32 0x80000000) to each other,
* integer division by zero yields MAX / MIN / 0 instead of trapping,
* MEMORY_READ outside of the globals yields zeros, MEMORY_WRITE ignores it.
"""

import math
import random
import struct
import sys
import time

from . import isa


class VMError(Exception):
    pass


# ---------------------------------------------------------------------------
# Image validation (mirrors the firmware's program validator)
# ---------------------------------------------------------------------------

def _decode_param(img, i):
    """-> (new index, info dict) without evaluating."""
    b = img[i]
    i += 1
    info = {"code": b}
    if b & 0x80:
        if b & 0x40:
            n = {1: 1, 2: 2, 3: 4}.get(b & 7, 0)
            info.update(kind="var", glob=bool(b & 0x20), handle=bool(b & 0x10),
                        value=int.from_bytes(img[i:i + n], "little"))
            i += n
        else:
            if b & 0x20:
                v = img[i]
                i += 1
                info.update(kind="label", value=v - 256 if v & 0x80 else v)
            elif (b & 7) in (0, 4):
                j = img.index(0, i)
                info.update(kind="str", value=bytes(img[i:j]))
                i = j + 1
            else:
                n = {1: 1, 2: 2, 3: 4}[b & 7]
                v = int.from_bytes(img[i:i + n], "little", signed=True)
                info.update(kind="const", value=v)
                i += n
    else:
        if b & 0x40:
            info.update(kind="var", glob=bool(b & 0x20), handle=False, value=b & 0x1F)
        else:
            v = b & 0x3F
            if v & 0x20:
                v -= 0x40
            info.update(kind="const", value=v)
    return i, info


def decode_instruction(img, i):
    """Decode one instruction -> (next index, opname, [(type, info)], subname)."""
    op = img[i]
    name = isa.OPNAMES.get(op)
    if name is None:
        raise VMError("unknown opcode 0x%02x at %d" % (op, i))
    i += 1
    params = []
    queue = list(isa.op_params(name))
    subname = None
    while queue:
        t = queue.pop(0)
        if t.startswith("SUBP:"):
            table = int(t[5:])
            cmd = params[-1][1]
            if cmd["kind"] != "const":
                raise VMError("sub command must be a constant")
            ent = isa.SUBNAMES.get(table, {}).get(cmd["value"])
            if ent is None:
                raise VMError("unknown sub command %d of %s" % (cmd["value"], name))
            subname = ent
            queue = list(isa.SUBCODES[table][ent][1]) + queue
            continue
        if t.startswith("VALUES:"):
            cnt = params[-1][1]
            queue = [t[7:]] * (cnt["value"] if cnt["kind"] == "const" else 0) + queue
            continue
        i, info = _decode_param(img, i)
        params.append((t, info))
        if t == "NO":
            if info["kind"] != "const" or not 0 <= info["value"] <= 127:
                raise VMError("bad parameter count")
            queue = ["32"] * info["value"] + queue
    return i, name, params, subname


def validate(image):
    """Return None if the image passes validation, else an error string."""
    img = bytes(image)
    if len(img) < 16 or img[:4] != b"LEGO":
        return "bad image signature"
    size, ver, nobj, gbytes = struct.unpack_from("<IHHI", img, 4)
    if size != len(img):
        return "image size field %d != file size %d" % (size, len(img))
    if nobj == 0 or size < 16 + 12 * nobj:
        return "bad object count"
    if ver and ver < isa.BYTECODE_VERSION:
        return "bytecode version %d too old" % ver
    idx = 16 + 12 * nobj
    for o in range(nobj):
        off, owner, trig, lbytes = struct.unpack_from("<IHHI", img, 16 + 12 * o)
        if owner == 0 and trig == 1:
            npar = img[idx]
            idx += 1
            for _ in range(npar):
                t = img[idx]
                idx += 1
                if (t & 7) == 4:
                    idx += 1
        while idx < size:
            start = idx
            try:
                idx, name, params, sub = decode_instruction(img, idx)
            except (VMError, IndexError, ValueError) as e:
                return "at %d: %s" % (start, e)
            if name == "ERROR":
                return "opERROR at %d" % start
            for t, info in params:
                if info["kind"] == "var":
                    v = info["value"]
                    al = 2 if info["handle"] else {"16": 2, "32": 4, "F": 4}.get(t, 1)
                    if v % al:
                        return "misaligned variable %d (%s) in %s at %d" % (v, t, name, start)
                elif info["kind"] == "const" and t in isa.RANGES:
                    lo, hi = isa.RANGES[t]
                    if not lo <= info["value"] <= hi:
                        return "constant %d out of range for %s in %s at %d" % (
                            info["value"], t, name, start)
            if name == "OBJECT_END":
                break
    if idx != size:
        return "image does not end with OBJECT_END of the last object (%d != %d)" % (idx, size)
    return None


# ---------------------------------------------------------------------------
# Disassembler
# ---------------------------------------------------------------------------

REGNAMES = {v: k for k, v in isa.REGS.items()}


def fmt_param(t, info):
    k = info["kind"]
    if k == "var":
        v = info["value"]
        if info["glob"]:
            s = "@%d" % v
        else:
            s = "$" + REGNAMES[v] if v in REGNAMES else "LV(%d)" % v
        return ("*" + s) if info["handle"] else s
    if k == "str":
        return '"%s"' % info["value"].decode("latin-1").encode("unicode_escape").decode()
    if k == "label":
        return "LAB%d" % info["value"]
    if t == "F":
        f = struct.unpack("<f", struct.pack("<i", info["value"]))[0]
        return "F(%g)" % f
    return str(info["value"])


def disassemble(image, out=sys.stdout):
    img = bytes(image)
    size, ver, nobj, gbytes = struct.unpack_from("<IHHI", img, 4)
    out.write("; image %d bytes, version %d, %d object(s), %d global bytes\n"
              % (size, ver, nobj, gbytes))
    for o in range(nobj):
        off, owner, trig, lbytes = struct.unpack_from("<IHHI", img, 16 + 12 * o)
        out.write("; object %d: offset %d owner %d triggers %d locals %d\n"
                  % (o + 1, off, owner, trig, lbytes))
    i = 16 + 12 * nobj
    while i < size:
        start = i
        i, name, params, sub = decode_instruction(img, i)
        ps = [fmt_param(t, p) for t, p in params]
        if sub:
            ps[0] = sub
        if name in isa.BRANCH_OPS and params and params[-1][1]["kind"] == "const":
            ps[-1] += "  ; -> %d" % (i + params[-1][1]["value"])
        out.write("%6d: %-12s %s\n" % (start, name, ", ".join(ps)))


# ---------------------------------------------------------------------------
# Interpreter
# ---------------------------------------------------------------------------

def _s8(v):
    v &= 0xFF
    return v - 0x100 if v & 0x80 else v


def _s16(v):
    v &= 0xFFFF
    return v - 0x10000 if v & 0x8000 else v


def _s32(v):
    v &= 0xFFFFFFFF
    return v - 0x100000000 if v & 0x80000000 else v


def _f32(v):
    return struct.unpack("<f", struct.pack("<f", v))[0]


def _tdiv(a, b):
    q = abs(a) // abs(b)
    return q if (a < 0) == (b < 0) else -q


def _tmod(a, b):
    return a - b * _tdiv(a, b)


NAN8, NAN16, NAN32 = -128, -32768, -2147483648
MIN8, MAX8, MIN16, MAX16, MIN32, MAX32 = -127, 127, -32767, 32767, -2147483647, 2147483647


class Halt(Exception):
    pass


class VM:
    def __init__(self, image, stdout=None, max_steps=None, trace=False, realtime=False):
        self.img = bytes(image)
        err = validate(self.img)
        if err:
            raise VMError("validation failed: " + err)
        size, ver, nobj, gbytes = struct.unpack_from("<IHHI", self.img, 4)
        self.globals = bytearray(gbytes)
        # VM threads: one entry per object (VMTHREAD), object 1 starts.
        self.objs = []
        for k in range(nobj):
            off, owner, trig, lbytes = struct.unpack_from("<IHHI", self.img, 16 + 12 * k)
            if owner:
                raise VMError("BLOCK objects are not supported by the simulator")
            self.objs.append({"id": k + 1, "start": off, "ip": off, "locals": bytearray(lbytes),
                              "running": k == 0, "wait": 0.0, "calls": [], "lr_set": 0})
        self.cur = 0
        self.locals = self.objs[0]["locals"]
        self.value = bytearray(4)
        self.ip = self.objs[0]["start"]
        self.slice = 0
        self.need_switch = False
        self.exit_r0 = 0
        self.out = stdout or sys.stdout
        self.max_steps = max_steps
        self.trace = trace
        self.steps = 0
        self.clock_ms = 0.0           # simulated time
        self.realtime = realtime
        self.timers = {}
        self.log = []                 # firmware service calls (for tests)
        self.lcd = []                 # LCD drawing operations
        self.motors = {p: {"power": 0, "speed": 0, "tacho": 0, "running": False}
                       for p in range(4)}
        self.sensors = {}             # port -> value (pct / si)
        self.buttons = 0
        self.rng = random.Random(1)
        self.slot = isa.DEFAULT_SLOT
        self.halted = False
        self.track_calls = False
        self.ops = self._build_ops()

    # -- parameter access ---------------------------------------------------
    def par(self):
        """Decode the next parameter -> (buffer, offset)."""
        img = self.img
        b = img[self.ip]
        self.ip += 1
        if b & 0x80:
            if b & 0x40:
                n = {1: 1, 2: 2, 3: 4}.get(b & 7, 0)
                v = int.from_bytes(img[self.ip:self.ip + n], "little")
                self.ip += n
                buf = self.globals if b & 0x20 else self.locals
                if b & 0x10:
                    raise VMError("handles (arrays) are not supported by the simulator")
                if b & 0x08:
                    raise VMError("address parameters are not supported")
                return buf, v
            if b & 0x20:
                raise VMError("label parameters are not supported")
            if (b & 7) in (0, 4):
                j = img.index(0, self.ip)
                start = self.ip
                self.ip = j + 1
                return img, start
            n = {1: 1, 2: 2, 3: 4}[b & 7]
            v = int.from_bytes(img[self.ip:self.ip + n], "little", signed=True)
            self.ip += n
            struct.pack_into("<i", self.value, 0, v)
            return self.value, 0
        if b & 0x40:
            return (self.globals if b & 0x20 else self.locals), b & 0x1F
        v = b & 0x3F
        if v & 0x20:
            v -= 0x40
        struct.pack_into("<i", self.value, 0, v)
        return self.value, 0

    def skip(self):
        self.par()

    def _chk(self, buf, off, n):
        if off < 0 or off + n > len(buf):
            where = "globals" if buf is self.globals else "locals" if buf is self.locals else "image"
            raise VMError("access to %s[%d..%d] out of range (size %d) at ip %d"
                          % (where, off, off + n, len(buf), self.ip))

    def g8(self):
        b, o = self.par()
        self._chk(b, o, 1)
        return _s8(b[o])

    def g16(self):
        b, o = self.par()
        self._chk(b, o, 2)
        return struct.unpack_from("<h", b, o)[0]

    def g32(self):
        b, o = self.par()
        self._chk(b, o, 4)
        return struct.unpack_from("<i", b, o)[0]

    def gf(self):
        b, o = self.par()
        self._chk(b, o, 4)
        return struct.unpack_from("<f", b, o)[0]

    def gstr(self):
        b, o = self.par()
        j = o
        while j < len(b) and b[j]:
            j += 1
        return bytes(b[o:j]).decode("latin-1")

    def gref(self):
        return self.par()

    def p8(self, v):
        b, o = self.par()
        self._chk(b, o, 1)
        b[o] = v & 0xFF

    def p16(self, v):
        b, o = self.par()
        self._chk(b, o, 2)
        struct.pack_into("<H", b, o, v & 0xFFFF)

    def p32(self, v):
        b, o = self.par()
        self._chk(b, o, 4)
        struct.pack_into("<I", b, o, v & 0xFFFFFFFF)

    def pf(self, v):
        b, o = self.par()
        self._chk(b, o, 4)
        try:
            struct.pack_into("<f", b, o, v)
        except OverflowError:
            struct.pack_into("<f", b, o, math.copysign(math.inf, v))

    def pstr(self, s, maxlen=None):
        b, o = self.par()
        data = s.encode("latin-1") + b"\0"
        if maxlen is not None and maxlen >= 0:
            data = data[:maxlen - 1] + b"\0" if len(data) > maxlen else data
        self._chk(b, o, len(data))
        b[o:o + len(data)] = data

    # -- run ----------------------------------------------------------------
    PRG_PRIORITY = 200      # instructions per time slice (firmware PRG_PRIORITY)

    @property
    def call_stack(self):
        return self.objs[self.cur]["calls"]

    @property
    def thread(self):
        """Object id of the running VM thread."""
        return self.objs[self.cur]["id"]

    def _schedule(self):
        """Switch to the next runnable VM thread (firmware ObjectExec)."""
        self.objs[self.cur]["ip"] = self.ip
        self.need_switch = False
        self.slice = 0
        while True:
            running = [o for o in self.objs if o["running"]]
            if not running:
                self.halted = True
                return False
            n = len(self.objs)
            for i in range(1, n + 1):
                k = (self.cur + i) % n
                o = self.objs[k]
                if o["running"] and o["wait"] <= self.clock_ms:
                    self.cur = k
                    self.locals = o["locals"]
                    self.ip = o["ip"]
                    return True
            # every thread waits for a timer
            if not self.idle(min(o["wait"] for o in running)):
                return False

    def idle(self, until):
        """No thread can run before UNTIL (ms): advance the clock."""
        if self.realtime and until > self.clock_ms:
            time.sleep((until - self.clock_ms) / 1000.0)
        self.clock_ms = max(self.clock_ms, until)
        return True

    def block(self, until=0.0):
        """Called by an instruction that must wait: re-execute it later."""
        self.ip = self._start
        self.objs[self.cur]["wait"] = until
        self.need_switch = True

    def step(self):
        """Execute one instruction; returns False once the program ended."""
        if self.halted:
            return False
        if self.need_switch or self.slice >= self.PRG_PRIORITY \
                or self.objs[self.cur]["wait"] > self.clock_ms or not self.objs[self.cur]["running"]:
            if not self._schedule():
                return not self.halted
        self.objs[self.cur]["wait"] = 0.0
        if self.max_steps is not None and self.steps >= self.max_steps:
            raise VMError("step limit (%d) exceeded" % self.max_steps)
        self.steps += 1
        self.slice += 1
        start = self._start = self.ip
        op = self.img[self.ip]
        self.ip += 1
        name = isa.OPNAMES.get(op)
        if self.trace:
            i, n, params, sub = decode_instruction(self.img, start)
            ps = [fmt_param(t, p) for t, p in params]
            if sub:
                ps[0] = sub
            sys.stderr.write("%6d: %-12s %s\n" % (start, n, ", ".join(ps)))
        fn = self.ops.get(name)
        if fn is None:
            raise VMError("opcode %s (0x%02x) not supported by the simulator at %d"
                          % (name, op, start))
        lr_before = self.locals[isa.REGS["lr"]:isa.REGS["lr"] + 4] if self.track_calls else None
        try:
            fn()
        except Halt:
            self.halted = True
            return False
        self.clock_ms += 0.001       # ~1 us per instruction
        if self.track_calls and self.objs[self.cur]["running"] and self.ip != self._start:
            o = self.objs[self.cur]
            lr = struct.unpack_from("<i", self.locals, isa.REGS["lr"])[0]
            if self.locals[isa.REGS["lr"]:isa.REGS["lr"] + 4] != lr_before:
                o["lr_set"] = 2
            if name == "JR" and o["lr_set"] > 0:
                self.call_stack.append((lr, start, self.ip))   # (return, call site, target)
                o["lr_set"] = 0
            else:
                o["lr_set"] = max(0, o["lr_set"] - 1)
            while self.call_stack and self.ip == self.call_stack[-1][0]:
                self.call_stack.pop()
        return True

    def run(self):
        while self.step():
            pass
        return self.exit_code()

    def exit_code(self):
        return self.exit_r0

    def reg(self, name):
        return struct.unpack_from("<i", self.locals, isa.REGS[name])[0]

    def jr(self, off):
        self.ip += off

    # -- opcode table -------------------------------------------------------
    def _build_ops(self):
        ops = {}
        g = {"8": self.g8, "16": self.g16, "32": self.g32, "F": self.gf}
        p = {"8": self.p8, "16": self.p16, "32": self.p32, "F": self.pf}
        wrapf = {"8": _s8, "16": _s16, "32": _s32, "F": _f32}

        def arith(t, fn):
            def f():
                a = g[t]()
                b = g[t]()
                p[t](fn(a, b))
            return f

        for t in ("8", "16", "32", "F"):
            T = t
            ops["ADD" + t] = arith(t, lambda a, b, T=T: wrapf[T](a + b))
            ops["SUB" + t] = arith(t, lambda a, b, T=T: wrapf[T](a - b))
            ops["MUL" + t] = arith(t, lambda a, b, T=T: wrapf[T](a * b))
            if t == "F":
                def divf(a, b):
                    if b == 0:
                        if a == 0 or a != a:
                            return math.nan
                        return math.copysign(math.inf, a) * math.copysign(1, b)
                    return _f32(a / b)
                ops["DIVF"] = arith("F", divf)
            else:
                mx = {"8": MAX8, "16": MAX16, "32": MAX32}[t]
                mn = {"8": MIN8, "16": MIN16, "32": MIN32}[t]

                def divi(a, b, mx=mx, mn=mn, T=T):
                    if b == 0:
                        return mx if a > 0 else mn if a < 0 else 0
                    return wrapf[T](_tdiv(a, b))
                ops["DIV" + t] = arith(t, divi)
                ops["OR" + t] = arith(t, lambda a, b, T=T: wrapf[T](a | b))
                ops["AND" + t] = arith(t, lambda a, b, T=T: wrapf[T](a & b))
                ops["XOR" + t] = arith(t, lambda a, b, T=T: wrapf[T](a ^ b))
                bits = int(t)
                ops["RL" + t] = arith(t, lambda a, b, T=T, bits=bits:
                                      wrapf[T](a << b) if 0 <= b < bits else 0)

        nan = {"8": NAN8, "16": NAN16, "32": NAN32}
        lim = {"8": (MIN8, MAX8), "16": (MIN16, MAX16), "32": (MIN32, MAX32)}

        def mover(s, d):
            def f():
                v = g[s]()
                if s == d:
                    p[d](v)
                    return
                if s == "F":
                    if v != v:
                        res = math.nan if d == "F" else nan[d]
                    else:
                        lo, hi = lim[d]
                        v = max(min(v, hi), lo)
                        res = int(v)
                elif v == nan[s]:
                    res = math.nan if d == "F" else nan[d]
                elif d == "F":
                    res = float(v)
                else:
                    lo, hi = lim[d]
                    res = max(min(v, hi), lo) if int(d) < int(s) else v
                p[d](res)
            return f

        for s in ("8", "16", "32", "F"):
            for d in ("8", "16", "32", "F"):
                ops["MOVE%s_%s" % (s, d)] = mover(s, d)

        def read_op(t, size, fmt):
            def f():
                buf, off = self.par()
                idx = self.g8()
                o = off + idx * size
                self._chk(buf, o, size)
                v = struct.unpack_from(fmt, buf, o)[0]
                p[t](v)
            return f

        def write_op(t, size, fmt):
            def f():
                v = g[t]()
                idx = self.g8()
                buf, off = self.par()
                o = off + idx * size
                self._chk(buf, o, size)
                struct.pack_into(fmt, buf, o, v)
            return f

        for t, size, fmt in (("8", 1, "<b"), ("16", 2, "<h"), ("32", 4, "<i"), ("F", 4, "<f")):
            ops["READ" + t] = read_op(t, size, fmt)
            ops["WRITE" + t] = write_op(t, size, fmt)

        def init_bytes():
            buf, off = self.par()
            n = self.g32()
            for k in range(n):
                v = self.g8()
                buf[off + k] = v & 0xFF
        ops["INIT_BYTES"] = init_bytes

        # branches
        ops["JR"] = lambda: self.jr(self.g32())

        def jr_flag(want):
            def f():
                flag = self.g8()
                if bool(flag) == want:
                    self.jr(self.g32())
                else:
                    self.skip()
            return f
        ops["JR_FALSE"] = jr_flag(False)
        ops["JR_TRUE"] = jr_flag(True)

        def jr_nan():
            v = self.gf()
            if v != v:
                self.jr(self.g32())
            else:
                self.skip()
        ops["JR_NAN"] = jr_nan

        cmps = {"LT": lambda a, b: a < b, "GT": lambda a, b: a > b,
                "EQ": lambda a, b: a == b, "NEQ": lambda a, b: a != b,
                "LTEQ": lambda a, b: a <= b, "GTEQ": lambda a, b: a >= b}
        for c, fn in cmps.items():
            for t in ("8", "16", "32", "F"):
                def jr_cmp(t=t, fn=fn):
                    a = g[t]()
                    b = g[t]()
                    if fn(a, b):
                        self.jr(self.g32())
                    else:
                        self.skip()

                def cp(t=t, fn=fn):
                    a = g[t]()
                    b = g[t]()
                    self.p8(1 if fn(a, b) else 0)
                ops["JR_%s%s" % (c, t)] = jr_cmp
                ops["CP_%s%s" % (c, t)] = cp

        for t in ("8", "16", "32", "F"):
            def select(t=t):
                flag = self.g8()
                a = g[t]()
                b = g[t]()
                p[t](a if flag else b)
            ops["SELECT" + t] = select

        def nop():
            pass
        ops["NOP"] = nop

        def object_end():
            o = self.objs[self.cur]
            if len(self.locals) >= 4:
                self.exit_r0 = struct.unpack_from("<i", self.locals, isa.REGS["r0"])[0]
            o["running"] = False
            o["ip"] = self.ip = o["start"]
            o["calls"] = []
            self.need_switch = True
            if not any(x["running"] for x in self.objs):
                raise Halt()
        ops["OBJECT_END"] = object_end

        def obj_arg():
            k = self.g16() & 0xFFFF
            if not 1 <= k <= len(self.objs):
                return None
            return self.objs[k - 1]

        def object_start():
            o = obj_arg()
            if o is not None:
                o.update(running=True, ip=o["start"], wait=0.0, calls=[], lr_set=0)
        ops["OBJECT_START"] = object_start

        def object_stop():
            o = obj_arg()
            if o is not None:
                o["running"] = False
                self.need_switch = True
        ops["OBJECT_STOP"] = object_stop

        def object_wait():
            o = obj_arg()
            if o is not None and o["running"]:
                self.block()
        ops["OBJECT_WAIT"] = object_wait

        def sleep():
            self.need_switch = True

        def program_stop():
            self.g16()
            raise Halt()
        ops["PROGRAM_STOP"] = program_stop

        def error():
            raise VMError("opERROR executed")
        ops["ERROR"] = error

        def memory_rw(write):
            def f():
                prg = self.g16() & 0xFFFF
                obj = self.g16() & 0xFFFF
                off = self.g32() & 0xFFFFFFFF
                size = self.g32() & 0xFFFFFFFF
                buf, aoff = self.par()
                if prg != self.slot:
                    return
                if obj == 0:
                    ram = self.globals
                elif obj <= len(self.objs):
                    ram = self.objs[obj - 1]["locals"]
                else:
                    return
                n = len(ram)
                self._chk(buf, aoff, size)
                if write:
                    for k in range(size):
                        if off + k < n:
                            ram[off + k] = buf[aoff + k]
                else:
                    for k in range(size):
                        buf[aoff + k] = ram[off + k] if off + k < n else 0
            return f
        ops["MEMORY_READ"] = memory_rw(False)
        ops["MEMORY_WRITE"] = memory_rw(True)

        ops["MATH"] = self.op_math
        ops["UI_WRITE"] = self.op_ui_write
        ops["UI_FLUSH"] = lambda: self.out.flush()
        ops["UI_DRAW"] = self.op_ui_draw
        ops["UI_BUTTON"] = self.op_ui_button
        ops["UI_READ"] = self.op_ui_read
        ops["TIMER_WAIT"] = self.op_timer_wait
        ops["TIMER_READY"] = self.op_timer_ready
        ops["TIMER_READ"] = lambda: self.p32(int(self.clock_ms))
        ops["TIMER_READ_US"] = lambda: self.p32(int(self.clock_ms * 1000))
        ops["KEEP_ALIVE"] = lambda: self.g8()
        ops["SLEEP"] = sleep
        ops["RANDOM"] = self.op_random
        ops["SOUND"] = self.op_sound
        ops["SOUND_TEST"] = lambda: self.p8(0)
        ops["SOUND_READY"] = nop
        ops["INFO"] = self.op_info
        for n in ("OUTPUT_SET_TYPE", "OUTPUT_RESET", "OUTPUT_STOP", "OUTPUT_POWER",
                  "OUTPUT_SPEED", "OUTPUT_START", "OUTPUT_POLARITY", "OUTPUT_READ",
                  "OUTPUT_TEST", "OUTPUT_READY", "OUTPUT_STEP_POWER", "OUTPUT_TIME_POWER",
                  "OUTPUT_STEP_SPEED", "OUTPUT_TIME_SPEED", "OUTPUT_STEP_SYNC",
                  "OUTPUT_TIME_SYNC", "OUTPUT_CLR_COUNT", "OUTPUT_GET_COUNT",
                  "OUTPUT_PRG_STOP"):
            ops[n] = self._output_op(n)
        for n in ("INPUT_READ", "INPUT_READSI", "INPUT_READY", "INPUT_TEST",
                  "INPUT_DEVICE", "INPUT_DEVICE_LIST", "INPUT_READEXT", "INPUT_WRITE",
                  "INPUT_SAMPLE", "INPUT_SET_CONN", "INPUT_IIC_READ", "INPUT_IIC_WRITE"):
            ops[n] = self._input_op(n)
        return ops

    # -- firmware services ----------------------------------------------------
    def _generic(self, name):
        """Consume parameters of opcode `name` (already past the opcode byte),
        returning a list of (type, (buf, off)).  Sub commands are resolved."""
        params = []
        queue = list(isa.op_params(name))
        sub = None
        while queue:
            t = queue.pop(0)
            if t.startswith("SUBP:"):
                table = int(t[5:])
                buf, off = params[-1][1]
                cmd = _s8(buf[off])
                sub = isa.SUBNAMES[table][cmd]
                queue = list(isa.SUBCODES[table][sub][1]) + queue
                continue
            if t.startswith("VALUES:"):
                buf, off = params[-1][1]
                n = struct.unpack_from("<i", bytes(buf[off:off + 4]) + bytes(4), 0)[0]
                queue = [t[7:]] * n + queue
                continue
            ref = self.par()
            if ref[0] is self.value:
                # snapshot constants (the shared Value buffer is overwritten)
                ref = (bytearray(self.value), 0)
            params.append((t, ref))
        return sub, params

    @staticmethod
    def rd(t, ref):
        buf, off = ref
        if t == "8":
            return _s8(buf[off])
        if t == "16":
            return struct.unpack_from("<h", buf, off)[0]
        if t == "F":
            return struct.unpack_from("<f", buf, off)[0]
        if t in ("S",):
            j = off
            while buf[j]:
                j += 1
            return bytes(buf[off:j]).decode("latin-1")
        return struct.unpack_from("<i", buf, off)[0]

    @staticmethod
    def wr(t, ref, v):
        buf, off = ref
        if t == "8":
            buf[off] = int(v) & 0xFF
        elif t == "16":
            struct.pack_into("<H", buf, off, int(v) & 0xFFFF)
        elif t == "F":
            struct.pack_into("<f", buf, off, v)
        else:
            struct.pack_into("<I", buf, off, int(v) & 0xFFFFFFFF)

    def op_math(self):
        cmd = self.g8()
        sub = isa.SUBNAMES[13][cmd]
        if sub in ("MOD8", "MOD16", "MOD32"):
            t = sub[3:]
            g = {"8": self.g8, "16": self.g16, "32": self.g32}[t]
            a, b = g(), g()
            if b == 0:
                raise VMError("MATH %s: division by zero (would crash the firmware)" % sub)
            r = _tmod(a, b)
            {"8": self.p8, "16": self.p16, "32": self.p32}[t](r)
            return
        if sub in ("MOD", "POW"):
            a, b = self.gf(), self.gf()
            try:
                r = math.fmod(a, b) if sub == "MOD" else math.pow(a, b)
            except (ValueError, ZeroDivisionError, OverflowError):
                r = math.nan
            self.pf(r)
            return
        if sub == "TRUNC":
            x = self.gf()
            prec = max(0, min(9, self.g8()))
            if x != x or math.isinf(x):
                self.pf(x)
                return
            m = 10 ** prec
            self.pf(math.trunc(x * m) / m)
            return
        x = self.gf()
        fns = {"EXP": math.exp, "FLOOR": math.floor, "CEIL": math.ceil,
               "ROUND": lambda v: math.floor(v + 0.5) if v >= 0 else math.ceil(v - 0.5),
               "ABS": abs, "NEGATE": lambda v: 0.0 - v, "SQRT": math.sqrt,
               "LOG": math.log10, "LN": math.log, "SIN": lambda v: math.sin(math.radians(v)),
               "COS": lambda v: math.cos(math.radians(v)), "TAN": lambda v: math.tan(math.radians(v)),
               "ASIN": lambda v: math.degrees(math.asin(v)),
               "ACOS": lambda v: math.degrees(math.acos(v)),
               "ATAN": lambda v: math.degrees(math.atan(v))}
        try:
            r = fns[sub](x)
        except (ValueError, OverflowError):
            r = math.nan
        self.pf(float(r))

    def op_ui_write(self):
        cmd = self.g8()
        sub = isa.SUBNAMES[1][cmd]
        if sub == "PUT_STRING":
            self.out.write(self.gstr())
        elif sub == "VALUE8":
            self.out.write(str(self.g8()))
        elif sub == "VALUE16":
            self.out.write(str(self.g16()))
        elif sub == "VALUE32":
            self.out.write(str(self.g32()))
        elif sub == "VALUEF":
            self.out.write("%f" % self.gf())
        elif sub == "FLOATVALUE":
            v, fig, dec = self.gf(), self.g8(), self.g8()
            self.out.write("%*.*f" % (fig, dec, v))
        elif sub == "WRITE_FLUSH":
            self.out.flush()
        else:
            self._skip_sub(1, sub)
            self.log.append(("UI_WRITE", sub))

    def _skip_sub(self, table, sub):
        for t in isa.SUBCODES[table][sub][1]:
            self.par()

    def op_ui_draw(self):
        cmd = self.g8()
        sub = isa.SUBNAMES[2][cmd]
        args = []
        for t in isa.SUBCODES[2][sub][1]:
            ref = self.par()
            if t == "S" or (sub in ("TEXT",) and len(args) == 3):
                buf, off = ref
                j = off
                while buf[j]:
                    j += 1
                args.append(bytes(buf[off:j]).decode("latin-1"))
            else:
                args.append(self.rd(t, (bytearray(ref[0][ref[1]:ref[1] + 4]) + bytearray(4), 0)))
        self.lcd.append((sub, args))
        self.log.append(("UI_DRAW", sub, args))

    def op_ui_button(self):
        cmd = self.g8()
        sub = isa.SUBNAMES[3][cmd]
        types = isa.SUBCODES[3][sub][1]
        if sub in ("PRESSED", "SHORTPRESS", "LONGPRESS", "TESTSHORTPRESS", "TESTLONGPRESS",
                   "GET_BUMBED"):
            btn = self.g8()
            self.p8(1 if self.buttons & (1 << btn) else 0)
        elif sub == "WAIT_FOR_PRESS":
            self.log.append(("UI_BUTTON", "WAIT_FOR_PRESS"))
        else:
            for t in types:
                self.par()
            self.log.append(("UI_BUTTON", sub))

    def op_ui_read(self):
        cmd = self.g8()
        sub = isa.SUBNAMES[0][cmd]
        types = isa.SUBCODES[0][sub][1]
        if sub == "GET_VBATT":
            self.pf(7.8)
        elif sub == "GET_LBATT":
            self.p8(90)
        else:
            for t in types:
                self.par()
            self.log.append(("UI_READ", sub))

    def op_timer_wait(self):
        t = self.g32()
        buf, off = self.par()
        struct.pack_into("<I", buf, off, (int(self.clock_ms) + t) & 0xFFFFFFFF)

    def op_timer_ready(self):
        buf, off = self.par()
        target = struct.unpack_from("<I", buf, off)[0]
        if target > self.clock_ms:
            self.block(float(target))

    def op_random(self):
        lo, hi = self.g16(), self.g16()
        self.p16(self.rng.randint(min(lo, hi), max(lo, hi)))

    def op_sound(self):
        cmd = self.g8()
        sub = isa.SUBNAMES[10][cmd]
        args = []
        for t in isa.SUBCODES[10][sub][1]:
            ref = self.par()
            args.append(self.gstr_ref(ref) if t == "S" else
                        self.rd(t, (bytearray(ref[0][ref[1]:ref[1] + 4]) + bytearray(4), 0)))
        self.log.append(("SOUND", sub, args))

    @staticmethod
    def gstr_ref(ref):
        buf, off = ref
        j = off
        while buf[j]:
            j += 1
        return bytes(buf[off:j]).decode("latin-1")

    def op_info(self):
        cmd = self.g8()
        sub = isa.SUBNAMES[6][cmd]
        for t in isa.SUBCODES[6][sub][1]:
            self.par()

    def _output_op(self, name):
        def f():
            sub, params = self._generic(name)
            vals = []
            for t, ref in params:
                vals.append(self.rd(t, ref))
            ports = [i for i in range(4) if len(vals) > 1 and vals[1] & (1 << i)]
            if name in ("OUTPUT_POWER", "OUTPUT_SPEED"):
                for i in ports:
                    self.motors[i]["power" if name == "OUTPUT_POWER" else "speed"] = vals[2]
            elif name == "OUTPUT_START":
                for i in ports:
                    self.motors[i]["running"] = True
            elif name == "OUTPUT_STOP":
                for i in ports:
                    self.motors[i]["running"] = False
            elif name == "OUTPUT_CLR_COUNT" or name == "OUTPUT_RESET":
                for i in ports:
                    self.motors[i]["tacho"] = 0
            elif name == "OUTPUT_GET_COUNT":
                port = vals[1]
                self.wr("32", params[2][1], self.motors.get(port, {"tacho": 0})["tacho"])
            elif name == "OUTPUT_READ":
                port = vals[1]
                m = self.motors.get(port, {"speed": 0, "tacho": 0})
                self.wr("8", params[2][1], m["speed"])
                self.wr("32", params[3][1], m["tacho"])
            elif name == "OUTPUT_TEST":
                self.wr("8", params[2][1], 0)
            self.log.append((name, vals))
        return f

    def _input_op(self, name):
        def f():
            sub, params = self._generic(name)
            vals = [self.rd(t, ref) if t != "S" else None for t, ref in params]
            if name == "INPUT_READ":
                port = vals[1]
                self.wr("8", params[4][1], int(self.sensors.get(port, 0)))
            elif name == "INPUT_READSI":
                port = vals[1]
                self.wr("F", params[4][1], float(self.sensors.get(port, 0)))
            elif name == "INPUT_DEVICE" and sub == "GET_TYPEMODE":
                self.wr("8", params[3][1], 0)
                self.wr("8", params[4][1], 0)
            elif name == "INPUT_DEVICE" and sub == "READY_SI":
                n = vals[4]
                for k in range(n):
                    port = vals[2]
                    self.wr("F", params[5 + k][1], float(self.sensors.get(port, 0)))
            elif name == "INPUT_DEVICE" and sub in ("READY_PCT", "READY_RAW"):
                n = vals[4]
                for k in range(n):
                    port = vals[2]
                    self.wr("32", params[5 + k][1], int(self.sensors.get(port, 0)))
            self.log.append((name, sub, vals))
        return f


def main_run(argv=None):
    import argparse
    ap = argparse.ArgumentParser(prog="lms-run", description="Run an LMS .rbf image in the simulator")
    ap.add_argument("image")
    ap.add_argument("--trace", action="store_true", help="trace every instruction to stderr")
    ap.add_argument("--max-steps", type=int, default=None)
    ap.add_argument("--realtime", action="store_true", help="sleep in timer waits")
    ap.add_argument("--sensor", action="append", default=[], metavar="PORT=VALUE",
                    help="value returned by INPUT_READ / READSI for a sensor port (0-3)")
    ap.add_argument("--log", action="store_true", help="print firmware service log at exit")
    a = ap.parse_args(argv)
    vm = VM(open(a.image, "rb").read(), trace=a.trace, max_steps=a.max_steps, realtime=a.realtime)
    for s in a.sensor:
        k, v = s.split("=")
        vm.sensors[int(k)] = float(v)
    try:
        rc = vm.run()
    except VMError as e:
        sys.stdout.flush()
        sys.stderr.write("lms-run: %s\n" % e)
        return 70
    sys.stdout.flush()
    if a.log:
        for entry in vm.log:
            sys.stderr.write("%r\n" % (entry,))
    return rc & 0xFF


def main_objdump(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    for f in argv:
        if f.startswith("-"):
            continue
        disassemble(open(f, "rb").read())
    return 0
