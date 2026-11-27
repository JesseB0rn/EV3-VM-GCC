;; Machine description for the LMS2012 virtual machine (LEGO MINDSTORMS EV3).
;; Copyright (C) 2026 Free Software Foundation, Inc.
;;
;; This file is part of GCC.
;;
;; GCC is free software; you can redistribute it and/or modify it
;; under the terms of the GNU General Public License as published
;; by the Free Software Foundation; either version 3, or (at your
;; option) any later version.
;;
;; GCC is distributed in the hope that it will be useful, but WITHOUT
;; ANY WARRANTY; without even the implied warranty of MERCHANTABILITY
;; or FITNESS FOR A PARTICULAR PURPOSE.  See the GNU General Public
;; License for more details.
;;
;; You should have received a copy of the GNU General Public License
;; along with GCC; see the file COPYING3.  If not see
;; <http://www.gnu.org/licenses/>.

;; The output templates use the LMS assembler syntax of tools/lmstools:
;; LMS opcode names (ADD32, MOVE32_32, JR_LT32, ...) with operands
;; $reg (local variable), @addr (global variable) and constants, plus the
;; macros call/callr/ret/jmpr/ldN/stN.  $t0..$t3 are reserved temporaries
;; and $kmin holds 0x80000000; none of them are visible to the allocator.

(define_constants
  [(LMS_FP 32)
   (LMS_LR 33)
   (LMS_SP 34)])

(define_c_enum "unspecv" [
  UNSPECV_BLOCKAGE
])

(include "predicates.md")
(include "constraints.md")

(define_insn "nop"
  [(const_int 0)]
  ""
  "NOP")

(define_insn "blockage"
  [(unspec_volatile [(const_int 0)] UNSPECV_BLOCKAGE)]
  ""
  "")

;; -------------------------------------------------------------------------
;; Moves
;; -------------------------------------------------------------------------

(define_mode_iterator MOV [QI HI SI SF])

(define_expand "mov<mode>"
  [(set (match_operand:MOV 0 "nonimmediate_operand" "")
	(match_operand:MOV 1 "general_operand" ""))]
  ""
{
  if (MEM_P (operands[0]) && !REG_P (operands[1])
      && !(CONSTANT_P (operands[1]) || CONST_DOUBLE_P (operands[1])))
    operands[1] = force_reg (<MODE>mode, operands[1]);
})

(define_insn "*mov<mode>"
  [(set (match_operand:MOV 0 "nonimmediate_operand" "=r,r,m")
	(match_operand:MOV 1 "general_operand"      "riF,m,riF"))]
  "!(MEM_P (operands[0]) && MEM_P (operands[1]))"
  "* return lms_output_move (operands, <MODE>mode);")

;; -------------------------------------------------------------------------
;; Integer arithmetic (all done in 32 bits)
;; -------------------------------------------------------------------------

(define_insn "addsi3"
  [(set (match_operand:SI 0 "register_operand" "=r")
	(plus:SI (match_operand:SI 1 "register_operand" "%r")
		 (match_operand:SI 2 "nonmemory_operand" "ri")))]
  ""
  "ADD32\t%1, %2, %0")

(define_insn "subsi3"
  [(set (match_operand:SI 0 "register_operand" "=r")
	(minus:SI (match_operand:SI 1 "nonmemory_operand" "ri")
		  (match_operand:SI 2 "nonmemory_operand" "ri")))]
  ""
  "SUB32\t%1, %2, %0")

(define_insn "mulsi3"
  [(set (match_operand:SI 0 "register_operand" "=r")
	(mult:SI (match_operand:SI 1 "register_operand" "%r")
		 (match_operand:SI 2 "nonmemory_operand" "ri")))]
  ""
  "MUL32\t%1, %2, %0")

(define_insn "divsi3"
  [(set (match_operand:SI 0 "register_operand" "=r")
	(div:SI (match_operand:SI 1 "nonmemory_operand" "ri")
		(match_operand:SI 2 "nonmemory_operand" "ri")))]
  ""
  "DIV32\t%1, %2, %0")

(define_insn "modsi3"
  [(set (match_operand:SI 0 "register_operand" "=r")
	(mod:SI (match_operand:SI 1 "nonmemory_operand" "ri")
		(match_operand:SI 2 "nonmemory_operand" "ri")))]
  ""
  "MATH\tMOD32, %1, %2, %0")

(define_insn "andsi3"
  [(set (match_operand:SI 0 "register_operand" "=r")
	(and:SI (match_operand:SI 1 "register_operand" "%r")
		(match_operand:SI 2 "nonmemory_operand" "ri")))]
  ""
  "AND32\t%1, %2, %0")

(define_insn "iorsi3"
  [(set (match_operand:SI 0 "register_operand" "=r")
	(ior:SI (match_operand:SI 1 "register_operand" "%r")
		(match_operand:SI 2 "nonmemory_operand" "ri")))]
  ""
  "OR32\t%1, %2, %0")

(define_insn "xorsi3"
  [(set (match_operand:SI 0 "register_operand" "=r")
	(xor:SI (match_operand:SI 1 "register_operand" "%r")
		(match_operand:SI 2 "nonmemory_operand" "ri")))]
  ""
  "XOR32\t%1, %2, %0")

(define_insn "negsi2"
  [(set (match_operand:SI 0 "register_operand" "=r")
	(neg:SI (match_operand:SI 1 "register_operand" "r")))]
  ""
  "SUB32\t0, %1, %0")

(define_insn "one_cmplsi2"
  [(set (match_operand:SI 0 "register_operand" "=r")
	(not:SI (match_operand:SI 1 "register_operand" "r")))]
  ""
  "XOR32\t%1, -1, %0")

(define_insn "abssi2"
  [(set (match_operand:SI 0 "register_operand" "=r")
	(abs:SI (match_operand:SI 1 "register_operand" "r")))]
  ""
  "CP_LT32\t%1, 0, $t3\;SUB32\t0, %1, $t2\;SELECT32\t$t3, $t2, %1, %0")

(define_insn "smaxsi3"
  [(set (match_operand:SI 0 "register_operand" "=r")
	(smax:SI (match_operand:SI 1 "register_operand" "%r")
		 (match_operand:SI 2 "nonmemory_operand" "ri")))]
  ""
  "CP_GT32\t%1, %2, $t3\;SELECT32\t$t3, %1, %2, %0")

(define_insn "sminsi3"
  [(set (match_operand:SI 0 "register_operand" "=r")
	(smin:SI (match_operand:SI 1 "register_operand" "%r")
		 (match_operand:SI 2 "nonmemory_operand" "ri")))]
  ""
  "CP_LT32\t%1, %2, $t3\;SELECT32\t$t3, %1, %2, %0")

;; Shifts.  There is only a left shift opcode; right shifts by a constant
;; are synthesised with a division, variable right shifts call libgcc.

(define_insn "ashlsi3"
  [(set (match_operand:SI 0 "register_operand" "=r")
	(ashift:SI (match_operand:SI 1 "nonmemory_operand" "ri")
		   (match_operand:SI 2 "nonmemory_operand" "ri")))]
  ""
  "RL32\t%1, %2, %0")

(define_expand "ashrsi3"
  [(set (match_operand:SI 0 "register_operand" "")
	(ashiftrt:SI (match_operand:SI 1 "register_operand" "")
		     (match_operand:SI 2 "nonmemory_operand" "")))]
  ""
{
  if (!CONST_INT_P (operands[2]))
    FAIL;
})

(define_insn "*ashrsi3_const"
  [(set (match_operand:SI 0 "register_operand" "=r")
	(ashiftrt:SI (match_operand:SI 1 "register_operand" "r")
		     (match_operand:SI 2 "const_int_operand" "n")))]
  ""
  "* return lms_output_ashr (operands);")

(define_expand "lshrsi3"
  [(set (match_operand:SI 0 "register_operand" "")
	(lshiftrt:SI (match_operand:SI 1 "register_operand" "")
		     (match_operand:SI 2 "nonmemory_operand" "")))]
  ""
{
  if (!CONST_INT_P (operands[2]))
    FAIL;
})

(define_insn "*lshrsi3_const"
  [(set (match_operand:SI 0 "register_operand" "=r")
	(lshiftrt:SI (match_operand:SI 1 "register_operand" "r")
		     (match_operand:SI 2 "const_int_operand" "n")))]
  ""
  "* return lms_output_lshr (operands);")

;; -------------------------------------------------------------------------
;; Extensions.  Values narrower than a word are kept in registers with
;; undefined upper bits.  The VM's MOVE8_32 / MOVE16_32 conversions treat
;; -128 / -32768 as NaN, so sign extension is done arithmetically.
;; -------------------------------------------------------------------------

(define_mode_iterator SHORT [QI HI])

(define_insn "zero_extend<mode>si2"
  [(set (match_operand:SI 0 "register_operand" "=r,r")
	(zero_extend:SI (match_operand:SHORT 1 "nonimmediate_operand" "r,m")))]
  ""
  "* return lms_output_extend (operands, <MODE>mode, false);")

(define_insn "extend<mode>si2"
  [(set (match_operand:SI 0 "register_operand" "=r,r")
	(sign_extend:SI (match_operand:SHORT 1 "nonimmediate_operand" "r,m")))]
  ""
  "* return lms_output_extend (operands, <MODE>mode, true);")

;; -------------------------------------------------------------------------
;; Floating point (IEEE single precision, DATAF)
;; -------------------------------------------------------------------------

(define_insn "addsf3"
  [(set (match_operand:SF 0 "register_operand" "=r")
	(plus:SF (match_operand:SF 1 "register_operand" "%r")
		 (match_operand:SF 2 "nonmemory_operand" "rF")))]
  ""
  "ADDF\t%1, %2, %0")

(define_insn "subsf3"
  [(set (match_operand:SF 0 "register_operand" "=r")
	(minus:SF (match_operand:SF 1 "nonmemory_operand" "rF")
		  (match_operand:SF 2 "nonmemory_operand" "rF")))]
  ""
  "SUBF\t%1, %2, %0")

(define_insn "mulsf3"
  [(set (match_operand:SF 0 "register_operand" "=r")
	(mult:SF (match_operand:SF 1 "register_operand" "%r")
		 (match_operand:SF 2 "nonmemory_operand" "rF")))]
  ""
  "MULF\t%1, %2, %0")

(define_insn "divsf3"
  [(set (match_operand:SF 0 "register_operand" "=r")
	(div:SF (match_operand:SF 1 "nonmemory_operand" "rF")
		(match_operand:SF 2 "nonmemory_operand" "rF")))]
  ""
  "DIVF\t%1, %2, %0")

(define_insn "negsf2"
  [(set (match_operand:SF 0 "register_operand" "=r")
	(neg:SF (match_operand:SF 1 "register_operand" "r")))]
  ""
  "XOR32\t%1, -2147483648, %0")

(define_insn "abssf2"
  [(set (match_operand:SF 0 "register_operand" "=r")
	(abs:SF (match_operand:SF 1 "register_operand" "r")))]
  ""
  "AND32\t%1, 2147483647, %0")

(define_insn "sqrtsf2"
  [(set (match_operand:SF 0 "register_operand" "=r")
	(sqrt:SF (match_operand:SF 1 "register_operand" "r")))]
  ""
  "MATH\tSQRT, %1, %0")

;; MOVE32_F maps 0x80000000 (DATA32 NaN) to NaN; fix that case up.
(define_insn "floatsisf2"
  [(set (match_operand:SF 0 "register_operand" "=r")
	(float:SF (match_operand:SI 1 "register_operand" "r")))]
  ""
  "CP_EQ32\t%1, $kmin, $t3\;MOVE32_F\t%1, %0\;SELECT32\t$t3, -822083584, %0, %0")

(define_insn "fix_truncsfsi2"
  [(set (match_operand:SI 0 "register_operand" "=r")
	(fix:SI (match_operand:SF 1 "register_operand" "r")))]
  ""
  "MOVEF_32\t%1, %0")

;; -------------------------------------------------------------------------
;; Comparisons and branches
;; -------------------------------------------------------------------------

(define_insn "cbranchsi4"
  [(set (pc)
	(if_then_else (match_operator 0 "comparison_operator"
			[(match_operand:SI 1 "register_operand" "r")
			 (match_operand:SI 2 "nonmemory_operand" "ri")])
		      (label_ref (match_operand 3 "" ""))
		      (pc)))]
  ""
  "* return lms_output_cbranch (operands, SImode);")

(define_insn "cbranchsf4"
  [(set (pc)
	(if_then_else (match_operator 0 "lms_float_comparison_operator"
			[(match_operand:SF 1 "register_operand" "r")
			 (match_operand:SF 2 "nonmemory_operand" "rF")])
		      (label_ref (match_operand 3 "" ""))
		      (pc)))]
  ""
  "* return lms_output_cbranch (operands, SFmode);")

(define_insn "cstoresi4"
  [(set (match_operand:SI 0 "register_operand" "=r")
	(match_operator:SI 1 "comparison_operator"
	  [(match_operand:SI 2 "register_operand" "r")
	   (match_operand:SI 3 "nonmemory_operand" "ri")]))]
  ""
  "* return lms_output_cstore (operands, SImode);")

(define_insn "cstoresf4"
  [(set (match_operand:SI 0 "register_operand" "=r")
	(match_operator:SI 1 "lms_ordered_float_comparison_operator"
	  [(match_operand:SF 2 "register_operand" "r")
	   (match_operand:SF 3 "nonmemory_operand" "rF")]))]
  ""
  "* return lms_output_cstore (operands, SFmode);")

(define_expand "movsicc"
  [(set (match_operand:SI 0 "register_operand" "")
	(if_then_else:SI (match_operand 1 "comparison_operator" "")
			 (match_operand:SI 2 "nonmemory_operand" "")
			 (match_operand:SI 3 "nonmemory_operand" "")))]
  ""
{
  rtx cmp = operands[1];
  rtx a = XEXP (cmp, 0), b = XEXP (cmp, 1);
  if (GET_MODE (a) != SImode)
    FAIL;
  if (!register_operand (a, SImode))
    a = force_reg (SImode, a);
  if (!nonmemory_operand (b, SImode))
    b = force_reg (SImode, b);
  emit_insn (gen_rtx_SET (operands[0],
	       gen_rtx_IF_THEN_ELSE (SImode,
		 gen_rtx_fmt_ee (GET_CODE (cmp), VOIDmode, a, b),
		 operands[2], operands[3])));
  DONE;
})

(define_insn "*movsicc_insn"
  [(set (match_operand:SI 0 "register_operand" "=r")
	(if_then_else:SI (match_operator 1 "comparison_operator"
			   [(match_operand:SI 2 "register_operand" "r")
			    (match_operand:SI 3 "nonmemory_operand" "ri")])
			 (match_operand:SI 4 "nonmemory_operand" "ri")
			 (match_operand:SI 5 "nonmemory_operand" "ri")))]
  ""
  "* return lms_output_movcc (operands, SImode);")

(define_insn "jump"
  [(set (pc) (label_ref (match_operand 0 "" "")))]
  ""
  "JR\t%l0")

(define_insn "indirect_jump"
  [(set (pc) (match_operand:SI 0 "register_operand" "r"))]
  ""
  "jmpr\t%0")

(define_insn "tablejump"
  [(set (pc) (match_operand:SI 0 "register_operand" "r"))
   (use (label_ref (match_operand 1 "" "")))]
  ""
  "jmpr\t%0")

;; -------------------------------------------------------------------------
;; Calls
;; -------------------------------------------------------------------------

(define_expand "call"
  [(parallel [(call (match_operand:QI 0 "memory_operand" "")
		    (match_operand 1 "general_operand" ""))
	      (clobber (reg:SI LMS_LR))])]
  ""
{
  rtx addr = XEXP (operands[0], 0);
  if (!call_address_operand (addr, Pmode))
    operands[0] = gen_rtx_MEM (QImode, force_reg (Pmode, addr));
})

(define_insn "*call"
  [(call (mem:QI (match_operand:SI 0 "call_address_operand" "i,r"))
	 (match_operand 1 "" ""))
   (clobber (reg:SI LMS_LR))]
  ""
  "@
   call\t%0
   callr\t%0")

(define_expand "call_value"
  [(parallel [(set (match_operand 0 "" "")
		   (call (match_operand:QI 1 "memory_operand" "")
			 (match_operand 2 "general_operand" "")))
	      (clobber (reg:SI LMS_LR))])]
  ""
{
  rtx addr = XEXP (operands[1], 0);
  if (!call_address_operand (addr, Pmode))
    operands[1] = gen_rtx_MEM (QImode, force_reg (Pmode, addr));
})

(define_insn "*call_value"
  [(set (match_operand 0 "register_operand" "=r,r")
	(call (mem:QI (match_operand:SI 1 "call_address_operand" "i,r"))
	      (match_operand 2 "" "")))
   (clobber (reg:SI LMS_LR))]
  ""
  "@
   call\t%1
   callr\t%1")

;; -------------------------------------------------------------------------
;; Prologue / epilogue
;; -------------------------------------------------------------------------

(define_expand "prologue"
  [(const_int 0)]
  ""
{
  lms_expand_prologue ();
  DONE;
})

(define_expand "epilogue"
  [(return)]
  ""
{
  lms_expand_epilogue ();
  DONE;
})

(define_insn "lms_return"
  [(return)
   (use (reg:SI LMS_LR))]
  ""
  "ret")

;; Save / restore a block of consecutive registers with one
;; MEMORY_WRITE / MEMORY_READ (registers r16..r31, $fp, $lr have
;; consecutive local variable offsets).
(define_insn "*lms_save_block"
  [(match_parallel 0 "lms_save_block_operation"
     [(set (match_operand:SI 1 "memory_operand" "=m")
	   (match_operand:SI 2 "register_operand" "r"))])]
  ""
  "* return lms_output_block_transfer (operands[0], true);")

(define_insn "*lms_restore_block"
  [(match_parallel 0 "lms_restore_block_operation"
     [(set (match_operand:SI 1 "register_operand" "=r")
	   (match_operand:SI 2 "memory_operand" "m"))])]
  ""
  "* return lms_output_block_transfer (operands[0], false);")

;; -------------------------------------------------------------------------
;; Block moves through the 256 byte scratch buffer
;; -------------------------------------------------------------------------

(define_expand "cpymemsi"
  [(use (match_operand:BLK 0 "memory_operand" ""))
   (use (match_operand:BLK 1 "memory_operand" ""))
   (use (match_operand:SI 2 "general_operand" ""))
   (use (match_operand:SI 3 "const_int_operand" ""))]
  ""
{
  if (lms_expand_cpymem (operands))
    DONE;
  FAIL;
})

(define_insn "lms_cpymem"
  [(set (match_operand:BLK 0 "memory_operand" "=m")
	(match_operand:BLK 1 "memory_operand" "m"))
   (use (match_operand:SI 2 "const_int_operand" "n"))]
  ""
  "ld%2\t$scr, %A1\;st%2\t$scr, %A0")
