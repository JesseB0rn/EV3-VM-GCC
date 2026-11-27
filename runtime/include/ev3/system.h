/* ev3/system.h - battery, power management, misc.  */
#ifndef _EV3_SYSTEM_H
#define _EV3_SYSTEM_H

#include <lms.h>

#ifdef __cplusplus
extern "C" {
#endif
/* Battery voltage in volts.  */
LMS_INLINE float
battery_voltage (void)
{
  float v;
  __asm__ volatile ("UI_READ GET_VBATT, %0" : "=r" (v));
  return v;
}

/* Battery level in percent.  */
LMS_INLINE int
battery_level (void)
{
  int v = 0;
  __asm__ volatile ("UI_READ GET_LBATT, %0" : "+r" (v));
  return (signed char) v;
}

/* Reset the sleep timer; MINUTES is the new sleep time.  */
LMS_INLINE void
keep_alive (int minutes)
{
  __asm__ volatile ("KEEP_ALIVE %0" :: "r" (minutes));
}

/* Random number in [lo, hi] (16 bit range) from the firmware.  */
LMS_INLINE int
ev3_random (int lo, int hi)
{
  int v = 0;
  __asm__ volatile ("RANDOM %1, %2, %0" : "+r" (v) : "r" (lo), "r" (hi));
  return (short) v;
}

/* Set the speaker volume (0..100).  */
LMS_INLINE void
set_volume (int volume)
{
  __asm__ volatile ("INFO SET_VOLUME, %0" :: "r" (volume));
}

#ifdef __cplusplus
}
#endif

#endif /* _EV3_SYSTEM_H */
