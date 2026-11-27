/* Target definitions for the LMS2012 virtual machine (LEGO MINDSTORMS EV3).
   Copyright (C) 2026 Free Software Foundation, Inc.

   This file is part of GCC.

   GCC is free software; you can redistribute it and/or modify it
   under the terms of the GNU General Public License as published
   by the Free Software Foundation; either version 3, or (at your
   option) any later version.

   GCC is distributed in the hope that it will be useful, but WITHOUT
   ANY WARRANTY; without even the implied warranty of MERCHANTABILITY
   or FITNESS FOR A PARTICULAR PURPOSE.  See the GNU General Public
   License for more details.

   You should have received a copy of the GNU General Public License
   along with GCC; see the file COPYING3.  If not see
   <http://www.gnu.org/licenses/>.  */

/* Machine model
   -------------
   The LMS2012 VM is a memory-to-memory byte code machine.  Every
   instruction operand is a constant, a local variable of the running
   object or a global variable of the program.  We model it as follows:

   * "Hard registers" are 4 byte slots in the locals of the single
     VMTHREAD object that contains all code.  Their local offsets are
     fixed (see tools/lmstools/isa.py) and the assembler maps the names
     printed here ($r0, $sp, ...) to local variable references.
   * C memory (data, heap, stack) is the VM global area.  A pointer is a
     byte offset into the globals.  Memory with a link time constant,
     suitably aligned address is accessed directly as a global variable
     operand; everything else goes through opMEMORY_READ/WRITE (emitted by
     the ldN / stN assembler macros).
   * Calls store the return address (an image offset) in $lr and jump;
     returns are relative jumps through a computed offset.  */

#ifndef GCC_LMS_H
#define GCC_LMS_H

/* ------------------------------------------------------------------ */
/* Driver.                                                             */
/* ------------------------------------------------------------------ */

/* The linker synthesises the startup code, so there are no crt files.  */
#undef  STARTFILE_SPEC
#define STARTFILE_SPEC ""
#undef  ENDFILE_SPEC
#define ENDFILE_SPEC ""
#undef  LIB_SPEC
#define LIB_SPEC "-lc -lev3"
#undef  LIBGCC_SPEC
#define LIBGCC_SPEC "-lgcc"
#undef  LINK_SPEC
#define LINK_SPEC "%{mstack=*:--stack=%*} %{mheap=*:--heap=%*} %{mslot=*:--slot=%*} %{mtasks=*:--tasks=%*} %{mtask-stack=*:--task-stack=%*} %{g*:--debug-info}"
#undef  ASM_SPEC
#define ASM_SPEC ""
#undef  CC1_SPEC
#define CC1_SPEC ""

#define TARGET_CPU_CPP_BUILTINS()		\
  do						\
    {						\
      builtin_define ("__lms__");		\
      builtin_define ("__LMS__");		\
      builtin_define ("__EV3__");		\
      builtin_define ("__LMS_DOUBLE_IS_FLOAT__");	\
      builtin_assert ("cpu=lms");		\
      builtin_assert ("machine=lms");		\
    }						\
  while (0)

/* ------------------------------------------------------------------ */
/* Storage layout.                                                     */
/* ------------------------------------------------------------------ */

#define BITS_BIG_ENDIAN 0
#define BYTES_BIG_ENDIAN 0
#define WORDS_BIG_ENDIAN 0

#define UNITS_PER_WORD 4
#define MIN_UNITS_PER_WORD 4

#define PROMOTE_MODE(MODE, UNSIGNEDP, TYPE)		\
  do							\
    {							\
      if (GET_MODE_CLASS (MODE) == MODE_INT		\
	  && GET_MODE_SIZE (MODE) < UNITS_PER_WORD)	\
	(MODE) = SImode;				\
    }							\
  while (0)

#define PARM_BOUNDARY 32
#define STACK_BOUNDARY 32
#define FUNCTION_BOUNDARY 8
#define BIGGEST_ALIGNMENT 32
#define EMPTY_FIELD_BOUNDARY 32
#define STRUCTURE_SIZE_BOUNDARY 8
#define PCC_BITFIELD_TYPE_MATTERS 1

/* Indirect accesses copy bytes (opMEMORY_READ/WRITE) and so work at any
   alignment.  Direct global variable operands must be aligned; the
   backend only uses them when the alignment is known.  */
#define STRICT_ALIGNMENT 0

#define INT_TYPE_SIZE 32
#define SHORT_TYPE_SIZE 16
#define LONG_TYPE_SIZE 32
#define LONG_LONG_TYPE_SIZE 64
#define DEFAULT_SIGNED_CHAR 1

#undef  SIZE_TYPE
#define SIZE_TYPE "unsigned int"
#undef  PTRDIFF_TYPE
#define PTRDIFF_TYPE "int"
#undef  WCHAR_TYPE
#define WCHAR_TYPE "int"
#undef  WCHAR_TYPE_SIZE
#define WCHAR_TYPE_SIZE 32
#undef  WINT_TYPE
#define WINT_TYPE "int"

#define Pmode SImode
#define FUNCTION_MODE QImode
#define CASE_VECTOR_MODE SImode
#define MOVE_MAX 4
#define SLOW_BYTE_ACCESS 0
#define MAX_REGS_PER_ADDRESS 1
#define STORE_FLAG_VALUE 1
#define NO_FUNCTION_CSE 1
#define HAS_LONG_COND_BRANCH true
#define HAS_LONG_UNCOND_BRANCH true

/* ------------------------------------------------------------------ */
/* Registers.                                                          */
/* ------------------------------------------------------------------ */

#define LMS_R0		0
#define LMS_R16		16	/* first callee saved register */
#define LMS_FP		32	/* hard frame pointer, callee saved */
#define LMS_LR		33	/* return address */
#define LMS_SP		34	/* stack pointer */
#define LMS_QFP		35	/* soft frame pointer (eliminated) */
#define LMS_QAP		36	/* argument pointer (eliminated) */
#define FIRST_PSEUDO_REGISTER 37

#define LMS_NUM_ARG_REGS 8

#define REGISTER_NAMES {						\
  "$r0",  "$r1",  "$r2",  "$r3",  "$r4",  "$r5",  "$r6",  "$r7",	\
  "$r8",  "$r9",  "$r10", "$r11", "$r12", "$r13", "$r14", "$r15",	\
  "$r16", "$r17", "$r18", "$r19", "$r20", "$r21", "$r22", "$r23",	\
  "$r24", "$r25", "$r26", "$r27", "$r28", "$r29", "$r30", "$r31",	\
  "$fp",  "$lr",  "$sp",  "?fp",  "?ap" }

#define FIXED_REGISTERS {			\
  0, 0, 0, 0, 0, 0, 0, 0,			\
  0, 0, 0, 0, 0, 0, 0, 0,			\
  0, 0, 0, 0, 0, 0, 0, 0,			\
  0, 0, 0, 0, 0, 0, 0, 0,			\
  0, 1, 1, 1, 1 }

#define CALL_USED_REGISTERS {			\
  1, 1, 1, 1, 1, 1, 1, 1,			\
  1, 1, 1, 1, 1, 1, 1, 1,			\
  0, 0, 0, 0, 0, 0, 0, 0,			\
  0, 0, 0, 0, 0, 0, 0, 0,			\
  0, 1, 1, 1, 1 }

/* Allocate argument registers last among the call clobbered ones, and
   prefer r0..r5 which have the short (1 byte) operand encoding.  */
#define REG_ALLOC_ORDER {						\
  0, 1, 2, 3, 4, 5, 8, 9, 10, 11, 12, 13, 14, 15, 6, 7,		\
  16, 17, 18, 19, 20, 21, 22, 23, 24, 25, 26, 27, 28, 29, 30, 31,	\
  32, 33, 34, 35, 36 }

enum reg_class
{
  NO_REGS,
  GENERAL_REGS,
  ALL_REGS,
  LIM_REG_CLASSES
};

#define N_REG_CLASSES LIM_REG_CLASSES
#define REG_CLASS_NAMES { "NO_REGS", "GENERAL_REGS", "ALL_REGS" }
#define REG_CLASS_CONTENTS			\
{ { 0x00000000, 0x00000000 },			\
  { 0xFFFFFFFF, 0x0000001F },			\
  { 0xFFFFFFFF, 0x0000001F } }

#define REGNO_REG_CLASS(R) ((R) < FIRST_PSEUDO_REGISTER ? GENERAL_REGS : NO_REGS)
#define BASE_REG_CLASS GENERAL_REGS
#define INDEX_REG_CLASS NO_REGS

#define LMS_HARD_REGNO_OK_FOR_BASE_P(N) \
  ((unsigned) (N) < FIRST_PSEUDO_REGISTER && (N) != LMS_LR)
#define REGNO_OK_FOR_BASE_P(N) lms_regno_ok_for_base_p (N)
#define REGNO_OK_FOR_INDEX_P(N) 0
extern bool lms_regno_ok_for_base_p (int);

/* ------------------------------------------------------------------ */
/* Stack layout and calling conventions.                               */
/* ------------------------------------------------------------------ */

/* Frame (addresses grow upwards):

	incoming stack arguments	<- ?ap  (= caller's $sp)
	saved registers (one block)
	local variables			<- ?fp, $fp when needed
	outgoing arguments		<- $sp  */

#define STACK_GROWS_DOWNWARD 1
#define FRAME_GROWS_DOWNWARD 0
#define FIRST_PARM_OFFSET(F) 0
#define ACCUMULATE_OUTGOING_ARGS 1

#define STACK_POINTER_REGNUM LMS_SP
#define FRAME_POINTER_REGNUM LMS_QFP
#define HARD_FRAME_POINTER_REGNUM LMS_FP
#define ARG_POINTER_REGNUM LMS_QAP

#define ELIMINABLE_REGS						\
{ { ARG_POINTER_REGNUM,   STACK_POINTER_REGNUM },		\
  { ARG_POINTER_REGNUM,   HARD_FRAME_POINTER_REGNUM },		\
  { FRAME_POINTER_REGNUM, STACK_POINTER_REGNUM },		\
  { FRAME_POINTER_REGNUM, HARD_FRAME_POINTER_REGNUM } }

#define INITIAL_ELIMINATION_OFFSET(FROM, TO, OFFSET) \
  ((OFFSET) = lms_initial_elimination_offset ((FROM), (TO)))

#define CUMULATIVE_ARGS int
#define INIT_CUMULATIVE_ARGS(CUM, FNTYPE, LIBNAME, FNDECL, N_NAMED_ARGS) \
  ((CUM) = 0)
#define FUNCTION_ARG_REGNO_P(R) ((unsigned) (R) < LMS_NUM_ARG_REGS)

#define INCOMING_RETURN_ADDR_RTX gen_rtx_REG (Pmode, LMS_LR)
#define RETURN_ADDR_RTX(COUNT, FRAME) lms_return_addr_rtx ((COUNT), (FRAME))
#define DWARF_FRAME_RETURN_COLUMN DWARF_FRAME_REGNUM (LMS_LR)
#define DWARF2_UNWIND_INFO 0
/* Emit .file / .loc directives: the assembler turns them into the line
   table of the .dbg file used by the Impactor debugger.  */
#define DWARF2_ASM_LINE_DEBUG_INFO 1

#define EXIT_IGNORE_STACK 0

#define FUNCTION_PROFILER(FILE, LABELNO) \
  sorry ("profiling is not supported for the LMS VM")

#define TRAMPOLINE_SIZE 4
#define TRAMPOLINE_ALIGNMENT 32

/* ------------------------------------------------------------------ */
/* Assembler output.                                                   */
/* ------------------------------------------------------------------ */

#undef  ASM_COMMENT_START
#define ASM_COMMENT_START ";"
#define ASM_APP_ON ""
#define ASM_APP_OFF ""

#undef  TEXT_SECTION_ASM_OP
#define TEXT_SECTION_ASM_OP "\t.text"
#undef  DATA_SECTION_ASM_OP
#define DATA_SECTION_ASM_OP "\t.data"
#undef  BSS_SECTION_ASM_OP
#define BSS_SECTION_ASM_OP "\t.bss"
#undef  GLOBAL_ASM_OP
#define GLOBAL_ASM_OP "\t.globl\t"

#undef  ASM_OUTPUT_ALIGN
#define ASM_OUTPUT_ALIGN(STREAM, POWER)			\
  do							\
    {							\
      if ((POWER) > 0)					\
	fprintf ((STREAM), "\t.p2align\t%d\n", (POWER));	\
    }							\
  while (0)

#define ASM_OUTPUT_ADDR_VEC_ELT(STREAM, VALUE) \
  fprintf ((STREAM), "\t.long\t.L%d\n", (VALUE))
#define ASM_OUTPUT_ADDR_DIFF_ELT(STREAM, BODY, VALUE, REL) \
  fprintf ((STREAM), "\t.long\t.L%d-.L%d\n", (VALUE), (REL))

#undef  USER_LABEL_PREFIX
#define USER_LABEL_PREFIX ""
#undef  LOCAL_LABEL_PREFIX
#define LOCAL_LABEL_PREFIX "."

#endif /* GCC_LMS_H */
