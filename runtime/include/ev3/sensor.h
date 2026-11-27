/* ev3/sensor.h - input ports (sensors).

   PORT is 0..3 (IN_1 .. IN_4).  TYPE 0 keeps the current device type and
   MODE -1 keeps the current mode; reading with an explicit type / mode
   switches the sensor to that mode.  */
#ifndef _EV3_SENSOR_H
#define _EV3_SENSOR_H

#include <lms.h>

#ifdef __cplusplus
extern "C" {
#endif
#define IN_1 0
#define IN_2 1
#define IN_3 2
#define IN_4 3

/* Device types (see the firmware device type list).  */
#define SENSOR_NXT_TOUCH        1
#define SENSOR_NXT_LIGHT        2
#define SENSOR_NXT_SOUND        3
#define SENSOR_NXT_COLOR        4
#define SENSOR_NXT_ULTRASONIC   5
#define SENSOR_NXT_TEMPERATURE  6
#define SENSOR_LARGE_MOTOR      7
#define SENSOR_MEDIUM_MOTOR     8
#define SENSOR_EV3_TOUCH       16
#define SENSOR_EV3_COLOR       29
#define SENSOR_EV3_ULTRASONIC  30
#define SENSOR_EV3_GYRO        32
#define SENSOR_EV3_IR          33
#define SENSOR_ENERGY_METER    99

/* Modes.  */
#define TOUCH_MODE_TOUCH        0
#define TOUCH_MODE_BUMP         1
#define COLOR_MODE_REFLECTED    0
#define COLOR_MODE_AMBIENT      1
#define COLOR_MODE_COLOR        2
#define COLOR_MODE_REFLECTED_RAW 3
#define COLOR_MODE_RGB_RAW      4
#define US_MODE_CM              0
#define US_MODE_INCH            1
#define US_MODE_LISTEN          2
#define GYRO_MODE_ANGLE         0
#define GYRO_MODE_RATE          1
#define GYRO_MODE_RATE_ANGLE    3
#define IR_MODE_PROXIMITY       0
#define IR_MODE_SEEKER          1
#define IR_MODE_REMOTE          2

/* Colours reported by COLOR_MODE_COLOR.  */
#define COLOR_NONE   0
#define COLOR_BLACK  1
#define COLOR_BLUE   2
#define COLOR_GREEN  3
#define COLOR_YELLOW 4
#define COLOR_RED    5
#define COLOR_WHITE  6
#define COLOR_BROWN  7

/* Reading in percent (0..100).  */
LMS_INLINE int
sensor_read_pct_mode (int port, int type, int mode)
{
  int v = 0;
  __asm__ volatile ("INPUT_READ 0, %1, %2, %3, %0"
		    : "+r" (v) : "r" (port), "r" (type), "r" (mode));
  return (signed char) v;
}

/* Reading in SI units.  */
LMS_INLINE float
sensor_read_si_mode (int port, int type, int mode)
{
  float v;
  __asm__ volatile ("INPUT_READSI 0, %1, %2, %3, %0"
		    : "=r" (v) : "r" (port), "r" (type), "r" (mode));
  return v;
}

LMS_INLINE int
sensor_read_pct (int port)
{
  return sensor_read_pct_mode (port, 0, -1);
}

LMS_INLINE float
sensor_read_si (int port)
{
  return sensor_read_si_mode (port, 0, -1);
}

/* Detected device type and mode of a port.  */
LMS_INLINE void
sensor_typemode (int port, int *type, int *mode)
{
  int t = 0, m = 0;
  __asm__ volatile ("INPUT_DEVICE GET_TYPEMODE, 0, %2, %0, %1"
		    : "+r" (t), "+r" (m) : "r" (port));
  if (type)
    *type = (signed char) t;
  if (mode)
    *mode = (signed char) m;
}

/* Nonzero while the device is changing type or mode.  */
LMS_INLINE int
sensor_busy (int port)
{
  int b = 0;
  __asm__ volatile ("INPUT_TEST 0, %1, %0" : "+r" (b) : "r" (port));
  return (unsigned char) b;
}

/* Block until the device delivers valid data.  */
LMS_INLINE void
sensor_wait_ready (int port)
{
  __asm__ volatile ("INPUT_READY 0, %0" :: "r" (port) : "memory");
}

/* Reset all sensors (e.g. the gyro angle).  */
LMS_INLINE void
sensor_clear_all (void)
{
  __asm__ volatile ("INPUT_DEVICE CLR_ALL, 0" ::: "memory");
}

/* --- Convenience functions for the standard EV3 sensors --- */

LMS_INLINE int
touch_pressed (int port)
{
  return sensor_read_si_mode (port, SENSOR_EV3_TOUCH, TOUCH_MODE_TOUCH) > 0.5f;
}

LMS_INLINE int
color_reflected (int port)
{
  return sensor_read_pct_mode (port, SENSOR_EV3_COLOR, COLOR_MODE_REFLECTED);
}

LMS_INLINE int
color_ambient (int port)
{
  return sensor_read_pct_mode (port, SENSOR_EV3_COLOR, COLOR_MODE_AMBIENT);
}

LMS_INLINE int
color_color (int port)
{
  return (int) sensor_read_si_mode (port, SENSOR_EV3_COLOR, COLOR_MODE_COLOR);
}

LMS_INLINE float
ultrasonic_cm (int port)
{
  return sensor_read_si_mode (port, SENSOR_EV3_ULTRASONIC, US_MODE_CM);
}

LMS_INLINE float
gyro_angle (int port)
{
  return sensor_read_si_mode (port, SENSOR_EV3_GYRO, GYRO_MODE_ANGLE);
}

LMS_INLINE float
gyro_rate (int port)
{
  return sensor_read_si_mode (port, SENSOR_EV3_GYRO, GYRO_MODE_RATE);
}

LMS_INLINE int
ir_proximity (int port)
{
  return sensor_read_pct_mode (port, SENSOR_EV3_IR, IR_MODE_PROXIMITY);
}

/* Large / medium motor connected to an input port: rotation in degrees.  */
LMS_INLINE float
motor_sensor_degrees (int port)
{
  return sensor_read_si_mode (port, 0, 0);
}

#ifdef __cplusplus
}
#endif

#endif /* _EV3_SENSOR_H */
