/* Debug stub for EV3 Impactor (see <ev3/debug.h>).  */
#include <ev3/debug.h>

#define NOI __attribute__ ((no_instrument_function))

struct lms_debug_block __lms_debug = { LMS_DEBUG_MAGIC, 1 };

static int stepping;
static int entering;		/* halt comes from a function entry hook */

static inline NOI void
yield (void)
{
  __asm__ volatile ("SLEEP" ::: "memory");
}

static inline NOI unsigned
now_ms (void)
{
  unsigned t;
  __asm__ volatile ("TIMER_READ %0" : "=r" (t));
  return t;
}

NOI __attribute__ ((noinline)) void
__lms_dbg_halt (int reason, int arg)
{
  struct lms_debug_block *b = &__lms_debug;
  if (!b->host)
    return;
  if (!entering)
    b->func = 0;
  entering = 0;
  b->reason = reason;
  b->arg = arg;
  b->pc = (int) __builtin_return_address (0);
  b->resume = 0;
  b->request = 0;
  b->state = 1;
  while (!b->resume && b->host)
    yield ();
  stepping = b->resume == 2;
  b->state = 0;
}

NOI int
dbg_wait_host (int ms)
{
  unsigned start = now_ms ();
  while (!__lms_debug.host && now_ms () - start < (unsigned) ms)
    yield ();
  return __lms_debug.host;
}

static NOI __attribute__ ((constructor)) void
dbg_startup (void)
{
  /* A debugger that attaches with a pause request gets the program halted
     before main, so breakpoints can be set first.  */
  if (dbg_wait_host (1500) && __lms_debug.request)
    {
      LMS_DBG_SNAPSHOT ();
      __lms_dbg_halt (LMS_DBG_PAUSE, -1);	/* -1: at program start */
    }
}

/* -finstrument-functions hooks.  */
NOI void
__cyg_profile_func_enter (void *fn, void *site)
{
  struct lms_debug_block *b = &__lms_debug;
  if (!b->host)
    return;
  int reason = 0;
  if (b->request)
    reason = LMS_DBG_PAUSE;
  else if (stepping)
    reason = LMS_DBG_STEP;
  else
    for (int i = 0; i < 8; i++)
      if (b->bp[i] == (int) fn)
	{
	  reason = LMS_DBG_FUNCTION;
	  break;
	}
  if (reason)
    {
      LMS_DBG_SNAPSHOT ();
      b->func = (int) fn;
      entering = 1;
      __lms_dbg_halt (reason, (int) site);	/* arg = call site */
    }
}

NOI void
__cyg_profile_func_exit (void *fn, void *site)
{
  (void) fn;
  (void) site;
  if (__lms_debug.host && __lms_debug.request)
    {
      LMS_DBG_SNAPSHOT ();
      __lms_dbg_halt (LMS_DBG_PAUSE, 0);
    }
}

/* stdout copy (called by the C library for every terminal write).  */
NOI void
__lms_write_hook (const char *s, unsigned n)
{
  struct lms_debug_block *b = &__lms_debug;
  for (unsigned i = 0; i < n; i++)
    {
      unsigned next = (b->log_head + 1) & (LMS_DEBUG_LOG - 1);
      while (next == b->log_tail)
	{
	  if (!b->host)
	    return;		/* nobody is reading: drop */
	  yield ();
	}
      b->log[b->log_head] = s[i];
      b->log_head = next;
    }
}

/* Called by the C library when the program ends: give an attached
   debugger the chance to read the remaining output (the program's memory
   is gone once it stopped).  */
NOI void
__lms_dbg_exit (void)
{
  struct lms_debug_block *b = &__lms_debug;
  if (!b->host)
    return;
  b->resume = 0;
  b->state = 2;
  unsigned start = now_ms ();
  while (b->host && !b->resume && now_ms () - start < 2000u)
    yield ();
  b->state = 0;
}

/* abort() / failed assert() halts in the debugger.  */
NOI void
__lms_dbg_fault (int code)
{
  LMS_DBG_SNAPSHOT ();
  __lms_dbg_halt (LMS_DBG_ABORT, code);
}
