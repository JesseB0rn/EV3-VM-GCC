/* Prototypes for the LMS2012 VM target.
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

extern void lms_expand_prologue (void);
extern void lms_expand_epilogue (void);
extern HOST_WIDE_INT lms_initial_elimination_offset (int, int);

#ifdef RTX_CODE
extern bool lms_direct_mem_p (rtx);
extern bool lms_block_transfer_p (rtx, bool);
extern const char *lms_output_block_transfer (rtx, bool);
extern const char *lms_output_move (rtx *, machine_mode);
extern const char *lms_output_extend (rtx *, machine_mode, bool);
extern const char *lms_output_cbranch (rtx *, machine_mode);
extern const char *lms_output_cstore (rtx *, machine_mode);
extern const char *lms_output_movcc (rtx *, machine_mode);
extern const char *lms_output_ashr (rtx *);
extern const char *lms_output_lshr (rtx *);
extern bool lms_expand_cpymem (rtx *);
extern rtx lms_return_addr_rtx (int, rtx);
#endif
