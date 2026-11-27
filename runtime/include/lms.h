/* lms.h - low level access to the LMS2012 virtual machine.

   Code compiled by lms-elf-gcc runs as byte code of the EV3 VM.  Any VM
   instruction can be emitted with inline assembly; operands print as

       "r" operand     $rN    a 4 byte VM local variable (register)
       "i" operand     123    a constant
       "Q" operand     @addr  a global variable at a constant address

   Reserved names usable in templates:

       $scr    256 byte scratch buffer in the locals (strings for the firmware)
       $t0-$t3 temporaries (clobbered by many compiler generated sequences)
       __lms_slot  program slot the image runs in (linker constant)

   Firmware calls take DATA8/DATA16 parameters from the low bytes of a
   register, and write DATA8/DATA16 results only into the low bytes, so
   results must be zero-initialised ("+r") and narrowed in C.  */

#ifndef _LMS_H
#define _LMS_H

#ifdef __cplusplus
extern "C" {
#endif
#define LMS_SCRATCH_SIZE 256

/* Template fragment: copy the C string at operand OP (a register holding a
   global address) into $scr, guaranteeing zero termination.  */
#define LMS_STRING_TO_SCRATCH(op) \
  "MEMORY_READ __lms_slot, 0, " op ", 255, $scr\n\tMOVE8_8 0, $scr+255\n\t"

/* Template fragment: copy N bytes of $scr to the C buffer at operand OP.  */
#define LMS_SCRATCH_TO_MEMORY(op, n) \
  "\n\tMEMORY_WRITE __lms_slot, 0, " op ", " n ", $scr"

#define LMS_INLINE static inline __attribute__ ((always_inline, no_instrument_function))

/* Stop the program (all VM threads of the image).  */
LMS_INLINE __attribute__ ((noreturn)) void
lms_halt (void)
{
  __asm__ volatile ("JR __lms_exit");
  __builtin_unreachable ();
}

/* Yield the rest of the VM time slice.  */
LMS_INLINE void
lms_yield (void)
{
  __asm__ volatile ("SLEEP");
}

/* Debug output to the brick's terminal (stdout of the VM process).  */
LMS_INLINE void
lms_print_int (int v)
{
  __asm__ volatile ("UI_WRITE VALUE32, %0" :: "r" (v));
}

#ifdef __cplusplus
}
#endif

#endif /* _LMS_H */
