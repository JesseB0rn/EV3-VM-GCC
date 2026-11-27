"""Interactive debugger for LMS programs, in the simulator or on a brick.

Targets
-------
* SimTarget runs the image in the simulator with full control: instruction
  and source line breakpoints, single stepping, call stack.
* BrickTarget talks to a running program on an EV3 through direct commands
  (MEMORY_READ / MEMORY_WRITE of the program's globals and locals).  The VM
  cannot be halted from outside, so run control uses the cooperative debug
  stub (<ev3/debug.h>): dbg_break(), function entry breakpoints, stepping
  between function entries and pause requests need a program built with
  -g -finstrument-functions -u __lms_debug (the template's DEBUG=1).

Both targets share the stub protocol, symbol and line information (.dbg
files written by the linker for -g links) and the command language.
"""

import bisect
import io
import json
import os
import shlex
import struct
import sys
import time

from .. import isa
from ..vm import VM, VMError, decode_instruction, fmt_param

# debug block layout (runtime/include/ev3/debug.h)
DBG_MAGIC = 0x43504D49
OFF_REQUEST, OFF_STATE, OFF_RESUME, OFF_REASON = 8, 12, 16, 20
OFF_PC, OFF_FUNC, OFF_ARG, OFF_HOST, OFF_BP = 24, 28, 32, 36, 40
OFF_HEAD, OFF_TAIL, OFF_REGS, OFF_LOG = 72, 76, 80, 256
LOG_SIZE = 1024
NUM_BP = 8
REASONS = {1: "dbg_break", 2: "pause", 3: "breakpoint", 4: "step", 5: "abort"}

REG_ORDER = ["r%d" % i for i in range(32)] + ["fp", "lr", "sp"]


class DebugError(Exception):
    pass


# ---------------------------------------------------------------------------
# Symbols and lines
# ---------------------------------------------------------------------------

def demangle(names):
    """Mangled C++ names -> readable names (host c++filt, if installed)."""
    import shutil
    import subprocess
    tool = shutil.which("c++filt") or shutil.which("llvm-cxxfilt")
    if not names or not tool:
        return {}
    try:
        r = subprocess.run([tool], input="\n".join(names), capture_output=True,
                           text=True, timeout=10)
    except (OSError, subprocess.SubprocessError):
        return {}
    out = r.stdout.splitlines()
    return {m: d for m, d in zip(names, out) if d and d != m} if len(out) == len(names) else {}


class DebugInfo:
    def __init__(self, path=None):
        self.symbols, self.functions, self.lines = {}, [], []
        self.tasks = 0
        self.path = path
        if path and os.path.exists(path):
            d = json.load(open(path))
            self.symbols = d["symbols"]
            self.functions = d["functions"]
            self.lines = d["lines"]
            self.tasks = d.get("tasks", 0)
        self.demangled = demangle([k for k in self.symbols if k.startswith("_Z")])
        self.functions = [[a, e, self.demangled.get(n, n)] for a, e, n in self.functions]
        self.func_starts = [f[0] for f in self.functions]
        self.line_addrs = [l[0] for l in self.lines]
        self.line_starts = {l[0] for l in self.lines if len(l) < 4 or l[3]}

    @property
    def available(self):
        return bool(self.symbols)

    def function_at(self, addr):
        i = bisect.bisect_right(self.func_starts, addr) - 1
        if i >= 0 and addr < self.functions[i][1]:
            return self.functions[i]
        return None

    def line_at(self, addr):
        i = bisect.bisect_right(self.line_addrs, addr) - 1
        if i < 0:
            return None
        f = self.function_at(addr)
        a, file, line = self.lines[i][:3]
        if f and a < f[0]:
            return None
        return file, line

    def describe(self, addr):
        f = self.function_at(addr)
        s = "%d" % addr
        if f:
            s += " <%s+%d>" % (f[2], addr - f[0])
        l = self.line_at(addr)
        if l:
            s += " at %s:%d" % (os.path.basename(l[0]), l[1])
        return s

    def lookup(self, name):
        s = self.symbols.get(name)
        if s is None:
            for m, d in self.demangled.items():
                if d == name:
                    return self.symbols[m]
        return s

    def resolve_code(self, spec):
        """function name, FILE:LINE, or a number -> code address."""
        spec = spec.strip().lstrip("*")
        if spec.isdigit() or spec.startswith("0x"):
            return int(spec, 0)
        if ":" in spec and spec.rsplit(":", 1)[1].isdigit():
            file, line = spec.rsplit(":", 1)
            line = int(line)
            best = None
            for a, f, l in (x[:3] for x in self.lines):
                if os.path.basename(f) == os.path.basename(file) and l >= line:
                    if best is None or (l, a) < (best[1], best[0]):
                        best = (a, l)
            if best is None:
                raise DebugError("no code for %s" % spec)
            return best[0]
        s = self.symbols.get(spec)
        if not s:
            # C++: demangled name, with or without the parameter list
            matches = [m for m, d in self.demangled.items()
                       if d == spec or d.split("(")[0] == spec]
            if len(matches) > 1:
                raise DebugError("%s is ambiguous: %s" % (spec, ", ".join(
                    sorted(self.demangled[m] for m in matches))))
            if matches:
                s = self.symbols[matches[0]]
        if not s or s["kind"] != "code":
            raise DebugError("no function %s" % spec)
        return s["addr"]


# ---------------------------------------------------------------------------
# Targets
# ---------------------------------------------------------------------------

class Target:
    has_stepping = False

    def read(self, objid, off, n):
        raise NotImplementedError

    def write(self, objid, off, data):
        raise NotImplementedError

    def running(self):
        raise NotImplementedError

    def read32(self, objid, off):
        return struct.unpack("<i", self.read(objid, off, 4))[0]

    def write32(self, objid, off, v):
        self.write(objid, off, struct.pack("<i", v))


class SimTarget(Target):
    has_stepping = True

    def __init__(self, image, out=None):
        self.image = image
        self.out = out or sys.stdout
        self.quiet = False          # program output comes through the stub's log
        self.restart()

    def restart(self):
        self.vm = VM(self.image, stdout=io.StringIO() if self.quiet else self.out)
        self.vm.track_calls = True

    def read(self, objid, off, n):
        ram = self.vm.globals if objid == 0 else self.vm.locals
        return bytes(ram[off:off + n]) + bytes(max(0, off + n - len(ram)))

    def write(self, objid, off, data):
        ram = self.vm.globals if objid == 0 else self.vm.locals
        ram[off:off + len(data)] = data

    def running(self):
        return not self.vm.halted


class BrickTarget(Target):
    def __init__(self, brick, slot=1):
        self.brick = brick
        self.slot = slot

    def read(self, objid, off, n):
        return self.brick.memory_read(objid, off, n, slot=self.slot)

    def write(self, objid, off, data):
        self.brick.memory_write(objid, off, data, slot=self.slot)

    def running(self):
        return self.brick.program_status(self.slot) in ("running", "waiting")


# ---------------------------------------------------------------------------
# Debugger
# ---------------------------------------------------------------------------

HELP = """\
Commands (abbreviations in brackets):
  run [r]              (re)start the program
  continue [c]         continue until a breakpoint / halt / exit
  step [s]             sim: next source line, entering calls
                       brick: run to the next instrumented function entry
  next [n]             sim: next source line, stepping over calls
  stepi [si]           sim: one VM instruction
  finish               sim: run until the current function returns
  pause                brick: ask the program to halt at the next check point
  break [b] LOC        breakpoint at FUNCTION, FILE:LINE or *ADDRESS
  delete [d] [N]       delete breakpoint N (all without N)
  info b|functions|threads|status
  regs                 registers (snapshot at the halt, or live)
  print [p][/FMT] X    value of symbol, $reg, @address (FMT: d u x f s c)
  x[/N] X              hex dump N bytes at X
  set X = VALUE        write an int / float value
  bt                   call stack
  list [l]             source around the current line
  disas [ADDR] [N]     disassemble
  console              (brick) show program output until Ctrl-C
  kill                 stop the program
  quit [q]
"""


class Debugger:
    def __init__(self, target, image, info, out=sys.stdout, slot=1):
        self.t = target
        self.image = image
        self.info = info
        self.out = out
        self.slot = slot
        self.breaks = []            # [(spec, addr)]
        self.block = None
        self.halt = None            # current halt info dict
        self.last_cmd = ""
        self.find_block()
        if self.block is not None and isinstance(target, SimTarget):
            target.quiet = True
            target.vm.out = io.StringIO()

    # -- helpers --------------------------------------------------------------
    def say(self, *a):
        print(*a, file=self.out)
        self.out.flush()

    def find_block(self):
        s = self.info.lookup("__lms_debug")
        if s:
            self.block = s["addr"]
            return
        # Fall back to scanning the initialised data for the magic.
        size = struct.unpack_from("<I", self.image, 12)[0]
        if isinstance(self.t, SimTarget):
            data = self.t.read(0, 0, size)
            i = data.find(struct.pack("<I", DBG_MAGIC) + struct.pack("<I", 1))
            if i >= 0 and i % 4 == 0:
                self.block = i

    def stub_ok(self):
        return self.block is not None and self.t.read32(0, self.block) == DBG_MAGIC

    def attach(self, pause=False):
        """Mark the debugger as present; with PAUSE the stub halts the
        program before main (debug builds wait 1.5 s for a debugger)."""
        if self.block is not None:
            try:
                if pause:
                    self.t.write32(0, self.block + OFF_REQUEST, 1)
                self.t.write32(0, self.block + OFF_HOST, 1)
            except Exception:
                pass

    def detach(self):
        if self.block is not None and self.t.running():
            self.t.write32(0, self.block + OFF_HOST, 0)
            self.t.write32(0, self.block + OFF_RESUME, 1)

    def drain_log(self):
        if self.block is None:
            return
        head, tail = struct.unpack("<II", self.t.read(0, self.block + OFF_HEAD, 8))
        if head == tail or head >= LOG_SIZE or tail >= LOG_SIZE:
            return
        if head > tail:
            data = self.t.read(0, self.block + OFF_LOG + tail, head - tail)
        else:
            data = (self.t.read(0, self.block + OFF_LOG + tail, LOG_SIZE - tail)
                    + self.t.read(0, self.block + OFF_LOG, head))
        self.t.write32(0, self.block + OFF_TAIL, head)
        self.out.write(data.decode("latin-1"))
        self.out.flush()

    def stub_halted(self):
        if self.block is None:
            return None
        hdr = self.t.read(0, self.block, OFF_REGS)
        state = struct.unpack_from("<i", hdr, OFF_STATE)[0]
        if state == 2:
            return {"exiting": True}
        if state != 1:
            return None
        reason, pc, func, arg = struct.unpack_from("<iiii", hdr, OFF_REASON)
        return {"reason": REASONS.get(reason, str(reason)), "pc": pc, "func": func, "arg": arg,
                "stub": True}

    def stub_resume(self, mode=1):
        self.t.write32(0, self.block + OFF_RESUME, mode)
        # wait until the program left the halt loop
        for _ in range(200):
            if self.t.read32(0, self.block + OFF_STATE) != 1:
                break
            if isinstance(self.t, SimTarget):
                for _ in range(50):
                    self.t.vm.step()
            else:
                time.sleep(0.02)

    def report(self, h):
        if h.get("exiting"):
            # program is ending: take the last output, then let it go
            self.drain_log()
            self.t.write32(0, self.block + OFF_RESUME, 1)
            self.halt = {"exit": None}
            self.say("[program exiting]")
            return
        self.halt = h
        if "exit" in h:
            if h["exit"] is not None:
                self.say("[program exited with status %d]" % h["exit"])
            return
        where = h["pc"]
        if self.info.tasks and not (h.get("stub") and h["reason"] == "pause" and h["arg"] == -1):
            self.say("[%s]" % self.thread_name(h))
        if h.get("stub"):
            if h["reason"] == "pause" and h["arg"] == -1:
                self.say("paused at program start - set breakpoints, then 'c'")
                return
            if h["reason"] == "pause" and not h["func"]:
                # halted in a function exit hook: report the caller ($lr)
                lr = self.t.read32(0, self.block + OFF_REGS + isa.REGS["lr"])
                self.say("paused in %s" % self.info.describe(max(0, lr - 1)))
                self.show_line(max(0, lr - 1))
                return
            if h["reason"] in ("breakpoint", "step", "pause") and h["func"]:
                where = h["func"]
                self.say("%s: entering %s" % (h["reason"], self.info.describe(where)))
            else:
                self.say("%s(%d) at %s" % (h["reason"], h["arg"], self.info.describe(max(0, where - 1))))
        else:
            self.say("%s at %s" % (h.get("reason", "stopped"), self.info.describe(where)))
        self.show_line(where if not h.get("stub") or h["func"] else max(0, where - 1))

    def thread_name(self, h=None):
        """'main' or 'task N' for the thread of the current halt."""
        h = h if h is not None else (self.halt or {})
        if h.get("stub"):
            tid = self.t.read32(0, self.block + OFF_REGS + isa.REGS["tid"])
        elif isinstance(self.t, SimTarget):
            tid = self.t.vm.thread - 1
        else:
            return "?"
        return "main" if tid == 0 else "task %d" % tid

    def threads(self):
        self.say("  main    (thread 0)")
        tbl = self.info.lookup("__lms_tasks")
        if not tbl or not self.info.tasks:
            return
        raw = self.t.read(0, tbl["addr"], 16 * self.info.tasks)
        for i in range(self.info.tasks):
            fn, arg, state, gen = struct.unpack_from("<iiii", raw, 16 * i)
            where = ""
            if isinstance(self.t, SimTarget):
                o = self.t.vm.objs[i + 1]
                ip = self.t.vm.ip if self.t.vm.cur == i + 1 else o["ip"]
                if o["running"]:
                    where = "  at " + self.info.describe(ip)
            self.say("  task %d  %s%s" % (i + 1, ("running %s(arg %d)" % (
                self.info.function_at(fn)[2] if self.info.function_at(fn) else fn, arg))
                if state else "free", where))

    def show_line(self, addr, context=0):
        l = self.info.line_at(addr)
        if not l:
            return
        file, line = l
        try:
            src = open(file, errors="replace").read().splitlines()
        except OSError:
            return
        for n in range(max(1, line - context), min(len(src), line + context) + 1):
            mark = "=>" if n == line else "  "
            self.say("%s %4d  %s" % (mark, n, src[n - 1]))

    def current_pc(self):
        if self.halt and self.halt.get("stub") and self.halt["reason"] == "pause" \
                and not self.halt["func"] and self.halt["arg"] != -1:
            return max(0, self.t.read32(0, self.block + OFF_REGS + isa.REGS["lr"]) - 1)
        if self.halt and self.halt.get("stub"):
            return self.halt["func"] or max(0, self.halt["pc"] - 1)
        if isinstance(self.t, SimTarget):
            return self.t.vm.ip
        return None

    # -- simulator run control -------------------------------------------------
    def sim_run(self, mode):
        vm = self.t.vm
        addrs = {a for _, a in self.breaks}
        start_depth = len(vm.call_stack)
        start_line = self.info.line_at(vm.ip)
        first = True
        n = 0
        try:
            while True:
                if vm.halted:
                    self.drain_log()
                    self.report({"exit": vm.exit_code()})
                    return
                ip = vm.ip
                if not first:
                    if ip in addrs:
                        self.drain_log()
                        self.report({"reason": "breakpoint", "pc": ip})
                        return
                    if mode == "stepi":
                        self.report({"reason": "step", "pc": ip})
                        return
                    if mode in ("step", "next") and ip in self.info.line_starts:
                        l = self.info.line_at(ip)
                        if l and l != start_line and (mode == "step" or len(vm.call_stack) <= start_depth):
                            self.drain_log()
                            self.report({"reason": "step", "pc": ip})
                            return
                    if mode == "finish" and len(vm.call_stack) < start_depth:
                        self.report({"reason": "finished", "pc": ip})
                        return
                vm.step()
                first = False
                n += 1
                if n % 2000 == 0 and self.block is not None:
                    self.drain_log()
                    h = self.stub_halted()
                    if h and h.get("exiting"):
                        self.drain_log()
                        self.t.write32(0, self.block + OFF_RESUME, 1)
                    elif h:
                        self.report(h)
                        return
        except KeyboardInterrupt:
            self.report({"reason": "interrupted", "pc": vm.ip})
        except VMError as e:
            self.say("VM error: %s" % e)
            self.report({"reason": "fault", "pc": vm.ip})

    # -- brick run control -----------------------------------------------------
    def brick_wait(self):
        from .ev3com import ProgramNotRunning
        try:
            self._brick_wait()
        except ProgramNotRunning:
            self.say("[program stopped]")
            self.halt = {"exit": None}

    def _brick_wait(self):
        last_status = time.time()
        try:
            while True:
                self.drain_log()
                h = self.stub_halted()
                if h and h.get("exiting"):
                    self.report(h)
                elif h:
                    self.report(h)
                    return
                if time.time() - last_status > 1.0:
                    last_status = time.time()
                    if not self.t.running():
                        self.drain_log()
                        self.say("[program stopped]")
                        self.halt = {"exit": 0}
                        return
                time.sleep(0.1)
        except KeyboardInterrupt:
            self.say("\n[pause requested]")
            if self.block is not None:
                self.t.write32(0, self.block + OFF_REQUEST, 1)
                t0 = time.time()
                while time.time() - t0 < 2.0:
                    h = self.stub_halted()
                    if h:
                        self.report(h)
                        return
                    time.sleep(0.1)
            self.say("program did not reach a check point (build with DEBUG=1 / "
                     "-finstrument-functions); it keeps running")
            self.halt = None

    def resume(self, mode):
        """mode: continue / step / next / stepi / finish"""
        if self.halt and "exit" in self.halt:
            raise DebugError("the program is not running (use run)")
        h = self.halt
        self.halt = None
        if h and h.get("stub"):
            stub_mode = 2 if mode == "step" and not isinstance(self.t, SimTarget) else 1
            self.stub_resume(stub_mode)
            if isinstance(self.t, SimTarget) and mode != "continue":
                # leave the stub, then step in user code
                pass
        if isinstance(self.t, SimTarget):
            self.sim_run(mode)
        else:
            if mode not in ("continue", "step"):
                raise DebugError("%s needs the simulator; on the brick use step / continue" % mode)
            self.brick_wait()

    def sync_breakpoints(self):
        if self.block is None or isinstance(self.t, SimTarget):
            return
        addrs = [a for spec, a in self.breaks][:NUM_BP]
        addrs += [0] * (NUM_BP - len(addrs))
        self.t.write(0, self.block + OFF_BP, struct.pack("<%di" % NUM_BP, *addrs))

    # -- values ------------------------------------------------------------------
    def regs(self):
        """-> (dict name -> int, source)"""
        if self.halt and self.halt.get("stub"):
            raw = self.t.read(0, self.block + OFF_REGS, 176)
            src = "snapshot at halt"
        else:
            raw = self.t.read(1, 0, 176)
            src = "live"
        return {r: struct.unpack_from("<i", raw, isa.REGS[r])[0] for r in REG_ORDER}, src

    def location(self, expr):
        """-> (objid, offset, size)"""
        e = expr.strip()
        if e.startswith("$"):
            name = e[1:]
            if name not in isa.REGS:
                raise DebugError("unknown register %s" % e)
            if self.halt and self.halt.get("stub") and isa.REGS[name] < 176:
                return 0, self.block + OFF_REGS + isa.REGS[name], 4
            return 1, isa.REGS[name], 4
        off = 0
        for sep in ("+", "-"):
            if sep in e[1:]:
                base, k = e.rsplit(sep, 1)
                off = int(k, 0) * (1 if sep == "+" else -1)
                e = base.strip()
                break
        if e.startswith("@"):
            return 0, int(e[1:], 0) + off, 4
        if e[:1].isdigit():
            return 0, int(e, 0) + off, 4
        s = self.info.lookup(e)
        if not s:
            raise DebugError("no symbol %s" % e)
        if s["kind"] == "code":
            raise DebugError("%s is a function (address %d)" % (e, s["addr"]))
        return 0, s["addr"] + off, s.get("size", 4) if not off else 4

    def format_value(self, data, fmt):
        n = len(data)
        if fmt == "s":
            return repr(data.split(b"\0")[0].decode("latin-1"))
        if fmt == "f" and n >= 4:
            return "%g" % struct.unpack_from("<f", data)[0]
        if fmt == "c":
            return repr(chr(data[0]))
        if n in (1, 2, 4, 8):
            signed = int.from_bytes(data, "little", signed=True)
            unsigned = int.from_bytes(data, "little")
            if fmt == "x":
                return "0x%0*x" % (2 * n, unsigned)
            if fmt == "u":
                return str(unsigned)
            if fmt == "d":
                return str(signed)
            s = "%d (0x%0*x)" % (signed, 2 * n, unsigned)
            if n == 4:
                f = struct.unpack_from("<f", data)[0]
                if 1e-6 < abs(f) < 1e9:
                    s += " float %g" % f
            return s
        return " ".join("%02x" % b for b in data[:64]) + (" ..." if n > 64 else "")

    # -- commands ---------------------------------------------------------------
    def onecmd(self, line):
        line = line.strip()
        if not line:
            line = self.last_cmd if self.last_cmd.split()[:1] in (["s"], ["n"], ["si"], ["step"],
                                                                    ["next"], ["stepi"]) else ""
            if not line:
                return True
        self.last_cmd = line
        cmd, _, arg = line.partition(" ")
        fmt = ""
        if "/" in cmd:
            cmd, fmt = cmd.split("/", 1)
        arg = arg.strip()
        try:
            return self.dispatch(cmd, fmt, arg)
        except (DebugError, ValueError, KeyError) as e:
            self.say("error: %s" % e)
        except Exception as e:          # protocol errors (EV3Error) and friends
            if type(e).__name__ in ("EV3Error", "ProgramNotRunning"):
                self.say("error: %s" % e)
            else:
                raise
        return True

    def dispatch(self, cmd, fmt, arg):
        sim = isinstance(self.t, SimTarget)
        if cmd in ("q", "quit", "exit"):
            return False
        if cmd in ("h", "help", "?"):
            self.say(HELP)
        elif cmd in ("r", "run"):
            if sim:
                self.t.restart()
                self.halt = None
                self.attach()
                self.sim_run("continue")
            else:
                self.restart_brick()
        elif cmd in ("c", "continue"):
            self.resume("continue")
        elif cmd in ("s", "step"):
            self.resume("step")
        elif cmd in ("n", "next"):
            self.resume("next")
        elif cmd in ("si", "stepi"):
            if not sim:
                raise DebugError("stepi needs the simulator")
            self.resume("stepi")
        elif cmd == "finish":
            self.resume("finish")
        elif cmd == "pause":
            if self.block is None:
                raise DebugError("no debug stub in this program")
            self.t.write32(0, self.block + OFF_REQUEST, 1)
            if not sim:
                self.brick_wait()
        elif cmd in ("b", "break"):
            if not arg:
                raise DebugError("break needs a location")
            addr = self.info.resolve_code(arg)
            if not sim:
                f = self.info.function_at(addr)
                if not f:
                    raise DebugError("on the brick breakpoints are function entries")
                if f[0] != addr:
                    self.say("note: on the brick this stops at the entry of %s" % f[2])
                addr = f[0]
                if self.block is None:
                    raise DebugError("no debug stub in this program")
                if len(self.breaks) >= NUM_BP:
                    raise DebugError("at most %d breakpoints" % NUM_BP)
            self.breaks.append((arg, addr))
            self.sync_breakpoints()
            self.say("breakpoint %d at %s" % (len(self.breaks), self.info.describe(addr)))
        elif cmd in ("d", "delete"):
            if arg:
                del self.breaks[int(arg) - 1]
            else:
                self.breaks = []
            self.sync_breakpoints()
        elif cmd in ("i", "info"):
            if arg.startswith("b"):
                for i, (spec, a) in enumerate(self.breaks, 1):
                    self.say("%d  %-20s %s" % (i, spec, self.info.describe(a)))
                if not self.breaks:
                    self.say("no breakpoints")
            elif arg.startswith("t"):
                self.threads()
            elif arg.startswith("f"):
                for a, e, name in self.info.functions:
                    self.say("%6d-%-6d %s" % (a, e, name))
            elif arg.startswith("r"):
                self.dispatch("regs", "", "")
            else:
                self.say("program: %s" % ("running" if self.t.running() else "stopped"))
                self.say("debug stub: %s" % ("present" if self.block is not None else "absent"))
                if self.halt:
                    self.say("halted: %s" % self.halt)
        elif cmd in ("regs", "registers"):
            r, src = self.regs()
            self.say("registers (%s):" % src)
            for i in range(0, len(REG_ORDER), 4):
                self.say("  " + "  ".join("%-4s %11d" % (n, r[n]) for n in REG_ORDER[i:i + 4]))
            self.say("  lr -> %s" % self.info.describe(r["lr"]))
        elif cmd in ("p", "print"):
            obj, off, size = self.location(arg)
            data = self.t.read(obj, off, size if fmt != "s" else 128)
            self.say("%s = %s" % (arg, self.format_value(data, fmt)))
        elif cmd == "x":
            n = int(fmt) if fmt.isdigit() else 64
            obj, off, _ = self.location(arg)
            data = self.t.read(obj, off, n)
            for i in range(0, n, 16):
                chunk = data[i:i + 16]
                self.say("%6d: %-48s %s" % (off + i, " ".join("%02x" % b for b in chunk),
                                            "".join(chr(b) if 32 <= b < 127 else "." for b in chunk)))
        elif cmd == "set":
            target, _, value = arg.partition("=")
            obj, off, size = self.location(target)
            value = value.strip()
            if "." in value or value.endswith("f"):
                data = struct.pack("<f", float(value.rstrip("f")))
            else:
                v = int(value, 0)
                size = size if size in (1, 2, 4, 8) else 4
                data = (v & ((1 << (8 * size)) - 1)).to_bytes(size, "little")
            self.t.write(obj, off, data)
        elif cmd in ("bt", "backtrace", "where"):
            pc = self.current_pc()
            if pc is not None:
                self.say("#0  %s" % self.info.describe(pc))
            h = self.halt or {}
            if h.get("stub") and h.get("func"):
                self.say("#1  %s" % self.info.describe(max(0, h["arg"] - 1)))
            elif sim and not h.get("stub"):
                for i, (ret, site, target) in enumerate(reversed(self.t.vm.call_stack), 1):
                    self.say("#%d  %s" % (i, self.info.describe(site)))
            else:
                r, _ = self.regs()
                self.say("#1  %s (from $lr)" % self.info.describe(r["lr"]))
        elif cmd in ("l", "list"):
            pc = self.current_pc()
            if pc is None:
                raise DebugError("no current location")
            self.show_line(pc, context=5)
        elif cmd == "disas":
            parts = arg.split()
            pc = self.current_pc()
            start = self.info.resolve_code(parts[0]) if parts else (pc if pc is not None else 28)
            count = int(parts[1]) if len(parts) > 1 else 12
            self.disas(start, count, pc)
        elif cmd == "console":
            if sim:
                raise DebugError("program output is shown directly in the simulator")
            try:
                while True:
                    self.drain_log()
                    time.sleep(0.2)
            except KeyboardInterrupt:
                pass
        elif cmd == "kill":
            if sim:
                self.t.vm.halted = True
            else:
                self.t.brick.stop_program(self.slot)
            self.halt = {"exit": 0}
        else:
            raise DebugError("unknown command %s (try help)" % cmd)
        return True

    def disas(self, start, count, pc=None):
        img = self.image
        f = self.info.function_at(start)
        i = f[0] if f and f[0] <= start else start
        # decode from the function start so instruction boundaries are right
        while i < len(img) and count > 0:
            try:
                nxt, name, params, sub = decode_instruction(img, i)
            except Exception:
                break
            if nxt > start:
                ps = [fmt_param(t, p) for t, p in params]
                if sub:
                    ps[0] = sub
                if name in isa.BRANCH_OPS and params and params[-1][1]["kind"] == "const":
                    ps[-1] += "  ; -> %s" % self.info.describe(nxt + params[-1][1]["value"])
                mark = "=>" if i == pc else "  "
                self.say("%s %6d: %-12s %s" % (mark, i, name, ", ".join(ps)))
                count -= 1
            i = nxt

    def restart_brick(self):
        raise DebugError("restart is handled by impactor debug (use kill and run again)")

    def loop(self, inp=None):
        interactive = inp is None and sys.stdin.isatty()
        while True:
            try:
                if interactive:
                    line = input("(impactor) ")
                else:
                    line = (inp or sys.stdin).readline()
                    if not line:
                        break
                    self.say("(impactor) " + line.rstrip())
            except EOFError:
                break
            except KeyboardInterrupt:
                self.say("")
                continue
            if not self.onecmd(line):
                break
