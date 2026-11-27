"""LMS2012 (EV3 VM) instruction set description and ABI constants.

The opcode table (opcodes.json) lists, for every opcode and sub command, the
parameter types the firmware validator expects:

    "8", "16", "32", "F"  numeric parameter of that width
    "S"                   string parameter (DATA8 array)
    "V"                   untyped parameter
    "NO"                  number of following parameters (opCALL)
    "LAB"                 label number (opLABEL)
    "SUBP:n"              sub command; the CMD value selects an entry in
                          sub command table n which supplies the remaining
                          parameters
    "VALUES:t"            the previous parameter is a constant count of
                          parameters of type t that follow
"""

import json
import os

_here = os.path.dirname(os.path.abspath(__file__))

with open(os.path.join(_here, "opcodes.json")) as _f:
    _table = json.load(_f)

#: name -> (opcode byte, [param types])
OPCODES = {name: (v[0], v[1]) for name, v in _table["opcodes"].items()}
#: opcode byte -> name
OPNAMES = {v[0]: name for name, v in OPCODES.items()}
#: table number -> {subname: (value, [param types])}
SUBCODES = {}
#: table number -> {value: subname}
SUBNAMES = {}
for key, v in _table["subcodes"].items():
    t, name = key.split(":", 1)
    SUBCODES.setdefault(int(t), {})[name] = (v[0], v[1])
    SUBNAMES.setdefault(int(t), {})[v[0]] = name

# Validator constant ranges (firmware: DATA8_MIN .. DATA32_MAX).
RANGES = {
    "8": (-127, 127),
    "16": (-32767, 32767),
    "32": (-2147483647, 2147483647),
}

# Parameter encoding bits.
PRIMPAR_LONG = 0x80
PRIMPAR_VARIABLE = 0x40
PRIMPAR_GLOBAL = 0x20
PRIMPAR_HANDLE = 0x10
PRIMPAR_ADDR = 0x08
PRIMPAR_LABEL = 0x20
PRIMPAR_STRING = 0x04
PRIMPAR_1 = 1
PRIMPAR_2 = 2
PRIMPAR_4 = 3

# ---------------------------------------------------------------------------
# Register file: every "register" of the C machine model is a 4 byte slot in
# the locals of the VMTHREAD object.  Short (1 byte) parameter encoding covers
# local offsets 0..31, so the most frequently used slots live there.
# This table MUST stay in sync with gcc/config/lms/lms.h.
# ---------------------------------------------------------------------------
REGS = {}
for _i in range(6):
    REGS["r%d" % _i] = 4 * _i          # r0..r5   -> 0..20
REGS["t0"] = 24                         # assembler / compiler temporary
REGS["sp"] = 28                         # stack pointer
for _i in range(6, 32):
    REGS["r%d" % _i] = 32 + 4 * (_i - 6)  # r6..r31 -> 32..132
REGS["fp"] = 136                        # frame pointer (callee saved)
REGS["lr"] = 140                        # return address (link register)
REGS["t1"] = 144
REGS["t2"] = 148
REGS["t3"] = 152
REGS["kmin"] = 156                      # constant 0x80000000
REGS["k80"] = 160                       # constant 0xFFFFFF80 (DATA8 -128)
REGS["k8000"] = 164                     # constant 0xFFFF8000 (DATA16 -32768)
REGS["tid"] = 168                       # thread id (reserved)
REGS["scr"] = 176                       # scratch buffer (firmware strings, block moves)
SCRATCH_SIZE = 256
LOCAL_BYTES = REGS["scr"] + SCRATCH_SIZE

# Global memory layout.
NULL_GUARD = 4                          # address 0..3 never holds an object
DEFAULT_STACK = 16 * 1024
DEFAULT_HEAP = 32 * 1024
DEFAULT_SLOT = 1                        # USER_SLOT
DEFAULT_TASKS = 4                       # task slots when <ev3/task.h> is used
MAX_TASKS = 7                           # + main thread = 8 (bakery mutex size)
DEFAULT_TASK_STACK = 4 * 1024
BYTECODE_VERSION = 104

# Opcodes whose last parameter is a relative branch offset.
BRANCH_OPS = {n for n in OPCODES if n.startswith("JR")}


def op_params(name):
    """Fixed parameter list of an opcode (before sub command expansion)."""
    return OPCODES[name][1]
