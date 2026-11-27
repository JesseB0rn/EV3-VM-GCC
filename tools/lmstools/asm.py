"""Assembler for LMS2012 byte code: text assembly -> relocatable object.

Assembly syntax
---------------

    label:                      define a label (code or data address)
    OPNAME op, op, ...          an LMS instruction (opcode name without "op")
    UI_DRAW TEXT, op, ...       sub command given by name (or number)

Operands:

    $r0 .. $r31, $sp, $fp, $lr  machine registers (locals of the VM thread)
    $t0..$t3 $kmin $k80 $k8000  reserved locals, $scr[+n] scratch buffer
    @expr                       global variable at byte address expr
    LV(n) / GV(n)               raw local / global variable at offset n
    *$r3, *@expr, *LV(n)        variable holding a handle (PRIMPAR_HANDLE)
    expr                        constant (number, symbol, sym+const, ...)
    F(1.5)                      floating point constant
    "text"                      zero terminated string constant

For JR* instructions a symbolic last operand is converted to a PC relative
offset.  Pseudo instructions:

    call  target                MOVE32_32 retaddr,$lr ; JR target
    callr $reg                  indirect call through code address in $reg
    ret                         return through $lr
    jmpr  $reg                  jump to code address in $reg
    ldN   dst, base[, off]      dst <- N bytes of memory at base+off
    stN   src, base[, off]      N bytes of memory at base+off <- src

Comments start with ';'.
"""

import json
import os
import re
import struct
import sys

from . import isa


class AsmError(Exception):
    pass


# ---------------------------------------------------------------------------
# Expressions:  {"c": const, "s": {symbol: coefficient}}
# ---------------------------------------------------------------------------

def e_const(v):
    return {"c": int(v), "s": {}}


def e_add(a, b, sign=1):
    s = dict(a["s"])
    for k, v in b["s"].items():
        s[k] = s.get(k, 0) + sign * v
        if s[k] == 0:
            del s[k]
    return {"c": a["c"] + sign * b["c"], "s": s}


def e_mul(a, b):
    if a["s"] and b["s"]:
        raise AsmError("cannot multiply two symbolic expressions")
    if b["s"]:
        a, b = b, a
    k = b["c"]
    return {"c": a["c"] * k, "s": {n: v * k for n, v in a["s"].items() if v * k}}


_tok_re = re.compile(r"\s*(0[xX][0-9a-fA-F]+|0[bB][01]+|\d+|'(?:\\.|[^'])'|"
                     r"[A-Za-z_.$][A-Za-z0-9_.$]*|<<|>>|[-+*/()~&|^])")


def parse_expr(text):
    toks = []
    pos = 0
    text = text.strip()
    while pos < len(text):
        m = _tok_re.match(text, pos)
        if not m:
            raise AsmError("bad expression: %r" % text)
        toks.append(m.group(1))
        pos = m.end()
        while pos < len(text) and text[pos].isspace():
            pos += 1
    p = [0]

    def peek():
        return toks[p[0]] if p[0] < len(toks) else None

    def take():
        t = toks[p[0]]
        p[0] += 1
        return t

    def primary():
        t = peek()
        if t is None:
            raise AsmError("unexpected end of expression: %r" % text)
        take()
        if t == "(":
            v = expr_or()
            if peek() != ")":
                raise AsmError("missing ')' in %r" % text)
            take()
            return v
        if t == "-":
            return e_mul(primary(), e_const(-1))
        if t == "+":
            return primary()
        if t == "~":
            v = primary()
            if v["s"]:
                raise AsmError("~ on symbol")
            return e_const(~v["c"])
        if t[0].isdigit():
            return e_const(int(t, 0))
        if t[0] == "'":
            return e_const(ord(_unescape(t[1:-1])[0]))
        return {"c": 0, "s": {t: 1}}

    def term():
        v = primary()
        while peek() in ("*", "/"):
            op = take()
            r = primary()
            if op == "*":
                v = e_mul(v, r)
            else:
                if v["s"] or r["s"]:
                    raise AsmError("division of symbols")
                v = e_const(int(v["c"] / r["c"]))
        return v

    def expr_add():
        v = term()
        while peek() in ("+", "-"):
            op = take()
            r = term()
            v = e_add(v, r, 1 if op == "+" else -1)
        return v

    def expr_shift():
        v = expr_add()
        while peek() in ("<<", ">>"):
            op = take()
            r = expr_add()
            if v["s"] or r["s"]:
                raise AsmError("shift of symbols")
            v = e_const(v["c"] << r["c"] if op == "<<" else v["c"] >> r["c"])
        return v

    def expr_or():
        v = expr_shift()
        while peek() in ("&", "|", "^"):
            op = take()
            r = expr_shift()
            if v["s"] or r["s"]:
                raise AsmError("bit operation on symbols")
            a, b = v["c"], r["c"]
            v = e_const(a & b if op == "&" else a | b if op == "|" else a ^ b)
        return v

    v = expr_or()
    if p[0] != len(toks):
        raise AsmError("junk in expression: %r" % text)
    return v


def _unescape(s):
    out = []
    i = 0
    while i < len(s):
        c = s[i]
        if c != "\\":
            out.append(c)
            i += 1
            continue
        i += 1
        c = s[i]
        if c in "01234567":
            j = i
            while j < len(s) and j < i + 3 and s[j] in "01234567":
                j += 1
            out.append(chr(int(s[i:j], 8) & 0xFF))
            i = j
            continue
        if c == "x":
            j = i + 1
            while j < len(s) and s[j] in "0123456789abcdefABCDEF":
                j += 1
            out.append(chr(int(s[i + 1:j], 16) & 0xFF))
            i = j
            continue
        out.append({"n": "\n", "t": "\t", "r": "\r", "a": "\a", "b": "\b",
                    "f": "\f", "v": "\v", "e": "\x1b", "0": "\0"}.get(c, c))
        i += 1
    return "".join(out)


def parse_string(tok):
    tok = tok.strip()
    if len(tok) < 2 or tok[0] != '"' or tok[-1] != '"':
        raise AsmError("expected string, got %r" % tok)
    return _unescape(tok[1:-1]).encode("latin-1")


def split_operands(text):
    """Split on commas outside of quotes and parentheses."""
    out, cur, depth, q = [], [], 0, False
    i = 0
    while i < len(text):
        c = text[i]
        if q:
            cur.append(c)
            if c == "\\" and i + 1 < len(text):
                cur.append(text[i + 1])
                i += 1
            elif c == '"':
                q = False
        elif c == '"':
            q = True
            cur.append(c)
        elif c == "(":
            depth += 1
            cur.append(c)
        elif c == ")":
            depth -= 1
            cur.append(c)
        elif c == "," and depth == 0:
            out.append("".join(cur).strip())
            cur = []
        else:
            cur.append(c)
        i += 1
    last = "".join(cur).strip()
    if last or out:
        out.append(last)
    return out


def strip_comment(line):
    q = False
    i = 0
    while i < len(line):
        c = line[i]
        if q:
            if c == "\\":
                i += 1
            elif c == '"':
                q = False
        elif c == '"':
            q = True
        elif c == ";" or (c == "/" and line[i:i + 2] == "//"):
            return line[:i]
        i += 1
    return line


# ---------------------------------------------------------------------------
# Operands
# ---------------------------------------------------------------------------

def parse_operand(text):
    t = text.strip()
    if not t:
        raise AsmError("empty operand")
    if t[0] == "*":
        inner = parse_operand(t[1:])
        if inner["k"] not in ("lv", "gv"):
            raise AsmError("handle operand must be a variable: %r" % text)
        inner = dict(inner)
        inner["h"] = 1
        return inner
    if t[0] == "$":
        m = re.match(r"\$([A-Za-z][A-Za-z0-9]*)\s*(.*)$", t)
        if not m or m.group(1) not in isa.REGS:
            raise AsmError("unknown register %r" % t)
        off = isa.REGS[m.group(1)]
        rest = m.group(2).strip()
        if rest:
            e = parse_expr("0" + rest)
            if e["s"]:
                raise AsmError("register offset must be constant: %r" % t)
            off += e["c"]
        return {"k": "lv", "e": e_const(off)}
    if t[0] == "@":
        return {"k": "gv", "e": parse_expr(t[1:])}
    m = re.match(r"(LV|GV)\s*\((.*)\)$", t)
    if m:
        return {"k": m.group(1).lower(), "e": parse_expr(m.group(2))}
    m = re.match(r"F\s*\((.*)\)$", t)
    if m:
        bits = struct.unpack("<i", struct.pack("<f", float(m.group(1))))[0]
        return {"k": "c", "e": e_const(bits)}
    if t[0] == '"':
        return {"k": "s", "v": parse_string(t).decode("latin-1")}
    return {"k": "c", "e": parse_expr(t)}


def expand_params(opname, operands, lineno):
    """Assign a parameter type to every operand of an instruction."""
    types = list(isa.op_params(opname))
    out = []
    i = 0
    queue = types
    while queue:
        t = queue.pop(0)
        if t.startswith("SUBP:"):
            table = int(t[5:])
            cmd = out[-1]
            subs = isa.SUBCODES[table]
            if cmd["k"] == "c" and not cmd["e"]["c"] and len(cmd["e"]["s"]) == 1:
                name = next(iter(cmd["e"]["s"]))
                if name in subs:
                    cmd["e"] = e_const(subs[name][0])
            if cmd["k"] != "c" or cmd["e"]["s"]:
                raise AsmError("line %d: %s needs a constant sub command" % (lineno, opname))
            val = cmd["e"]["c"]
            sub = [s for s in subs.values() if s[0] == val]
            if not sub:
                raise AsmError("line %d: unknown sub command %d for %s" % (lineno, val, opname))
            queue = list(sub[0][1]) + queue
            continue
        if t.startswith("VALUES:"):
            cnt = out[-1]
            if cnt["k"] != "c" or cnt["e"]["s"]:
                raise AsmError("line %d: value count must be constant" % lineno)
            queue = [t[7:]] * cnt["e"]["c"] + queue
            continue
        if t == "NO":
            if i >= len(operands):
                raise AsmError("line %d: missing parameter count" % lineno)
            op = dict(operands[i])
            i += 1
            op["t"] = "NO"
            out.append(op)
            if op["k"] != "c" or op["e"]["s"]:
                raise AsmError("line %d: parameter count must be constant" % lineno)
            queue = ["32"] * op["e"]["c"] + queue
            continue
        if i >= len(operands):
            raise AsmError("line %d: %s expects more operands" % (lineno, opname))
        op = dict(operands[i])
        i += 1
        op["t"] = t
        out.append(op)
    if i != len(operands):
        raise AsmError("line %d: %s: too many operands (%d, expected %d)"
                       % (lineno, opname, len(operands), i))
    return out


# ---------------------------------------------------------------------------
# Assembler proper
# ---------------------------------------------------------------------------

LINKONCE_KINDS = {"t": ".text", "r": ".rodata", "d": ".data", "b": ".bss",
                  "s": ".sdata", "sb": ".sbss", "td": ".tdata", "tb": ".tbss",
                  "d.rel.ro": ".data", "d.rel.ro.local": ".data"}


def linkonce_base(name):
    """.gnu.linkonce.t.foo -> .text (C++ vague linkage, legacy form)."""
    if not name.startswith(".gnu.linkonce."):
        return None
    rest = name[len(".gnu.linkonce."):]
    for k in sorted(LINKONCE_KINDS, key=len, reverse=True):
        if rest.startswith(k + "."):
            return LINKONCE_KINDS[k]
    return ".data"


def section_kind(name):
    base = linkonce_base(name)
    if base:
        name = base
    if name.startswith(".text"):
        return "code"
    if name.startswith((".bss", ".sbss", ".tbss")):
        return "bss"
    if name.startswith((".init_array", ".ctors")):
        return "init"
    if name.startswith((".fini_array", ".dtors")):
        return "fini"
    if name.startswith((".data", ".rodata", ".sdata", ".srodata", ".tdata")):
        return "data"
    if name.startswith((".debug", ".comment", ".note", ".GCC", ".gnu", ".stab",
                        ".eh_frame", ".llvm")):
        return None
    return "data"


class Assembler:
    def __init__(self, filename="<input>"):
        self.filename = filename
        self.sections = {}          # name -> {"kind", "align", "items"}
        self.cur = None
        self.prev = None
        self.globals = set()
        self.weak = set()
        self.locals_ = set()
        self.commons = {}           # name -> [size, align]
        self.equs = {}              # name -> expr
        self.labels = set()
        self.gensym = 0
        self.lineno = 0
        self.files = {}             # .file number -> name
        self.loc = None             # current source location [file, line]
        self.sizes = {}             # symbol -> size (from .size)
        self.types = {}             # symbol -> "function" / "object"
        self.switch(".text")

    # -- helpers -----------------------------------------------------------
    def err(self, msg):
        raise AsmError("%s:%d: %s" % (self.filename, self.lineno, msg))

    def switch(self, name, group=None):
        """Select section NAME; sections of a COMDAT GROUP are kept apart
        (key "name\x00group") so the linker can drop duplicate groups."""
        key = name + "\x00" + group if group else name
        self.prev = self.cur
        self.cur = key
        kind = section_kind(name)
        if key not in self.sections:
            self.sections[key] = {"kind": kind, "align": 1, "items": [], "name": name}
            if group:
                self.sections[key]["group"] = group

    @property
    def sec(self):
        return self.sections[self.cur]

    def emit(self, item):
        if self.sec["kind"] is None:
            return
        self.sec["items"].append(item)

    def label(self, name):
        if self.sec["kind"] is None:
            return
        if name in self.labels:
            self.err("label %s defined twice" % name)
        self.labels.add(name)
        self.emit(["label", name])

    def newlabel(self):
        self.gensym += 1
        return ".Lasm%d" % self.gensym

    def ins(self, opname, operands):
        if self.sec["kind"] != "code":
            self.err("instruction %s outside of a code section" % opname)
        try:
            ops = expand_params(opname, operands, self.lineno)
        except AsmError as e:
            self.err(str(e))
        for o in ops:
            if o["k"] == "s" and o["t"] not in ("S", "8", "V"):
                self.err("string constant for non string parameter of %s" % opname)
        self.emit(["ins", opname, ops, self.lineno, self.loc])

    # -- pseudo instructions ------------------------------------------------
    def pseudo(self, name, operands):
        R = lambda r: {"k": "lv", "e": e_const(isa.REGS[r])}
        C = lambda e: {"k": "c", "e": e}
        if name == "call":
            if len(operands) != 1 or operands[0]["k"] != "c":
                self.err("call needs a code address")
            ret = self.newlabel()
            self.ins("MOVE32_32", [C(parse_expr(ret)), R("lr")])
            self.ins("JR", [operands[0]])
            self.label(ret)
        elif name == "callr":
            if len(operands) != 1:
                self.err("callr needs one operand")
            ret = self.newlabel()
            self.ins("MOVE32_32", [C(parse_expr(ret)), R("lr")])
            self.ins("SUB32", [operands[0], C(parse_expr(ret)), R("t0")])
            self.ins("JR", [R("t0")])
            self.label(ret)
        elif name in ("ret", "jmpr"):
            src = R("lr") if name == "ret" else (operands[0] if operands else None)
            if src is None or (name == "ret" and operands):
                self.err("bad operands for %s" % name)
            after = self.newlabel()
            self.ins("SUB32", [src, C(parse_expr(after)), R("t0")])
            self.ins("JR", [R("t0")])
            self.label(after)
        else:
            m = re.match(r"(ld|st)(\d+)$", name)
            if not m:
                self.err("unknown instruction %s" % name)
            size = int(m.group(2))
            if len(operands) not in (2, 3):
                self.err("%s needs 2 or 3 operands" % name)
            val, base = operands[0], operands[1]
            off = operands[2] if len(operands) == 3 else C(e_const(0))
            if off["k"] != "c":
                self.err("%s offset must be a constant" % name)
            if val["k"] not in ("lv", "gv"):
                self.err("%s value operand must be a variable" % name)
            if off["e"]["c"] == 0 and not off["e"]["s"]:
                addr = base
            elif base["k"] == "c":
                addr = C(e_add(base["e"], off["e"]))
            else:
                self.ins("ADD32", [base, off, R("t0")])
                addr = R("t0")
            op = "MEMORY_READ" if m.group(1) == "ld" else "MEMORY_WRITE"
            self.ins(op, [C(parse_expr("__lms_slot")), C(e_const(0)), addr,
                          C(e_const(size)), val])

    # -- data ---------------------------------------------------------------
    def data_int(self, size, args):
        for a in split_operands(args):
            e = parse_expr(a)
            if self.sec["kind"] == "bss":
                if e["s"] or e["c"]:
                    self.err("non zero data in bss section")
                self.emit(["zero", size])
            else:
                self.emit(["int", size, e])

    def data_bytes(self, b):
        if not b:
            return
        if self.sec["kind"] == "bss":
            if any(b):
                self.err("non zero data in bss section")
            self.emit(["zero", len(b)])
        else:
            self.emit(["bytes", b.hex()])

    def align(self, n):
        if n <= 1:
            return
        self.sec["align"] = max(self.sec["align"], n)
        if self.sec["kind"] != "code":
            self.emit(["align", n])

    # -- line processing -------------------------------------------------
    def directive(self, d, args):
        A = args.strip()
        if d in (".text", ".data", ".bss"):
            self.switch(d)
        elif d == ".section" or d == ".pushsection":
            parts = [p.strip() for p in split_operands(A)]
            name = parts[0].strip('"')
            group = None
            flags = parts[1].strip('"') if len(parts) > 1 else ""
            if "G" in flags:
                # .section name,"flagsG",@type[,entsize],group[,comdat]
                gi = 4 if "M" in flags else 3
                if len(parts) > gi:
                    group = parts[gi]
            if group is None and linkonce_base(name):
                # .gnu.linkonce sections: one copy per name survives
                group = name
            self.switch(name, group)
        elif d == ".previous" or d == ".popsection":
            if self.prev:
                self.switch(self.prev)
        elif d in (".globl", ".global"):
            for s in split_operands(A):
                self.globals.add(s)
        elif d == ".weak":
            for s in split_operands(A):
                self.weak.add(s)
                self.globals.add(s)
        elif d == ".local":
            for s in split_operands(A):
                self.locals_.add(s)
        elif d in (".comm", ".lcomm"):
            parts = split_operands(A)
            name = parts[0]
            size = parse_expr(parts[1])["c"]
            al = parse_expr(parts[2])["c"] if len(parts) > 2 else min(4, max(1, size))
            if d == ".lcomm" or name in self.locals_:
                old = self.cur
                self.switch(".bss")
                self.align(al)
                self.label(name)
                self.emit(["zero", size])
                self.switch(old)
            else:
                self.commons[name] = [size, al]
        elif d in (".byte",):
            self.data_int(1, A)
        elif d in (".short", ".2byte", ".hword", ".value", ".half"):
            self.data_int(2, A)
        elif d in (".long", ".4byte", ".int", ".word"):
            self.data_int(4, A)
        elif d in (".quad", ".8byte"):
            self.data_int(8, A)
        elif d == ".float":
            for a in split_operands(A):
                self.data_bytes(struct.pack("<f", float(a)))
        elif d in (".ascii", ".string", ".asciz"):
            for a in split_operands(A):
                b = parse_string(a)
                if d != ".ascii":
                    b += b"\0"
                self.data_bytes(b)
        elif d in (".zero", ".skip", ".space"):
            parts = split_operands(A)
            n = parse_expr(parts[0])["c"]
            fill = parse_expr(parts[1])["c"] if len(parts) > 1 else 0
            if self.sec["kind"] == "code":
                self.err("%s in code section" % d)
            if fill:
                self.data_bytes(bytes([fill & 0xFF]) * n)
            else:
                self.emit(["zero", n])
        elif d == ".p2align":
            self.align(1 << parse_expr(split_operands(A)[0])["c"])
        elif d in (".balign", ".align"):
            self.align(parse_expr(split_operands(A)[0])["c"])
        elif d in (".set", ".equ"):
            parts = split_operands(A)
            self.equs[parts[0]] = parse_expr(parts[1])
        elif d == ".file":
            parts = A.split(None, 1)
            if len(parts) == 2 and parts[0].isdigit():
                names = [parse_string(q).decode("latin-1")
                         for q in re.findall(r'"(?:\\.|[^"\\])*"', parts[1])]
                if len(names) >= 2:
                    if parts[0] == "0":
                        self.comp_dir = names[0]
                    names = [names[1] if names[1].startswith("/")
                             else names[0].rstrip("/") + "/" + names[1]]
                elif names and not names[0].startswith(("/", "<")):
                    base = getattr(self, "comp_dir", None) or os.getcwd()
                    names = [os.path.normpath(os.path.join(base, names[0]))]
                if names:
                    self.files[int(parts[0])] = names[0].encode("latin-1")
        elif d == ".loc":
            parts = A.split()
            if len(parts) >= 2 and parts[0].isdigit() and parts[1].isdigit():
                f = self.files.get(int(parts[0]))
                stmt = 0 if "is_stmt" in parts and parts[parts.index("is_stmt") + 1:][:1] == ["0"] else 1
                self.loc = [f.decode("latin-1") if f else "?", int(parts[1]), stmt]
        elif d == ".size":
            parts = split_operands(A)
            try:
                e = parse_expr(parts[1])
                if not e["s"]:
                    self.sizes[parts[0]] = e["c"]
            except (AsmError, IndexError):
                pass
        elif d == ".type":
            parts = split_operands(A)
            if len(parts) == 2:
                self.types[parts[0]] = parts[1].lstrip("@%")
        elif d in (".ident", ".hidden", ".protected",
                   ".internal", ".cfi_startproc", ".cfi_endproc",
                   ".cfi_sections", ".addrsig", ".addrsig_sym", ".uleb128",
                   ".sleb128", ".end", ".code", ".machine", ".arch"):
            pass
        elif d.startswith(".cfi_"):
            pass
        else:
            self.err("unknown directive %s" % d)

    def line(self, raw):
        text = strip_comment(raw).strip()
        while text:
            m = re.match(r'([A-Za-z_.$][A-Za-z0-9_.$]*|"[^"]+")\s*:(?!:)', text)
            if not m:
                break
            self.label(m.group(1).strip('"'))
            text = text[m.end():].strip()
        if not text:
            return
        m = re.match(r"(\S+)\s*(.*)$", text)
        word, rest = m.group(1), m.group(2)
        if word.startswith("."):
            self.directive(word, rest)
            return
        if self.sec["kind"] is None:
            return
        try:
            operands = [parse_operand(o) for o in split_operands(rest)] if rest else []
        except AsmError as e:
            self.err(str(e))
        up = word.upper()
        if up.startswith("OP") and up[2:] in isa.OPCODES:
            up = up[2:]
        if up in isa.OPCODES and word not in ("call", "ret"):
            self.ins(up, operands)
        else:
            self.pseudo(word, operands)

    def assemble(self, text):
        for n, raw in enumerate(text.splitlines(), 1):
            self.lineno = n
            self.line(raw)
        return self.object()

    def object(self):
        secs = {n: s for n, s in self.sections.items()
                if s["kind"] is not None and (s["items"] or n == ".text")}
        defined = set(self.labels) | set(self.equs)
        for g in self.globals:
            if g not in defined and g not in self.commons:
                pass  # reference to an external symbol: fine
        return {
            "format": "lmsobj-1",
            "file": self.filename,
            "sections": secs,
            "globals": sorted(self.globals & (defined | set(self.commons))),
            "weak": sorted(self.weak),
            "commons": self.commons,
            "equs": self.equs,
            "sizes": self.sizes,
            "types": self.types,
        }


def assemble_text(text, filename="<input>"):
    return Assembler(filename).assemble(text)


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    out = "a.out"
    inputs = []
    i = 0
    while i < len(argv):
        a = argv[i]
        if a == "-o":
            out = argv[i + 1]
            i += 2
            continue
        if a.startswith("-o") and len(a) > 2:
            out = a[2:]
        elif a in ("--version", "-v"):
            print("lms-as (LMSVM-GCC) 0.1")
            if len(argv) == 1:
                return 0
        elif a.startswith("-"):
            pass  # ignore options gcc may pass (e.g. --32, -I)
        else:
            inputs.append(a)
        i += 1
    if not inputs:
        inputs = ["-"]
    text = []
    for f in inputs:
        text.append(sys.stdin.read() if f == "-" else open(f).read())
    try:
        obj = assemble_text("\n".join(text), inputs[0] if len(inputs) == 1 else "<inputs>")
    except AsmError as e:
        sys.stderr.write("lms-as: error: %s\n" % e)
        return 1
    with open(out, "w") as f:
        json.dump(obj, f, separators=(",", ":"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
