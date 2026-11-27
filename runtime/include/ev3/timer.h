/* ev3/timer.h - time keeping.  */
#ifndef _EV3_TIMER_H
#define _EV3_TIMER_H

#include <lms.h>

#ifdef __cplusplus
extern "C" {
#endif
/* Sleep for MS milliseconds (other VM threads keep running).  */
LMS_INLINE void
wait_ms (int ms)
{
  int timer;
  __asm__ volatile ("TIMER_WAIT %1, %0\n\tTIMER_READY %0"
		    : "=&r" (timer) : "r" (ms) : "memory");
}

/* Free running millisecond counter.  */
LMS_INLINE unsigned
timer_ms (void)
{
  unsigned t;
  __asm__ volatile ("TIMER_READ %0" : "=r" (t));
  return t;
}

/* Free running microsecond counter.  */
LMS_INLINE unsigned
timer_us (void)
{
  unsigned t;
  __asm__ volatile ("TIMER_READ_US %0" : "=r" (t));
  return t;
}

#ifdef __cplusplus
}
#endif

#endif /* _EV3_TIMER_H */
