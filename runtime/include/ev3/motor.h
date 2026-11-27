/* ev3/motor.h - output ports (motors).

   PORTS arguments are bit masks (OUT_A | OUT_B ...); PORT arguments are a
   single port number (MOTOR_A .. MOTOR_D).  Power / speed are -100..100.  */
#ifndef _EV3_MOTOR_H
#define _EV3_MOTOR_H

#include <lms.h>

#ifdef __cplusplus
extern "C" {
#endif
#define OUT_A   0x01
#define OUT_B   0x02
#define OUT_C   0x04
#define OUT_D   0x08
#define OUT_AB  (OUT_A | OUT_B)
#define OUT_BC  (OUT_B | OUT_C)
#define OUT_CD  (OUT_C | OUT_D)
#define OUT_AD  (OUT_A | OUT_D)
#define OUT_ALL 0x0F

#define MOTOR_A 0
#define MOTOR_B 1
#define MOTOR_C 2
#define MOTOR_D 3

#define MOTOR_LARGE  7
#define MOTOR_MEDIUM 8

#define MOTOR_FLOAT 0
#define MOTOR_BRAKE 1

LMS_INLINE void
motor_set_type (int port, int type)
{
  __asm__ volatile ("OUTPUT_SET_TYPE 0, %0, %1" :: "r" (port), "r" (type));
}

/* Reset the tacho counts used for step commands.  */
LMS_INLINE void
motor_reset (int ports)
{
  __asm__ volatile ("OUTPUT_RESET 0, %0" :: "r" (ports));
}

LMS_INLINE void
motor_stop (int ports, int brake)
{
  __asm__ volatile ("OUTPUT_STOP 0, %0, %1" :: "r" (ports), "r" (brake));
}

/* Set the power level (no speed regulation); takes effect with motor_start.  */
LMS_INLINE void
motor_power (int ports, int power)
{
  __asm__ volatile ("OUTPUT_POWER 0, %0, %1" :: "r" (ports), "r" (power));
}

/* Set the regulated speed; takes effect with motor_start.  */
LMS_INLINE void
motor_speed (int ports, int speed)
{
  __asm__ volatile ("OUTPUT_SPEED 0, %0, %1" :: "r" (ports), "r" (speed));
}

LMS_INLINE void
motor_start (int ports)
{
  __asm__ volatile ("OUTPUT_START 0, %0" :: "r" (ports));
}

/* Polarity: 1 forward, -1 backward, 0 toggle.  */
LMS_INLINE void
motor_polarity (int ports, int polarity)
{
  __asm__ volatile ("OUTPUT_POLARITY 0, %0, %1" :: "r" (ports), "r" (polarity));
}

/* Convenience: run at a regulated speed until stopped.  */
LMS_INLINE void
motor_on (int ports, int speed)
{
  motor_speed (ports, speed);
  motor_start (ports);
}

LMS_INLINE void
motor_off (int ports)
{
  motor_stop (ports, MOTOR_BRAKE);
}

/* Current speed (-100..100) and tacho count of one port.  */
LMS_INLINE void
motor_read (int port, int *speed, int *tacho)
{
  int s = 0, t;
  __asm__ volatile ("OUTPUT_READ 0, %2, %0, %1" : "+r" (s), "=r" (t) : "r" (port));
  if (speed)
    *speed = (signed char) s;
  if (tacho)
    *tacho = t;
}

/* Tacho count (degrees) of one port, as used for sensor readings.  */
LMS_INLINE int
motor_get_count (int port)
{
  int t;
  __asm__ volatile ("OUTPUT_GET_COUNT 0, %1, %0" : "=r" (t) : "r" (port));
  return t;
}

LMS_INLINE void
motor_clear_count (int ports)
{
  __asm__ volatile ("OUTPUT_CLR_COUNT 0, %0" :: "r" (ports));
}

/* Nonzero while a timed / stepped command is running on any of PORTS.  */
LMS_INLINE int
motor_busy (int ports)
{
  int b = 0;
  __asm__ volatile ("OUTPUT_TEST 0, %1, %0" : "+r" (b) : "r" (ports));
  return (unsigned char) b;
}

/* Block until the timed / stepped commands on PORTS have finished.  */
LMS_INLINE void
motor_wait (int ports)
{
  __asm__ volatile ("OUTPUT_READY 0, %0" :: "r" (ports) : "memory");
}

/* Ramp up over STEP1, run for STEP2, ramp down over STEP3 (tacho degrees).  */
LMS_INLINE void
motor_step_power (int ports, int power, int step1, int step2, int step3, int brake)
{
  __asm__ volatile ("OUTPUT_STEP_POWER 0, %0, %1, %2, %3, %4, %5"
		    :: "r" (ports), "r" (power), "r" (step1), "r" (step2),
		       "r" (step3), "r" (brake));
}

LMS_INLINE void
motor_time_power (int ports, int power, int ms1, int ms2, int ms3, int brake)
{
  __asm__ volatile ("OUTPUT_TIME_POWER 0, %0, %1, %2, %3, %4, %5"
		    :: "r" (ports), "r" (power), "r" (ms1), "r" (ms2),
		       "r" (ms3), "r" (brake));
}

LMS_INLINE void
motor_step_speed (int ports, int speed, int step1, int step2, int step3, int brake)
{
  __asm__ volatile ("OUTPUT_STEP_SPEED 0, %0, %1, %2, %3, %4, %5"
		    :: "r" (ports), "r" (speed), "r" (step1), "r" (step2),
		       "r" (step3), "r" (brake));
}

LMS_INLINE void
motor_time_speed (int ports, int speed, int ms1, int ms2, int ms3, int brake)
{
  __asm__ volatile ("OUTPUT_TIME_SPEED 0, %0, %1, %2, %3, %4, %5"
		    :: "r" (ports), "r" (speed), "r" (ms1), "r" (ms2),
		       "r" (ms3), "r" (brake));
}

/* Drive two motors synchronised.  TURN -200..200 (0 = straight,
   100 = one motor stopped, 200 = spin on the spot); STEP in tacho degrees
   (0 = forever).  */
LMS_INLINE void
motor_step_sync (int ports, int speed, int turn, int step, int brake)
{
  __asm__ volatile ("OUTPUT_STEP_SYNC 0, %0, %1, %2, %3, %4"
		    :: "r" (ports), "r" (speed), "r" (turn), "r" (step),
		       "r" (brake));
}

LMS_INLINE void
motor_time_sync (int ports, int speed, int turn, int ms, int brake)
{
  __asm__ volatile ("OUTPUT_TIME_SYNC 0, %0, %1, %2, %3, %4"
		    :: "r" (ports), "r" (speed), "r" (turn), "r" (ms),
		       "r" (brake));
}

#ifdef __cplusplus
}
#endif

#endif /* _EV3_MOTOR_H */
