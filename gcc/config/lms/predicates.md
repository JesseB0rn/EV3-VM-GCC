;; Predicate definitions for the LMS2012 VM.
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

(define_predicate "call_address_operand"
  (ior (match_code "symbol_ref,label_ref")
       (match_operand 0 "register_operand")))

(define_predicate "lms_float_comparison_operator"
  (match_code "eq,ne,lt,le,gt,ge,unordered,ordered,unlt,unle,ungt,unge,uneq,ltgt"))

(define_predicate "lms_ordered_float_comparison_operator"
  (match_code "eq,ne,lt,le,gt,ge"))

(define_predicate "lms_save_block_operation"
  (match_code "parallel")
{
  return lms_block_transfer_p (op, true);
})

(define_predicate "lms_restore_block_operation"
  (match_code "parallel")
{
  return lms_block_transfer_p (op, false);
})
