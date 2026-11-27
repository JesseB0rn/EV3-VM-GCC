"""Linker: relocatable LMS objects (+ archives) -> executable .rbf image.

Memory model
------------
* All code of the program lives in one VMTHREAD object.  Code addresses are
  byte offsets from the start of the image; calls/returns are relative jumps
  through a computed offset (see asm.py pseudo instructions).
* All C data lives in the VM global variables.  A data address is a byte
  offset into the globals.  Layout:

      0 .. 3            null guard
      .rodata/.data     initialised by the startup code
      .bss / COMMON     zero (the VM clears all globals on program start)
      heap              __heap_start .. __heap_end
      stack             __stack_limit .. __stack_top (grows downwards)

* The image contains no raw data (the firmware validator would reject it), so
  initialised data is written by generated MOVE32_32 instructions in the
  startup code, which then sets up the stack and calls main().
"""

import json
import os
import struct
import sys

from . import isa
from .asm import Assembler, AsmError, e_const, expand_params


class LinkError(Exception):
    pass


# ---------------------------------------------------------------------------
# Archives (standard System V / GNU "ar" format, written by lms-ar)
# ---------------------------------------------------------------------------

def read_archive(path):
    data = open(path, "rb").read()
    if not data.startswith(b"!<arch>\n"):
        raise LinkError("%s: not an archive" % path)
    pos = 8
    members = []
    longnames = b""
    while pos + 60 <= len(data):
        hdr = data[pos:pos + 60]
        name = hdr[0:16].decode("latin-1").rstrip()
        size = int(hdr[48:58].decode().strip())
        body = data[pos + 60:pos + 60 + size]
        pos += 60 + size + (size & 1)
        if name == "/" or name == "/SYM64/" or name.startswith("__.SYMDEF"):
            continue
        if name == "//":
            longnames = body
            continue
        if name.startswith("/") and name[1:].isdigit():
            off = int(name[1:])
            end = longnames.index(b"/\n", off)
            name = longnames[off:end].decode("latin-1")
        elif name.startswith("#1/"):
            n = int(name[3:])
            name, body = body[:n].rstrip(b"\0").decode("latin-1"), body[n:]
        name = name.rstrip("/")
        members.append((name, body))
    return members


def load_object_bytes(name, body):
    try:
        obj = json.loads(body)
    except ValueError:
        raise LinkError("%s: not an LMS object file" % name)
    if obj.get("format") != "lmsobj-1":
        raise LinkError("%s: unsupported object format" % name)
    obj["file"] = name
    return obj


def defined_globals(obj):
    out = set()
    labels = set()
    for s in obj["sections"].values():
        for it in s["items"]:
            if it[0] == "label":
                labels.add(it[0 + 1])
    labels |= set(obj["equs"])
    for g in obj["globals"]:
        if g in labels:
            out.add(g)
    return out


def referenced_symbols(obj):
    refs = set()

    def scan(x):
        if isinstance(x, dict):
            if "s" in x and isinstance(x["s"], dict) and "c" in x:
                refs.update(x["s"].keys())
            else:
                for v in x.values():
                    scan(v)
        elif isinstance(x, list):
            for v in x:
                scan(v)

    for s in obj["sections"].values():
        scan(s["items"])
    for e in obj["equs"].values():
        scan(e)
    return refs


# ---------------------------------------------------------------------------
# Parameter encoding
# ---------------------------------------------------------------------------

def wrap(v, bits):
    m = 1 << bits
    v &= m - 1
    return v - m if v & (m >> 1) else v


SPECIAL = {("8", -128): "k80", ("16", -32768): "k8000", ("32", -2147483648): "kmin"}


def canon_const(t, v):
    """Return ("c", value) or ("lv", offset) for a constant of param type t."""
    if t == "8":
        v = wrap(v, 8)
    elif t == "16":
        v = wrap(v, 16)
    elif t in ("32", "F", "V", "S"):
        v = wrap(v, 32)
    reg = SPECIAL.get(("32" if t in ("V", "S") else t, v))
    if reg:
        return ("lv", isa.REGS[reg])
    return ("c", v)


def const_size(v):
    if -32 <= v <= 31:
        return 1
    if -128 <= v <= 127:
        return 2
    if -32768 <= v <= 32767:
        return 3
    return 5


def var_size(off, handle=False):
    if off < 32 and not handle:
        return 1
    if off < 0x100:
        return 2
    if off < 0x10000:
        return 3
    return 5


def enc_const(v, w):
    if w == 1:
        return bytes([v & 0x3F])
    if w == 2:
        return bytes([0x81, v & 0xFF])
    if w == 3:
        return bytes([0x82]) + struct.pack("<H", v & 0xFFFF)
    return bytes([0x83]) + struct.pack("<I", v & 0xFFFFFFFF)


def enc_var(off, glob, handle, w):
    if w == 1:
        return bytes([0x40 | (0x20 if glob else 0) | off])
    b = 0xC0 | (0x20 if glob else 0) | (0x10 if handle else 0)
    if w == 2:
        return bytes([b | 1, off])
    if w == 3:
        return bytes([b | 2]) + struct.pack("<H", off)
    return bytes([b | 3]) + struct.pack("<I", off)


# ---------------------------------------------------------------------------
# Linker
# ---------------------------------------------------------------------------

class Linker:
    def __init__(self, stack=isa.DEFAULT_STACK, heap=isa.DEFAULT_HEAP,
                 slot=isa.DEFAULT_SLOT, entry="main", undefined=(), tasks=None,
                 task_stack=isa.DEFAULT_TASK_STACK, gc=True):
        self.force_undefined = set(undefined)
        self.tasks = tasks              # None: automatic (see link())
        self.gc = gc
        self.task_stack = task_stack
        self.ntasks = 0
        self.stack = stack
        self.heap = heap
        self.slot = slot
        self.entry = entry
        self.objects = []

    # -- input --------------------------------------------------------------
    def add_object(self, obj):
        self.objects.append(obj)

    def resolve_archives(self, archives):
        """Pull archive members that define currently undefined symbols."""
        changed = True
        loaded = set()
        while changed:
            changed = False
            defined = set()
            refs = set()
            for o in self.objects:
                defined |= defined_globals(o) | set(o["commons"])
                refs |= referenced_symbols(o) - set(o["weak"])
            refs |= self.force_undefined
            undefined = refs - defined - self.linker_symbols()
            undefined.add(self.entry) if self.entry not in defined else None
            if not undefined:
                break
            for path, members in archives:
                for name, body in members:
                    key = (path, name)
                    if key in loaded:
                        continue
                    obj = load_object_bytes("%s(%s)" % (path, name), body)
                    if defined_globals(obj) & undefined:
                        self.objects.append(obj)
                        loaded.add(key)
                        changed = True
                        defined |= defined_globals(obj)
                        undefined -= defined

    @staticmethod
    def linker_symbols():
        return {"__lms_slot", "__heap_start", "__heap_end", "__stack_top",
                "__stack_limit", "__data_start", "__bss_start", "__bss_end",
                "__end", "__lms_exit", "__global_bytes", "__lms_start",
                "__lms_tasks", "__lms_ntasks", "__lms_task_stack"}

    # -- COMDAT groups and unused sections ------------------------------------
    def drop_duplicate_groups(self):
        """Keep the first copy of every COMDAT group (C++ inline functions,
        templates, vtables), drop the others."""
        seen = set()
        for o in self.objects:
            groups = {s.get("group") for s in o["sections"].values()} - {None}
            for key in [k for k, s in o["sections"].items() if s.get("group") in seen]:
                del o["sections"][key]
            seen |= groups

    def gc_sections(self):
        """Drop code / data sections nothing reachable refers to."""
        owner = {}                          # global symbol -> (obj index, section key)
        owner_weak = {}
        local_owner = []
        for n, o in enumerate(self.objects):
            loc = {}
            for key, s in o["sections"].items():
                for it in s["items"]:
                    if it[0] == "label":
                        loc[it[1]] = key
            local_owner.append(loc)
            for g in o["globals"]:
                if g not in loc:
                    continue
                weak = g in o["weak"]
                if g not in owner or (owner_weak[g] and not weak):
                    owner[g] = (n, loc[g])
                    owner_weak[g] = weak

        def refs(n, key):
            out = set()

            def scan(x):
                if isinstance(x, dict):
                    if "c" in x and "s" in x and isinstance(x["s"], dict):
                        out.update(x["s"].keys())
                    else:
                        for v in x.values():
                            scan(v)
                elif isinstance(x, list):
                    for v in x:
                        scan(v)
            scan(self.objects[n]["sections"][key]["items"])
            return out

        live = set()
        work = []

        def mark_symbol(n, sym):
            if sym in local_owner[n] and sym not in self.objects[n]["globals"]:
                work.append((n, local_owner[n][sym]))
            elif sym in owner:
                work.append(owner[sym])

        for sym in {self.entry} | self.force_undefined | {"__lms_debug"}:
            if sym in owner:
                work.append(owner[sym])
        for n, o in enumerate(self.objects):
            for key, s in o["sections"].items():
                if s["kind"] in ("init", "fini") or s["kind"] is None:
                    work.append((n, key))
        while work:
            item = work.pop()
            if item in live:
                continue
            live.add(item)
            n, key = item
            for sym in refs(n, key):
                mark_symbol(n, sym)
        removed = 0
        for n, o in enumerate(self.objects):
            for key in list(o["sections"]):
                if (n, key) not in live:
                    removed += 1
                    del o["sections"][key]
        return removed

    # -- symbol scoping -----------------------------------------------------
    def qualify(self):
        """Rename object local symbols to '#<n>#name'."""
        self.gdefs = {}
        for n, o in enumerate(self.objects):
            labels = set(o["equs"])
            for s in o["sections"].values():
                for it in s["items"]:
                    if it[0] == "label":
                        labels.add(it[1])
            glob = set(o["globals"]) & labels
            local = labels - glob
            ren = {l: "#%d#%s" % (n, l) for l in local}
            o["_ren"] = ren

            def fix(x):
                if isinstance(x, dict):
                    if "c" in x and "s" in x and isinstance(x["s"], dict):
                        x["s"] = {ren.get(k, k): v for k, v in x["s"].items()}
                    else:
                        for v in x.values():
                            fix(v)
                elif isinstance(x, list):
                    for v in x:
                        fix(v)

            for s in o["sections"].values():
                for it in s["items"]:
                    if it[0] == "label":
                        it[1] = ren.get(it[1], it[1])
                    else:
                        fix(it)
            o["equs"] = {ren.get(k, k): v for k, v in o["equs"].items()}
            o["sizes"] = {ren.get(k, k): v for k, v in o.get("sizes", {}).items()}
            o["types"] = {ren.get(k, k): v for k, v in o.get("types", {}).items()}
            for v in o["equs"].values():
                fix(v)
            weak = set(o["weak"])
            for g in glob:
                if g in self.gdefs:
                    prev_n, prev_weak = self.gdefs[g]
                    if prev_weak and g not in weak:
                        self.gdefs[g] = (n, False)
                    elif not prev_weak and g not in weak:
                        raise LinkError("multiple definition of %s (%s and %s)"
                                        % (g, self.objects[prev_n]["file"], o["file"]))
                else:
                    self.gdefs[g] = (n, g in weak)
        # Drop duplicate weak definitions: rename losing copies.
        for n, o in enumerate(self.objects):
            for s in o["sections"].values():
                for it in s["items"]:
                    if it[0] == "label" and it[1] in self.gdefs and self.gdefs[it[1]][0] != n:
                        it[1] = "#%d#dup#%s" % (n, it[1])

    # -- data layout --------------------------------------------------------
    def layout_data(self):
        self.syms = {}
        mem = bytearray(isa.NULL_GUARD)
        self.fixups = []          # (offset, size, expr)
        self.init_entries = []
        self.fini_entries = []

        def place(items, bss=False, collect=None):
            for it in items:
                k = it[0]
                if k == "label":
                    if it[1] in self.syms:
                        raise LinkError("symbol %s defined twice" % it[1])
                    self.syms[it[1]] = ("data", len(mem))
                elif k == "align":
                    while len(mem) % it[1]:
                        mem.append(0)
                elif k == "zero":
                    mem.extend(bytes(it[1]))
                elif k == "bytes":
                    if bss:
                        raise LinkError("data in bss")
                    mem.extend(bytes.fromhex(it[1]))
                elif k == "int":
                    if collect is not None:
                        collect.append(it[2])
                    self.fixups.append((len(mem), it[1], it[2]))
                    mem.extend(bytes(it[1]))
                else:
                    raise LinkError("unexpected item %r in data section" % k)

        def align(a):
            while len(mem) % a:
                mem.append(0)

        def prio(s):
            # .init_array.NNNNN / .fini_array.NNNNN: priority NNNNN (lower
            # first); unnumbered sections and .ctors last.
            name = s.get("name", "")
            tail = name.rsplit(".", 1)[-1]
            return int(tail) if tail.isdigit() else 65536

        self.data_start = len(mem)
        for kind in ("data", "init", "fini", "bss"):
            if kind == "bss":
                align(4)
                self.bss_start = len(mem)
            secs = [s for o in self.objects for s in o["sections"].values() if s["kind"] == kind]
            if kind in ("init", "fini"):
                secs.sort(key=prio)         # stable: object order within a priority
            for s in secs:
                align(max(s["align"], 1))
                if kind == "init":
                    place(s["items"], collect=self.init_entries)
                elif kind == "fini":
                    place(s["items"], collect=self.fini_entries)
                else:
                    place(s["items"], bss=(kind == "bss"))
        # COMMON symbols (largest size wins), unless defined elsewhere.
        commons = {}
        for o in self.objects:
            for name, (size, al) in o["commons"].items():
                if name in self.gdefs:
                    continue
                cs, ca = commons.get(name, (0, 1))
                commons[name] = (max(cs, size), max(ca, al))
        for name in sorted(commons):
            size, al = commons[name]
            align(al)
            self.syms[name] = ("data", len(mem))
            mem.extend(bytes(size))
        align(4)
        # Parallel task table: per task {fn, arg, state, reserved}.
        self.task_table = len(mem)
        mem.extend(bytes(16 * self.ntasks))
        self.bss_end = len(mem)
        heap_start = len(mem)
        heap_end = heap_start + self.heap
        self.task_stack = (self.task_stack + 3) & ~3
        self.task_stack_tops = [heap_end + self.task_stack * (i + 1) for i in range(self.ntasks)]
        stack_base = heap_end + self.task_stack * self.ntasks
        stack_top = (stack_base + self.stack + 3) & ~3
        self.global_bytes = stack_top
        self.mem = mem
        self.syms["__lms_tasks"] = ("data", self.task_table)
        for name, val in (("__heap_start", heap_start), ("__heap_end", heap_end),
                          ("__stack_limit", stack_base), ("__stack_top", stack_top),
                          ("__lms_ntasks", self.ntasks), ("__lms_task_stack", self.task_stack),
                          ("__data_start", self.data_start), ("__bss_start", self.bss_start),
                          ("__bss_end", self.bss_end), ("__end", self.bss_end),
                          ("__global_bytes", stack_top), ("__lms_slot", self.slot)):
            self.syms[name] = ("abs", val)

    # -- startup code -------------------------------------------------------
    def startup(self):
        a = Assembler("<startup>")
        R = lambda r: {"k": "lv", "e": e_const(isa.REGS[r])}

        def ins(op, ops):
            a.sec["items"].append(["ins", op, expand_params(op, ops, 0), 0])

        a.line("__lms_start:")
        a.line("SUB32 -1, 2147483647, $kmin")   # 0x80000000
        a.line("MOVE32_32 -128, $k80")
        a.line("MOVE32_32 -32768, $k8000")
        # Initialised data, one aligned word at a time.
        words = {}
        for off in range(self.data_start, self.bss_start, 4):
            v = struct.unpack_from("<I", self.mem + bytes(4), off)[0]
            if v:
                words[off] = e_const(v)
        for off, size, expr in self.fixups:
            if off >= self.bss_start:
                continue
            if size == 4 and off % 4 == 0:
                words[off] = expr
                continue
            # Sub word / unaligned / 64 bit fixups: must be resolvable now.
            val = self.eval_now(expr)
            raw = (val & ((1 << (8 * size)) - 1)).to_bytes(size, "little")
            self.mem[off:off + size] = raw
            for w in range(off & ~3, off + size, 4):
                v = struct.unpack_from("<I", self.mem + bytes(4), w)[0]
                if w in words and words[w]["s"]:
                    raise LinkError("overlapping relocations at %d" % w)
                words[w] = e_const(v)
        for off in sorted(words):
            e = words[off]
            if not e["s"] and e["c"] == 0:
                continue
            ins("MOVE32_32", [{"k": "c", "e": e}, {"k": "gv", "e": e_const(off)}])
        a.line("MOVE32_32 __stack_top, $sp")
        for e in self.init_entries:
            self.emit_call(a, e)
        a.line("MOVE32_32 0, $r0")
        a.line("MOVE32_32 0, $r1")
        a.line("call %s" % self.entry)
        # The exit status travels in callee saved $r16 (exit() sets it too)
        # through the destructors to OBJECT_END.
        a.line("MOVE32_32 $r0, $r16")
        a.line("__lms_exit:")
        for e in reversed(self.fini_entries):     # .fini_array runs backwards
            self.emit_call(a, e)
        # Stop the other VM threads ($tid = object id - 1 of this thread).
        for k in range(2, 2 + self.ntasks):
            a.line("JR_EQ32 $tid, %d, .Lskip%d" % (k - 1, k))
            a.line("OBJECT_STOP %d" % k)
            a.line(".Lskip%d:" % k)
        if self.ntasks:
            a.line("JR_EQ32 $tid, 0, .Lskip1")
            a.line("OBJECT_STOP 1")
            a.line(".Lskip1:")
        a.line("MOVE32_32 $r16, $r0")
        a.line("JR __lms_end")
        return a.sec["items"]

    def emit_call(self, a, expr):
        ret = a.newlabel()
        items = a.sec["items"]
        items.append(["ins", "MOVE32_32", expand_params(
            "MOVE32_32", [{"k": "c", "e": {"c": 0, "s": {ret: 1}}},
                          {"k": "lv", "e": e_const(isa.REGS["lr"])}], 0), 0])
        items.append(["ins", "JR", expand_params("JR", [{"k": "c", "e": expr}], 0), 0])
        items.append(["label", ret])

    def eval_now(self, e):
        v = e["c"]
        for s, k in e["s"].items():
            if s not in self.syms or self.syms[s][0] == "code":
                raise LinkError("relocation against %s cannot be resolved in "
                                "a sub-word field" % s)
            v += k * self.syms[s][1]
        return v

    # -- code layout and relaxation ----------------------------------------
    def collect_code(self):
        code = self.startup()
        for o in self.objects:
            for name, s in o["sections"].items():
                if s["kind"] == "code":
                    code.extend(s["items"])
        code.append(["label", "__lms_end"])
        code.append(["ins", "OBJECT_END", [], 0])
        self.object_labels = ["__lms_start"]
        for i in range(self.ntasks):
            # One VMTHREAD object per task slot: own locals (registers) and
            # stack; the code it calls is shared with object 1.
            a = Assembler("<task%d>" % i)
            a.gensym = 100000 * (i + 1)     # labels distinct from the startup's
            ent = self.task_table + 16 * i
            a.line("__lms_task_%d:" % i)
            a.line("SUB32 -1, 2147483647, $kmin")
            a.line("MOVE32_32 -128, $k80")
            a.line("MOVE32_32 -32768, $k8000")
            a.line("MOVE32_32 %d, $tid" % (i + 1))
            a.line("MOVE32_32 %d, $sp" % self.task_stack_tops[i])
            a.line("MOVE32_32 @%d, $r1" % ent)
            a.line("MOVE32_32 @%d, $r0" % (ent + 4))
            a.line("callr $r1")
            a.line("MOVE32_32 0, @%d" % (ent + 8))
            a.line("OBJECT_END")
            code.extend(a.sec["items"])
            self.object_labels.append("__lms_task_%d" % i)
        self.code = code
        for it in code:
            if it[0] == "label":
                if it[1] in self.syms:
                    raise LinkError("symbol %s defined twice" % it[1])
                self.syms[it[1]] = ("code", 0)
        # equates
        self.equs = {}
        for o in self.objects:
            self.equs.update(o["equs"])

    def value(self, name):
        if name in self.syms:
            return self.syms[name][1]
        if name in self.equs:
            return self.evaluate(self.equs[name])
        raise LinkError("undefined symbol %s" % name)

    def evaluate(self, e):
        return e["c"] + sum(k * self.value(s) for s, k in e["s"].items())

    def check_undefined(self):
        missing = {}
        weak_all = set()
        for o in self.objects:
            weak_all |= set(o["weak"])
        for o in self.objects:
            for s in referenced_symbols(o):
                if s not in self.syms and s not in self.equs:
                    if s in weak_all:
                        self.syms[s] = ("abs", 0)
                    else:
                        missing.setdefault(s, o["file"])
        if self.entry not in self.syms:
            missing.setdefault(self.entry, "<entry>")
        if missing:
            raise LinkError("undefined references:\n" + "\n".join(
                "  %s (first referenced in %s)" % (s, f) for s, f in sorted(missing.items())))

    def operand_info(self, op, ins_end):
        """-> (kind, value, glob, handle) for an operand at current layout."""
        k = op["k"]
        if k in ("lv", "gv"):
            return ("var", self.evaluate(op["e"]), k == "gv", bool(op.get("h")))
        if k == "s":
            return ("str", op["v"], False, False)
        v = self.evaluate(op["e"])
        if op.get("branch"):
            v = v - ins_end
        kind, v = canon_const(op["t"], v)
        if kind == "lv":
            return ("var", v, False, False)
        return ("const", v, False, False)

    def needed(self, info):
        kind, v, glob, h = info
        if kind == "var":
            return var_size(v, h)
        if kind == "str":
            return len(v) + 2
        return const_size(v)

    @property
    def base(self):
        return 16 + 12 * (1 + self.ntasks)

    def relax(self):
        code = self.code
        base = self.base
        # mark branch operands
        for it in code:
            if it[0] == "ins" and it[1] in isa.BRANCH_OPS and it[2]:
                last = it[2][-1]
                if last["k"] == "c" and last["e"]["s"]:
                    last["branch"] = True
        widths = []
        for it in code:
            widths.append([1] * len(it[2]) if it[0] == "ins" else None)
        for _ in range(100):
            # assign addresses
            addr = base
            ends = []
            for it, w in zip(code, widths):
                if it[0] == "label":
                    self.syms[it[1]] = ("code", addr)
                    ends.append(addr)
                else:
                    addr += 1 + sum(w)
                    ends.append(addr)
            changed = False
            for it, w, end in zip(code, widths, ends):
                if it[0] != "ins":
                    continue
                for i, op in enumerate(it[2]):
                    n = self.needed(self.operand_info(op, end))
                    if n > w[i]:
                        w[i] = n
                        changed = True
            if not changed:
                self.widths = widths
                self.code_end = addr
                return
        raise LinkError("relaxation did not converge")

    def encode(self):
        out = bytearray()
        base = self.base
        addr = base
        listing = []
        for it, w in zip(self.code, self.widths):
            if it[0] == "label":
                listing.append((addr, None, it[1]))
                continue
            opname, ops = it[1], it[2]
            end = addr + 1 + sum(w)
            b = bytearray([isa.OPCODES[opname][0]])
            for op, width in zip(ops, w):
                kind, v, glob, h = self.operand_info(op, end)
                if kind == "var":
                    t = op.get("t")
                    al = 2 if (h or t == "16") else 4 if t in ("32", "F") else 1
                    if v % al:
                        raise LinkError("misaligned %s variable %d for %s (line %s)"
                                        % ("global" if glob else "local", v, opname, it[3]))
                    if v < 0:
                        raise LinkError("negative variable offset for %s" % opname)
                    if h and width == 1:
                        width = 2
                    b += enc_var(v, glob, h, width)
                elif kind == "str":
                    b += bytes([0x84]) + v.encode("latin-1") + b"\0"
                else:
                    t = op.get("t")
                    if t in isa.RANGES:
                        lo, hi = isa.RANGES[t]
                        if not lo <= v <= hi:
                            raise LinkError("constant %d out of range for %s (line %s)"
                                            % (v, opname, it[3]))
                    b += enc_const(v, width)
            assert len(b) == 1 + sum(w), (opname, len(b), w)
            listing.append((addr, opname, bytes(b)))
            out += b
            addr = end
        return bytes(out), listing

    # -- driver -------------------------------------------------------------
    def link(self):
        self.drop_duplicate_groups()
        if self.gc:
            self.gc_sections()
        self.qualify()
        if self.tasks is None:
            # Task slots only when the program uses tasks (<ev3/task.h>).
            used = any("__lms_tasks" in referenced_symbols(o) for o in self.objects)
            self.ntasks = isa.DEFAULT_TASKS if used else 0
        else:
            self.ntasks = self.tasks
        if not 0 <= self.ntasks <= isa.MAX_TASKS:
            raise LinkError("--tasks must be between 0 and %d" % isa.MAX_TASKS)
        self.layout_data()
        self.collect_code()
        self.check_undefined()
        self.relax()
        code, self.listing = self.encode()
        objs = 1 + self.ntasks
        header = b"LEGO" + struct.pack("<IHHI", self.base + len(code),
                                       isa.BYTECODE_VERSION, objs, self.global_bytes)
        objhdrs = b"".join(struct.pack("<IHHI", self.syms[l][1], 0, 0, isa.LOCAL_BYTES)
                           for l in self.object_labels)
        return header + objhdrs + code

    def debug_info(self, image_name):
        """Symbols, function ranges and the line table for debuggers."""
        sizes, types = {}, {}
        for o in self.objects:
            sizes.update(o.get("sizes", {}))
            types.update(o.get("types", {}))

        def pretty(name):
            if name.startswith("#"):
                parts = name.split("#")
                return parts[-1]
            return name

        symbols = {}
        for name, (kind, val) in self.syms.items():
            p = pretty(name)
            if ".L" in p[:3] or p.startswith(".L") or "dup#" in name:
                continue
            ent = {"kind": kind, "addr": val}
            if name in sizes:
                ent["size"] = sizes[name]
            if name in types:
                ent["type"] = types[name]
            key = p if p not in symbols else "%s@%d" % (p, val)
            symbols[key] = ent
        funcs = sorted((v["addr"], k) for k, v in symbols.items()
                       if v["kind"] == "code" and (v.get("type") == "function"
                                                   or k in ("__lms_start", "__lms_exit", "__lms_end")))
        functions = []
        for i, (addr, name) in enumerate(funcs):
            end = funcs[i + 1][0] if i + 1 < len(funcs) else self.code_end
            functions.append([addr, end, name])
        lines = []
        addr = self.base
        for it, w in zip(self.code, self.widths):
            if it[0] != "ins":
                continue
            loc = it[4] if len(it) > 4 else None
            if loc and (not lines or lines[-1][1:3] != loc[:2]):
                lines.append([addr, loc[0], loc[1], loc[2] if len(loc) > 2 else 1])
            addr += 1 + sum(w)
        return {
            "format": "lmsdbg-1",
            "image": image_name,
            "global_bytes": self.global_bytes,
            "local_bytes": isa.LOCAL_BYTES,
            "slot": self.slot,
            "regs": isa.REGS,
            "code_end": self.code_end,
            "tasks": self.ntasks,
            "objects": [self.syms[l][1] for l in self.object_labels],
            "symbols": symbols,
            "functions": functions,
            "lines": lines,
        }

    def mapfile(self):
        lines = ["global bytes: %d  local bytes: %d" % (self.global_bytes, isa.LOCAL_BYTES)]
        for name, (kind, val) in sorted(self.syms.items(), key=lambda x: (x[1][0], x[1][1])):
            if name.startswith("#") and ".L" in name:
                continue
            lines.append("%-5s %8d  0x%06x  %s" % (kind, val, val, name))
        return "\n".join(lines) + "\n"


def parse_size(s):
    s = s.strip().lower()
    mul = 1
    if s.endswith("k"):
        mul, s = 1024, s[:-1]
    elif s.endswith("m"):
        mul, s = 1024 * 1024, s[:-1]
    return int(s, 0) * mul


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    out = "a.out"
    libdirs = []
    inputs = []          # ("obj", path) | ("lib", name) | ("ar", path)
    opts = {}
    mapfile = None
    opts_debug = None
    undefined = []
    i = 0
    takes_arg = {"-m", "-T", "-z", "-e", "--entry", "-Map", "-plugin", "-plugin-opt",
                 "--sysroot", "-soname", "-rpath", "--hash-style", "-dynamic-linker"}
    while i < len(argv):
        a = argv[i]
        nxt = argv[i + 1] if i + 1 < len(argv) else None
        if a == "-o":
            out = nxt
            i += 2
            continue
        if a.startswith("-L"):
            if a == "-L":
                libdirs.append(nxt)
                i += 2
                continue
            libdirs.append(a[2:])
        elif a.startswith("-l"):
            inputs.append(("lib", a[2:]))
        elif a.startswith("--stack="):
            opts["stack"] = parse_size(a.split("=", 1)[1])
        elif a.startswith("--heap="):
            opts["heap"] = parse_size(a.split("=", 1)[1])
        elif a == "--gc-sections":
            opts["gc"] = True
        elif a == "--no-gc-sections":
            opts["gc"] = False
        elif a.startswith("--tasks="):
            opts["tasks"] = int(a.split("=", 1)[1])
        elif a.startswith("--task-stack="):
            opts["task_stack"] = parse_size(a.split("=", 1)[1])
        elif a.startswith("--slot="):
            opts["slot"] = int(a.split("=", 1)[1])
        elif a == "--debug-info":
            opts_debug = True
        elif a.startswith("--debug-info="):
            opts_debug = a.split("=", 1)[1]
        elif a == "-u":
            undefined.append(nxt)
            i += 2
            continue
        elif a.startswith("-u") and len(a) > 2:
            undefined.append(a[2:])
        elif a.startswith("--entry="):
            opts["entry"] = a.split("=", 1)[1]
        elif a in ("-e", "--entry"):
            opts["entry"] = nxt
            i += 2
            continue
        elif a.startswith("-Map="):
            mapfile = a.split("=", 1)[1]
        elif a == "-Map":
            mapfile = nxt
            i += 2
            continue
        elif a in ("--version", "-v"):
            print("lms-ld (LMSVM-GCC) 0.1")
            if len(argv) == 1:
                return 0
        elif a in takes_arg:
            i += 2
            continue
        elif a.startswith("-"):
            pass
        else:
            inputs.append(("file", a))
        i += 1

    linker = Linker(undefined=undefined, **opts)
    archives = []
    try:
        for kind, v in inputs:
            if kind == "lib":
                for d in libdirs:
                    p = os.path.join(d, "lib%s.a" % v)
                    if os.path.exists(p):
                        archives.append((p, read_archive(p)))
                        break
                else:
                    raise LinkError("cannot find -l%s" % v)
            else:
                data = open(v, "rb").read()
                if data.startswith(b"!<arch>\n"):
                    archives.append((v, read_archive(v)))
                else:
                    linker.add_object(load_object_bytes(v, data))
        linker.resolve_archives(archives)
        image = linker.link()
        from . import vm
        err = vm.validate(image)
        if err:
            raise LinkError("generated image fails firmware validation: %s" % err)
    except (LinkError, AsmError) as e:
        sys.stderr.write("lms-ld: error: %s\n" % e)
        return 1
    with open(out, "wb") as f:
        f.write(image)
    if mapfile:
        with open(mapfile, "w") as f:
            f.write(linker.mapfile())
    if opts_debug:
        path = opts_debug if isinstance(opts_debug, str) else out + ".dbg"
        with open(path, "w") as f:
            json.dump(linker.debug_info(os.path.basename(out)), f, indent=0)
    return 0


if __name__ == "__main__":
    sys.exit(main())
