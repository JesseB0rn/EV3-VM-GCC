;; Constraint definitions for the LMS2012 VM.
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

;; Memory with a link time constant address: usable directly as a global
;; variable operand of any LMS instruction (e.g. in inline asm).
(define_memory_constraint "Q"
  "A memory operand with a constant address."
  (and (match_code "mem")
       (match_test "CONSTANT_P (XEXP (op, 0))")))

(define_constraint "Z"
  "The constant zero."
  (and (match_code "const_int")
       (match_test "ival == 0")))
