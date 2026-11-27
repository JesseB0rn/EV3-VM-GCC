/* Target code for the LMS2012 virtual machine (LEGO MINDSTORMS EV3).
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

#define IN_TARGET_CODE 1

#include "config.h"
#include "system.h"
#include "coretypes.h"
#include "backend.h"
#include "target.h"
#include "rtl.h"
#include "tree.h"
#include "stringpool.h"
#include "attribs.h"
#include "df.h"
#include "memmodel.h"
#include "tm_p.h"
#include "opts.h"
#include "langhooks.h"
#include "regs.h"
#include "emit-rtl.h"
#include "diagnostic-core.h"
#include "output.h"
#include "stor-layout.h"
#include "varasm.h"
#include "calls.h"
#include "explow.h"
#include "expr.h"
#include "builtins.h"
#include "insn-config.h"
#include "recog.h"
#include "tm-constrs.h"
#include "real.h"

/* This file should be included last.  */
#include "target-def.h"

/* Per function frame information.  */
struct GTY(()) machine_function
{
  bool computed;
  HOST_WIDE_INT outgoing;	/* outgoing argument area */
  HOST_WIDE_INT locals;		/* local variables */
  HOST_WIDE_INT save_size;	/* register save block */
  HOST_WIDE_INT total;		/* total frame size */
  int save_first;		/* first saved hard register, or -1 */
  int save_last;		/* last saved hard register */
};

static struct machine_function *
lms_init_machine_status (void)
{
  return ggc_cleared_alloc<machine_function> ();
}

static void
lms_option_override (void)
{
  init_machine_status = lms_init_machine_status;
  /* No unwind tables: there is no unwinder for the VM.  */
  flag_asynchronous_unwind_tables = 0;
  flag_unwind_tables = 0;
  /* One section per function / object, so the linker's default
     --gc-sections can drop everything unused (images shrink a lot).  */
  if (!OPTION_SET_P (flag_function_sections))
    flag_function_sections = 1;
  if (!OPTION_SET_P (flag_data_sections))
    flag_data_sections = 1;
  /* C++: no exception support (there is no unwinder for the VM) and no
     RTTI runtime; both stay available if requested explicitly.  */
  if (lang_GNU_CXX ())
    {
      if (!OPTION_SET_P (flag_exceptions))
	flag_exceptions = 0;
      if (!OPTION_SET_P (flag_rtti))
	flag_rtti = 0;
    }
  /* The assembler supports .loc but not location views.  */
  if (!OPTION_SET_P (debug_variable_location_views))
    {
      debug_variable_location_views = 0;
      global_options_set.x_debug_variable_location_views = 1;
    }
}

bool
lms_regno_ok_for_base_p (int regno)
{
  if (regno >= FIRST_PSEUDO_REGISTER)
    {
      if (!reg_renumber)
	return false;
      regno = reg_renumber[regno];
      if (regno < 0)
	return false;
    }
  return LMS_HARD_REGNO_OK_FOR_BASE_P (regno);
}

/* ------------------------------------------------------------------ */
/* Registers and modes.                                                */
/* ------------------------------------------------------------------ */

static unsigned int
lms_hard_regno_nregs (unsigned int, machine_mode mode)
{
  return CEIL (GET_MODE_SIZE (mode), UNITS_PER_WORD);
}

static bool
lms_hard_regno_mode_ok (unsigned int regno, machine_mode mode)
{
  if (GET_MODE_SIZE (mode) <= UNITS_PER_WORD)
    return true;
  /* Multi word values live in consecutive general registers r0..r31.  */
  return regno + lms_hard_regno_nregs (regno, mode) <= LMS_FP;
}

static bool
lms_modes_tieable_p (machine_mode, machine_mode)
{
  return true;
}

static machine_mode
lms_c_mode_for_floating_type (enum tree_index ti)
{
  /* The VM only has single precision (DATAF).  */
  if (ti == TI_DOUBLE_TYPE || ti == TI_LONG_DOUBLE_TYPE)
    return SFmode;
  return default_mode_for_floating_type (ti);
}

/* ------------------------------------------------------------------ */
/* Frame layout.                                                       */
/* ------------------------------------------------------------------ */

static bool
lms_save_reg_p (int regno)
{
  if (regno == LMS_LR)
    return df_regs_ever_live_p (LMS_LR) || !crtl->is_leaf
	   || crtl->calls_eh_return;
  if (regno == LMS_FP && frame_pointer_needed)
    return true;
  return df_regs_ever_live_p (regno) && !call_used_or_fixed_reg_p (regno);
}

static void
lms_compute_frame (void)
{
  struct machine_function *m = cfun->machine;
  int first = -1, last = -1;

  for (int regno = LMS_R16; regno <= LMS_LR; regno++)
    if (lms_save_reg_p (regno))
      {
	if (first < 0)
	  first = regno;
	last = regno;
      }

  m->outgoing = ROUND_UP (crtl->outgoing_args_size, 4);
  m->locals = ROUND_UP (get_frame_size (), 4);
  m->save_first = first;
  m->save_last = last;
  m->save_size = first < 0 ? 0 : 4 * (last - first + 1);
  m->total = m->outgoing + m->locals + m->save_size;
  m->computed = true;
}

HOST_WIDE_INT
lms_initial_elimination_offset (int from, int to)
{
  lms_compute_frame ();
  struct machine_function *m = cfun->machine;

  if (from == FRAME_POINTER_REGNUM && to == STACK_POINTER_REGNUM)
    return m->outgoing;
  if (from == FRAME_POINTER_REGNUM && to == HARD_FRAME_POINTER_REGNUM)
    return 0;
  if (from == ARG_POINTER_REGNUM && to == STACK_POINTER_REGNUM)
    return m->total;
  if (from == ARG_POINTER_REGNUM && to == HARD_FRAME_POINTER_REGNUM)
    return m->total - m->outgoing;
  gcc_unreachable ();
}

static bool
lms_can_eliminate (const int, const int to)
{
  return to == HARD_FRAME_POINTER_REGNUM || !frame_pointer_needed;
}

/* Build (parallel [(set (mem (sp + off + 4i)) (reg first+i)) ...]) or the
   corresponding restore.  */
static rtx
lms_block_transfer (bool save, int first, int last, HOST_WIDE_INT off)
{
  int n = last - first + 1;
  rtvec v = rtvec_alloc (n);
  for (int i = 0; i < n; i++)
    {
      rtx mem = gen_frame_mem (SImode,
			       plus_constant (Pmode, stack_pointer_rtx,
					      off + 4 * i));
      rtx reg = gen_rtx_REG (SImode, first + i);
      RTVEC_ELT (v, i) = save ? gen_rtx_SET (mem, reg) : gen_rtx_SET (reg, mem);
    }
  return gen_rtx_PARALLEL (VOIDmode, v);
}

void
lms_expand_prologue (void)
{
  lms_compute_frame ();
  struct machine_function *m = cfun->machine;

  if (flag_stack_usage_info)
    current_function_static_stack_size = m->total;

  if (m->total)
    emit_insn (gen_addsi3 (stack_pointer_rtx, stack_pointer_rtx,
			   GEN_INT (-m->total)));
  if (m->save_first >= 0)
    emit_insn (lms_block_transfer (true, m->save_first, m->save_last,
				   m->outgoing + m->locals));
  if (frame_pointer_needed)
    emit_insn (gen_addsi3 (hard_frame_pointer_rtx, stack_pointer_rtx,
			   GEN_INT (m->outgoing)));
}

void
lms_expand_epilogue (void)
{
  lms_compute_frame ();
  struct machine_function *m = cfun->machine;

  if (frame_pointer_needed && cfun->calls_alloca)
    emit_insn (gen_addsi3 (stack_pointer_rtx, hard_frame_pointer_rtx,
			   GEN_INT (-m->outgoing)));
  if (m->save_first >= 0)
    emit_insn (lms_block_transfer (false, m->save_first, m->save_last,
				   m->outgoing + m->locals));
  if (m->total)
    emit_insn (gen_addsi3 (stack_pointer_rtx, stack_pointer_rtx,
			   GEN_INT (m->total)));
  emit_jump_insn (gen_lms_return ());
}

/* Predicate helper for the register block save/restore patterns.  */
bool
lms_block_transfer_p (rtx op, bool save)
{
  if (GET_CODE (op) != PARALLEL || XVECLEN (op, 0) < 1)
    return false;
  int n = XVECLEN (op, 0);
  int first = -1;
  HOST_WIDE_INT off0 = 0;
  for (int i = 0; i < n; i++)
    {
      rtx set = XVECEXP (op, 0, i);
      if (GET_CODE (set) != SET)
	return false;
      rtx reg = save ? SET_SRC (set) : SET_DEST (set);
      rtx mem = save ? SET_DEST (set) : SET_SRC (set);
      if (!REG_P (reg) || GET_MODE (reg) != SImode || !MEM_P (mem))
	return false;
      rtx addr = XEXP (mem, 0);
      HOST_WIDE_INT off;
      if (REG_P (addr) && REGNO (addr) == STACK_POINTER_REGNUM)
	off = 0;
      else if (GET_CODE (addr) == PLUS
	       && REG_P (XEXP (addr, 0))
	       && REGNO (XEXP (addr, 0)) == STACK_POINTER_REGNUM
	       && CONST_INT_P (XEXP (addr, 1)))
	off = INTVAL (XEXP (addr, 1));
      else
	return false;
      if (i == 0)
	{
	  first = REGNO (reg);
	  off0 = off;
	  if (first < LMS_R16)
	    return false;
	}
      else if ((int) REGNO (reg) != first + i || off != off0 + 4 * i)
	return false;
      if (REGNO (reg) > LMS_LR)
	return false;
    }
  return true;
}

const char *
lms_output_block_transfer (rtx op, bool save)
{
  int n = XVECLEN (op, 0);
  rtx set = XVECEXP (op, 0, 0);
  rtx reg = save ? SET_SRC (set) : SET_DEST (set);
  rtx mem = save ? SET_DEST (set) : SET_SRC (set);
  rtx ops[2] = { reg, mem };
  char buf[64];
  snprintf (buf, sizeof buf, "%s%d\t%%0, %%A1", save ? "st" : "ld", 4 * n);
  output_asm_insn (buf, ops);
  return "";
}

rtx
lms_return_addr_rtx (int count, rtx)
{
  if (count != 0)
    return const0_rtx;
  return get_hard_reg_initial_val (Pmode, LMS_LR);
}

/* ------------------------------------------------------------------ */
/* Argument passing.                                                   */
/* ------------------------------------------------------------------ */

static int
lms_arg_words (const function_arg_info &arg)
{
  HOST_WIDE_INT size = arg.promoted_size_in_bytes ();
  return CEIL (size, UNITS_PER_WORD);
}

static rtx
lms_function_arg (cumulative_args_t cum_v, const function_arg_info &arg)
{
  CUMULATIVE_ARGS *cum = get_cumulative_args (cum_v);
  if (arg.end_marker_p () || !arg.named)
    return NULL_RTX;
  int words = lms_arg_words (arg);
  if (*cum + words > LMS_NUM_ARG_REGS)
    return NULL_RTX;
  return gen_rtx_REG (arg.mode, LMS_R0 + *cum);
}

static void
lms_function_arg_advance (cumulative_args_t cum_v, const function_arg_info &arg)
{
  CUMULATIVE_ARGS *cum = get_cumulative_args (cum_v);
  if (!arg.named)
    return;
  int words = lms_arg_words (arg);
  if (*cum + words > LMS_NUM_ARG_REGS)
    *cum = LMS_NUM_ARG_REGS;
  else
    *cum += words;
}

static bool
lms_return_in_memory (const_tree type, const_tree)
{
  HOST_WIDE_INT size = int_size_in_bytes (type);
  return size == -1 || size > 2 * UNITS_PER_WORD;
}

static rtx
lms_function_value (const_tree valtype, const_tree, bool)
{
  machine_mode mode = TYPE_MODE (valtype);
  int unsignedp = TYPE_UNSIGNED (valtype);
  mode = promote_mode (valtype, mode, &unsignedp);
  return gen_rtx_REG (mode, LMS_R0);
}

static rtx
lms_libcall_value (machine_mode mode, const_rtx)
{
  return gen_rtx_REG (mode, LMS_R0);
}

static bool
lms_function_value_regno_p (const unsigned int regno)
{
  return regno == LMS_R0 || regno == LMS_R0 + 1;
}

static bool
lms_pass_by_reference (cumulative_args_t, const function_arg_info &arg)
{
  return arg.aggregate_type_p () && int_size_in_bytes (arg.type) < 0;
}

static rtx
lms_static_chain (const_tree, bool)
{
  return gen_rtx_REG (Pmode, 15);
}

static void
lms_trampoline_init (rtx, tree, rtx)
{
  sorry ("taking the address of a nested function is not supported "
	 "on the LMS VM");
}

/* ------------------------------------------------------------------ */
/* Addresses and constants.                                            */
/* ------------------------------------------------------------------ */

static bool
lms_base_reg_p (rtx x, bool strict)
{
  if (!REG_P (x))
    return false;
  int regno = REGNO (x);
  if (strict)
    return lms_regno_ok_for_base_p (regno);
  return regno >= FIRST_PSEUDO_REGISTER || LMS_HARD_REGNO_OK_FOR_BASE_P (regno);
}

static bool
lms_legitimate_address_p (machine_mode, rtx x, bool strict, code_helper)
{
  if (lms_base_reg_p (x, strict))
    return true;
  if (GET_CODE (x) == PLUS
      && lms_base_reg_p (XEXP (x, 0), strict)
      && CONST_INT_P (XEXP (x, 1))
      && IN_RANGE (INTVAL (XEXP (x, 1)), -0x7fffffff, 0x7fffffff))
    return true;
  if (GET_CODE (x) == SYMBOL_REF || GET_CODE (x) == LABEL_REF
      || GET_CODE (x) == CONST)
    return true;
  if (CONST_INT_P (x) && IN_RANGE (INTVAL (x), 0, 0x7fffffff))
    return true;
  return false;
}

/* True if MEM can be used directly as a global variable operand: its
   address is a link time constant and the access is naturally aligned
   (the firmware validator rejects misaligned 16/32 bit variables).  */
bool
lms_direct_mem_p (rtx mem)
{
  if (!MEM_P (mem))
    return false;
  rtx addr = XEXP (mem, 0);
  if (!(GET_CODE (addr) == SYMBOL_REF || GET_CODE (addr) == CONST
	|| GET_CODE (addr) == LABEL_REF || CONST_INT_P (addr)))
    return false;
  if (GET_CODE (addr) == SYMBOL_REF && SYMBOL_REF_FUNCTION_P (addr))
    return false;
  HOST_WIDE_INT size = GET_MODE_SIZE (GET_MODE (mem));
  if (size != 1 && size != 2 && size != 4)
    return false;
  if (CONST_INT_P (addr))
    return INTVAL (addr) % size == 0;
  return MEM_ALIGN (mem) >= (unsigned) size * BITS_PER_UNIT;
}

/* ------------------------------------------------------------------ */
/* Operand printing.                                                   */
/* ------------------------------------------------------------------ */

static void
lms_print_constant (FILE *file, rtx x)
{
  if (CONST_INT_P (x))
    fprintf (file, HOST_WIDE_INT_PRINT_DEC, INTVAL (x));
  else if (CONST_DOUBLE_P (x) && GET_MODE (x) == SFmode)
    {
      long l;
      REAL_VALUE_TO_TARGET_SINGLE (*CONST_DOUBLE_REAL_VALUE (x), l);
      fprintf (file, "%ld", (long) (int) l);
    }
  else
    output_addr_const (file, x);
}

static void
lms_print_operand_address (FILE *file, machine_mode, rtx x)
{
  switch (GET_CODE (x))
    {
    case REG:
      fputs (reg_names[REGNO (x)], file);
      break;
    case PLUS:
      if (REG_P (XEXP (x, 0)) && CONST_INT_P (XEXP (x, 1)))
	{
	  fprintf (file, "%s, " HOST_WIDE_INT_PRINT_DEC,
		   reg_names[REGNO (XEXP (x, 0))], INTVAL (XEXP (x, 1)));
	  break;
	}
      /* Fall through.  */
    default:
      if (CONSTANT_P (x))
	output_addr_const (file, x);
      else
	output_operand_lossage ("invalid address");
      break;
    }
}

/* Operand codes:
     (none)  register, constant, or direct global memory operand
     A       address of a memory operand, in ldN/stN form ("base[, off]")
     H / L   high / low word of a double word register or constant
     B       constant biased by 0x80000000 (unsigned comparisons)  */
static void
lms_print_operand (FILE *file, rtx x, int code)
{
  switch (code)
    {
    case 'A':
      if (!MEM_P (x))
	{
	  output_operand_lossage ("%%A needs a memory operand");
	  return;
	}
      lms_print_operand_address (file, GET_MODE (x), XEXP (x, 0));
      return;

    case 'H':
    case 'L':
      if (REG_P (x))
	{
	  fputs (reg_names[REGNO (x) + (code == 'H')], file);
	  return;
	}
      if (CONST_INT_P (x))
	{
	  HOST_WIDE_INT v = INTVAL (x);
	  v = code == 'H' ? (v >> 32) : (HOST_WIDE_INT) (int) (v & 0xffffffff);
	  fprintf (file, HOST_WIDE_INT_PRINT_DEC, v);
	  return;
	}
      output_operand_lossage ("invalid operand for %%%c", code);
      return;

    case 'B':
      if (CONST_INT_P (x))
	{
	  HOST_WIDE_INT v = (INTVAL (x) & 0xffffffff) ^ 0x80000000;
	  fprintf (file, HOST_WIDE_INT_PRINT_DEC, (HOST_WIDE_INT) (int) v);
	  return;
	}
      output_operand_lossage ("invalid operand for %%B");
      return;

    case 0:
      break;

    default:
      output_operand_lossage ("unknown operand code %c", code);
      return;
    }

  switch (GET_CODE (x))
    {
    case REG:
      fputs (reg_names[REGNO (x)], file);
      return;
    case MEM:
      if (!lms_direct_mem_p (x)
	  && !CONSTANT_P (XEXP (x, 0)))
	{
	  output_operand_lossage ("memory operand with a non-constant "
				  "address cannot be used directly; use %%A");
	  return;
	}
      fputc ('@', file);
      output_addr_const (file, XEXP (x, 0));
      return;
    default:
      lms_print_constant (file, x);
      return;
    }
}

/* ------------------------------------------------------------------ */
/* Instruction output.                                                 */
/* ------------------------------------------------------------------ */

static const char *const lms_move_op[] = { 0, "MOVE8_8", "MOVE16_16", 0, "MOVE32_32" };

const char *
lms_output_move (rtx *operands, machine_mode mode)
{
  rtx dst = operands[0], src = operands[1];
  int size = GET_MODE_SIZE (mode);
  static char buf[128];

  gcc_assert (size == 1 || size == 2 || size == 4);

  if (REG_P (dst))
    {
      if (REG_P (src) || CONSTANT_P (src) || CONST_DOUBLE_P (src))
	return "MOVE32_32\t%1, %0";
      gcc_assert (MEM_P (src));
      if (lms_direct_mem_p (src))
	snprintf (buf, sizeof buf, "%s\t%%1, %%0", lms_move_op[size]);
      else
	snprintf (buf, sizeof buf, "ld%d\t%%0, %%A1", size);
      return buf;
    }

  gcc_assert (MEM_P (dst));
  if (lms_direct_mem_p (dst))
    {
      snprintf (buf, sizeof buf, "%s\t%%1, %%0", lms_move_op[size]);
      return buf;
    }
  if (REG_P (src))
    snprintf (buf, sizeof buf, "st%d\t%%1, %%A0", size);
  else
    snprintf (buf, sizeof buf, "MOVE32_32\t%%1, $t1\n\tst%d\t$t1, %%A0", size);
  return buf;
}

/* Load a QImode / HImode memory or register operand into operand 0 and
   extend it.  */
const char *
lms_output_extend (rtx *operands, machine_mode from, bool sign)
{
  int size = GET_MODE_SIZE (from);
  rtx src = operands[1];
  const char *mask = size == 1 ? "255" : "65535";
  const char *bias = size == 1 ? "128" : "32768";
  char buf[160];

  if (MEM_P (src))
    {
      if (lms_direct_mem_p (src))
	snprintf (buf, sizeof buf, "%s\t%%1, %%0", lms_move_op[size]);
      else
	snprintf (buf, sizeof buf, "ld%d\t%%0, %%A1", size);
      output_asm_insn (buf, operands);
      snprintf (buf, sizeof buf, "AND32\t%%0, %s, %%0", mask);
    }
  else
    snprintf (buf, sizeof buf, "AND32\t%%1, %s, %%0", mask);
  output_asm_insn (buf, operands);
  if (sign)
    {
      snprintf (buf, sizeof buf, "XOR32\t%%0, %s, %%0", bias);
      output_asm_insn (buf, operands);
      snprintf (buf, sizeof buf, "SUB32\t%%0, %s, %%0", bias);
      output_asm_insn (buf, operands);
    }
  return "";
}

static const char *
lms_cmp_suffix (enum rtx_code code)
{
  switch (code)
    {
    case EQ: return "EQ";
    case NE: return "NEQ";
    case LT: case LTU: return "LT";
    case LE: case LEU: return "LTEQ";
    case GT: case GTU: return "GT";
    case GE: case GEU: return "GTEQ";
    default: gcc_unreachable ();
    }
}

static bool
lms_unsigned_code_p (enum rtx_code code)
{
  return code == LTU || code == LEU || code == GTU || code == GEU;
}

/* Emit code that makes operands A and B (indices into OPERANDS) usable
   for an unsigned comparison by flipping their sign bits into $t1/$t2.
   Returns the template fragments for both operands.  */
static void
lms_bias_operands (rtx *operands, int a, int b, const char **pa,
		   const char **pb)
{
  char buf[64];
  static char ta[8], tb[8];
  if (CONST_INT_P (operands[a]))
    snprintf (ta, sizeof ta, "%%B%d", a);
  else
    {
      snprintf (buf, sizeof buf, "XOR32\t%%%d, $kmin, $t1", a);
      output_asm_insn (buf, operands);
      strcpy (ta, "$t1");
    }
  if (CONST_INT_P (operands[b]))
    snprintf (tb, sizeof tb, "%%B%d", b);
  else
    {
      snprintf (buf, sizeof buf, "XOR32\t%%%d, $kmin, $t2", b);
      output_asm_insn (buf, operands);
      strcpy (tb, "$t2");
    }
  *pa = ta;
  *pb = tb;
}

/* operands: 0 comparison, 1 a, 2 b, 3 label.  */
const char *
lms_output_cbranch (rtx *operands, machine_mode mode)
{
  enum rtx_code code = GET_CODE (operands[0]);
  char buf[128];

  if (mode == SFmode)
    {
      switch (code)
	{
	case EQ: case NE: case LT: case LE: case GT: case GE:
	  snprintf (buf, sizeof buf, "JR_%sF\t%%1, %%2, %%l3", lms_cmp_suffix (code));
	  output_asm_insn (buf, operands);
	  return "";
	case UNORDERED:
	  output_asm_insn ("JR_NAN\t%1, %l3", operands);
	  output_asm_insn ("JR_NAN\t%2, %l3", operands);
	  return "";
	case UNLT: case UNLE: case UNGT: case UNGE: case UNEQ:
	  {
	    enum rtx_code o = code == UNLT ? LT : code == UNLE ? LE
			      : code == UNGT ? GT : code == UNGE ? GE : EQ;
	    output_asm_insn ("JR_NAN\t%1, %l3", operands);
	    output_asm_insn ("JR_NAN\t%2, %l3", operands);
	    snprintf (buf, sizeof buf, "JR_%sF\t%%1, %%2, %%l3", lms_cmp_suffix (o));
	    output_asm_insn (buf, operands);
	    return "";
	  }
	case LTGT:
	  output_asm_insn ("JR_LTF\t%1, %2, %l3", operands);
	  output_asm_insn ("JR_GTF\t%1, %2, %l3", operands);
	  return "";
	case ORDERED:
	  {
	    static int n;
	    n++;
	    snprintf (buf, sizeof buf, "JR_NAN\t%%1, .Llmso%d", n);
	    output_asm_insn (buf, operands);
	    snprintf (buf, sizeof buf, "JR_NAN\t%%2, .Llmso%d", n);
	    output_asm_insn (buf, operands);
	    output_asm_insn ("JR\t%l3", operands);
	    fprintf (asm_out_file, ".Llmso%d:\n", n);
	    return "";
	  }
	default:
	  gcc_unreachable ();
	}
    }

  if (lms_unsigned_code_p (code))
    {
      /* Comparisons against zero simplify.  */
      if (operands[2] == const0_rtx)
	{
	  if (code == GEU)
	    return "JR\t%l3";
	  if (code == LTU)
	    return "";
	  if (code == GTU)
	    return "JR_NEQ32\t%1, 0, %l3";
	  return "JR_EQ32\t%1, 0, %l3";
	}
      const char *a, *b;
      lms_bias_operands (operands, 1, 2, &a, &b);
      snprintf (buf, sizeof buf, "JR_%s32\t%s, %s, %%l3", lms_cmp_suffix (code), a, b);
      output_asm_insn (buf, operands);
      return "";
    }
  snprintf (buf, sizeof buf, "JR_%s32\t%%1, %%2, %%l3", lms_cmp_suffix (code));
  output_asm_insn (buf, operands);
  return "";
}

/* operands: 0 result, 1 comparison, 2 a, 3 b.  */
const char *
lms_output_cstore (rtx *operands, machine_mode mode)
{
  enum rtx_code code = GET_CODE (operands[1]);
  char buf[128];
  const char *a = "%2", *b = "%3";

  if (mode != SFmode && lms_unsigned_code_p (code))
    lms_bias_operands (operands, 2, 3, &a, &b);
  snprintf (buf, sizeof buf, "CP_%s%s\t%s, %s, $t3", lms_cmp_suffix (code),
	    mode == SFmode ? "F" : "32", a, b);
  output_asm_insn (buf, operands);
  return "MOVE8_32\t$t3, %0";
}

/* Arithmetic right shifts by a constant: floor (x / 2^n) computed as
   m = x < 0 ? -1 : 0;  ((x ^ m) / 2^n) ^ m.  */
const char *
lms_output_ashr (rtx *operands)
{
  HOST_WIDE_INT n = INTVAL (operands[2]) & 31;
  char buf[96];
  if (n == 0)
    return "MOVE32_32\t%1, %0";
  output_asm_insn ("CP_LT32\t%1, 0, $t1", operands);
  output_asm_insn ("SELECT32\t$t1, -1, 0, $t2", operands);
  output_asm_insn ("XOR32\t%1, $t2, $t3", operands);
  snprintf (buf, sizeof buf, "DIV32\t$t3, %ld, $t3",
	    (long) (int) ((unsigned HOST_WIDE_INT) 1 << n));
  output_asm_insn (buf, operands);
  return "XOR32\t$t3, $t2, %0";
}

const char *
lms_output_lshr (rtx *operands)
{
  HOST_WIDE_INT n = INTVAL (operands[2]) & 31;
  char buf[96];
  if (n == 0)
    return "MOVE32_32\t%1, %0";
  output_asm_insn ("AND32\t%1, 2147483647, $t3", operands);
  snprintf (buf, sizeof buf, "DIV32\t$t3, %ld, $t3",
	    (long) (int) ((unsigned HOST_WIDE_INT) 1 << n));
  output_asm_insn (buf, operands);
  output_asm_insn ("CP_LT32\t%1, 0, $t1", operands);
  snprintf (buf, sizeof buf, "SELECT32\t$t1, %ld, 0, $t2",
	    (long) ((HOST_WIDE_INT) 1 << (31 - n)));
  output_asm_insn (buf, operands);
  return "OR32\t$t3, $t2, %0";
}

/* Conditional move: operands 0 dest, 1 comparison, 2 a, 3 b,
   4 value if true, 5 value if false.  */
const char *
lms_output_movcc (rtx *operands, machine_mode cmpmode)
{
  enum rtx_code code = GET_CODE (operands[1]);
  char buf[128];
  const char *a = "%2", *b = "%3";
  if (cmpmode != SFmode && lms_unsigned_code_p (code))
    lms_bias_operands (operands, 2, 3, &a, &b);
  snprintf (buf, sizeof buf, "CP_%s%s\t%s, %s, $t3", lms_cmp_suffix (code),
	    cmpmode == SFmode ? "F" : "32", a, b);
  output_asm_insn (buf, operands);
  return "SELECT32\t$t3, %4, %5, %0";
}

/* Block copy of a constant number of bytes through the scratch buffer.  */
bool
lms_expand_cpymem (rtx *operands)
{
  rtx dst = operands[0], src = operands[1], len = operands[2];
  if (!CONST_INT_P (len) || INTVAL (len) <= 0)
    return false;
  HOST_WIDE_INT n = INTVAL (len);
  const HOST_WIDE_INT chunk = 256;	/* size of $scr */
  if (n > 4 * chunk)
    return false;
  dst = replace_equiv_address (dst, force_reg (Pmode, XEXP (dst, 0)));
  src = replace_equiv_address (src, force_reg (Pmode, XEXP (src, 0)));
  for (HOST_WIDE_INT off = 0; off < n; off += chunk)
    {
      HOST_WIDE_INT k = MIN (chunk, n - off);
      rtx d = adjust_address (dst, BLKmode, off);
      rtx s = adjust_address (src, BLKmode, off);
      set_mem_size (d, k);
      set_mem_size (s, k);
      emit_insn (gen_lms_cpymem (d, s, GEN_INT (k)));
    }
  return true;
}

/* ------------------------------------------------------------------ */
/* Costs.                                                              */
/* ------------------------------------------------------------------ */

static bool
lms_rtx_costs (rtx x, machine_mode mode, int outer_code, int,
	       int *total, bool speed)
{
  enum rtx_code code = GET_CODE (x);
  switch (code)
    {
    case CONST_INT:
    case CONST:
    case SYMBOL_REF:
    case LABEL_REF:
    case CONST_DOUBLE:
      *total = 0;
      return true;
    case MEM:
      *total = COSTS_N_INSNS (lms_direct_mem_p (x) ? 1 : 2);
      return true;
    case PLUS: case MINUS: case AND: case IOR: case XOR: case NEG: case NOT:
    case ASHIFT: case MULT: case DIV: case MOD:
      *total = COSTS_N_INSNS (GET_MODE_SIZE (mode) > 4 ? 4 : 1);
      return false;
    case ASHIFTRT: case LSHIFTRT:
      *total = COSTS_N_INSNS (CONST_INT_P (XEXP (x, 1)) ? 5 : 8);
      return false;
    case UDIV: case UMOD:
      *total = COSTS_N_INSNS (speed ? 30 : 4);
      return false;
    case ZERO_EXTEND:
      *total = COSTS_N_INSNS (1);
      return false;
    case SIGN_EXTEND:
      *total = COSTS_N_INSNS (3);
      return false;
    default:
      return false;
    }
}

static int
lms_address_cost (rtx x, machine_mode, addr_space_t, bool)
{
  if (GET_CODE (x) == PLUS)
    return 2;
  if (REG_P (x))
    return 1;
  return 0;
}

static int
lms_memory_move_cost (machine_mode, reg_class_t, bool)
{
  return 6;
}

/* ------------------------------------------------------------------ */
/* Target hook table.                                                  */
/* ------------------------------------------------------------------ */

#undef  TARGET_OPTION_OVERRIDE
#define TARGET_OPTION_OVERRIDE lms_option_override

#undef  TARGET_HARD_REGNO_NREGS
#define TARGET_HARD_REGNO_NREGS lms_hard_regno_nregs
#undef  TARGET_HARD_REGNO_MODE_OK
#define TARGET_HARD_REGNO_MODE_OK lms_hard_regno_mode_ok
#undef  TARGET_MODES_TIEABLE_P
#define TARGET_MODES_TIEABLE_P lms_modes_tieable_p
#undef  TARGET_C_MODE_FOR_FLOATING_TYPE
#define TARGET_C_MODE_FOR_FLOATING_TYPE lms_c_mode_for_floating_type

#undef  TARGET_CAN_ELIMINATE
#define TARGET_CAN_ELIMINATE lms_can_eliminate

#undef  TARGET_PROMOTE_FUNCTION_MODE
#define TARGET_PROMOTE_FUNCTION_MODE default_promote_function_mode_always_promote
#undef  TARGET_PROMOTE_PROTOTYPES
#define TARGET_PROMOTE_PROTOTYPES hook_bool_const_tree_true
#undef  TARGET_STRICT_ARGUMENT_NAMING
#define TARGET_STRICT_ARGUMENT_NAMING hook_bool_CUMULATIVE_ARGS_true
#undef  TARGET_FUNCTION_ARG
#define TARGET_FUNCTION_ARG lms_function_arg
#undef  TARGET_FUNCTION_ARG_ADVANCE
#define TARGET_FUNCTION_ARG_ADVANCE lms_function_arg_advance
#undef  TARGET_RETURN_IN_MEMORY
#define TARGET_RETURN_IN_MEMORY lms_return_in_memory
#undef  TARGET_MUST_PASS_IN_STACK
#define TARGET_MUST_PASS_IN_STACK must_pass_in_stack_var_size
#undef  TARGET_PASS_BY_REFERENCE
#define TARGET_PASS_BY_REFERENCE lms_pass_by_reference
#undef  TARGET_FUNCTION_VALUE
#define TARGET_FUNCTION_VALUE lms_function_value
#undef  TARGET_LIBCALL_VALUE
#define TARGET_LIBCALL_VALUE lms_libcall_value
#undef  TARGET_FUNCTION_VALUE_REGNO_P
#define TARGET_FUNCTION_VALUE_REGNO_P lms_function_value_regno_p
#undef  TARGET_STATIC_CHAIN
#define TARGET_STATIC_CHAIN lms_static_chain
#undef  TARGET_TRAMPOLINE_INIT
#define TARGET_TRAMPOLINE_INIT lms_trampoline_init

#undef  TARGET_LEGITIMATE_ADDRESS_P
#define TARGET_LEGITIMATE_ADDRESS_P lms_legitimate_address_p

#undef  TARGET_PRINT_OPERAND
#define TARGET_PRINT_OPERAND lms_print_operand
#undef  TARGET_PRINT_OPERAND_ADDRESS
#define TARGET_PRINT_OPERAND_ADDRESS lms_print_operand_address

#undef  TARGET_RTX_COSTS
#define TARGET_RTX_COSTS lms_rtx_costs
#undef  TARGET_ADDRESS_COST
#define TARGET_ADDRESS_COST lms_address_cost
#undef  TARGET_MEMORY_MOVE_COST
#define TARGET_MEMORY_MOVE_COST lms_memory_move_cost

#undef  TARGET_ASM_ALIGNED_HI_OP
#define TARGET_ASM_ALIGNED_HI_OP "\t.short\t"
#undef  TARGET_ASM_ALIGNED_SI_OP
#define TARGET_ASM_ALIGNED_SI_OP "\t.long\t"
#undef  TARGET_ASM_ALIGNED_DI_OP
#define TARGET_ASM_ALIGNED_DI_OP "\t.quad\t"
#undef  TARGET_ASM_UNALIGNED_HI_OP
#define TARGET_ASM_UNALIGNED_HI_OP "\t.2byte\t"
#undef  TARGET_ASM_UNALIGNED_SI_OP
#define TARGET_ASM_UNALIGNED_SI_OP "\t.4byte\t"
#undef  TARGET_ASM_UNALIGNED_DI_OP
#define TARGET_ASM_UNALIGNED_DI_OP "\t.8byte\t"

#undef  TARGET_CONSTANT_ALIGNMENT
#define TARGET_CONSTANT_ALIGNMENT constant_alignment_word_strings

struct gcc_target targetm = TARGET_INITIALIZER;

#include "gt-lms.h"
