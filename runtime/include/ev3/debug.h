/* ev3/debug.h - cooperative debug stub for the EV3 Impactor debugger.

   The VM cannot be stopped remotely, so the program cooperates: it keeps a
   debug block (__lms_debug) in its globals which Impactor reads and writes
   with MEMORY_READ / MEMORY_WRITE direct commands (or directly in the
   simulator).  While a debugger is attached:

     dbg_break(id)          halts until the debugger continues
     -finstrument-functions every function entry checks for function
                            breakpoints, single step and pause requests
     stdout / printf        is copied into a ring buffer shown by
                            "impactor console" / the debugger

   Without an attached debugger all of this is a no-op, so debug builds
   also run stand-alone (they wait up to 1.5 s at start for a debugger).
   Link with -u __lms_debug (the project template does this for DEBUG=1).  */
#ifndef _EV3_DEBUG_H
#define _EV3_DEBUG_H

#ifdef __cplusplus
extern "C" {
#endif
#define LMS_DEBUG_MAGIC 0x43504d49u	/* "IMPC" */
#define LMS_DEBUG_LOG   1024

struct lms_debug_block
{
  unsigned magic;		/*   0 */
  unsigned version;		/*   4 */
  volatile int request;		/*   8 host: 1 = pause at the next check */
  volatile int state;		/*  12 0 running, 1 halted, 2 exiting */
  volatile int resume;		/*  16 host: 1 continue, 2 step */
  int reason;			/*  20 see LMS_DBG_* */
  int pc;			/*  24 code address of the halt */
  int func;			/*  28 function being entered */
  int arg;			/*  32 dbg_break argument / call site */
  volatile int host;		/*  36 nonzero while a debugger is attached */
  int bp[8];			/*  40 function entry breakpoints */
  volatile unsigned log_head;	/*  72 written by the program */
  volatile unsigned log_tail;	/*  76 written by the debugger */
  int regs[44];			/*  80 locals 0..175 ($r0..$k8000) at the halt */
  char log[LMS_DEBUG_LOG];	/* 256 stdout ring buffer */
};

#define LMS_DBG_BREAK    1
#define LMS_DBG_PAUSE    2
#define LMS_DBG_FUNCTION 3
#define LMS_DBG_STEP     4
#define LMS_DBG_ABORT    5

extern struct lms_debug_block __lms_debug;
void __lms_dbg_halt (int reason, int arg) __attribute__ ((no_instrument_function));

/* Snapshot all registers into the debug block (one MEMORY_WRITE).  */
#define LMS_DBG_SNAPSHOT() \
  __asm__ volatile ("MEMORY_WRITE __lms_slot, 0, __lms_debug+80, 176, $r0" ::: "memory")

/* Halt here if a debugger is attached.  */
#define dbg_break(id)					\
  do							\
    {							\
      LMS_DBG_SNAPSHOT ();				\
      __lms_dbg_halt (LMS_DBG_BREAK, (id));		\
    }							\
  while (0)

/* Nonzero while a debugger is attached.  */
static inline __attribute__ ((no_instrument_function)) int
dbg_attached (void)
{
  return __lms_debug.host;
}

/* Wait up to MS milliseconds for a debugger to attach.  */
int dbg_wait_host (int ms) __attribute__ ((no_instrument_function));

#ifdef __cplusplus
}
#endif

#endif /* _EV3_DEBUG_H */
