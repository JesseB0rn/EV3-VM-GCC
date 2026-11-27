/* ev3/button.h - brick buttons and the button LEDs.  */
#ifndef _EV3_BUTTON_H
#define _EV3_BUTTON_H

#include <lms.h>

#ifdef __cplusplus
extern "C" {
#endif
#define BUTTON_NONE  0
#define BUTTON_UP    1
#define BUTTON_ENTER 2
#define BUTTON_DOWN  3
#define BUTTON_RIGHT 4
#define BUTTON_LEFT  5
#define BUTTON_BACK  6
#define BUTTON_ANY   7

#define LED_OFF          0
#define LED_GREEN        1
#define LED_RED          2
#define LED_ORANGE       3
#define LED_GREEN_FLASH  4
#define LED_RED_FLASH    5
#define LED_ORANGE_FLASH 6
#define LED_GREEN_PULSE  7
#define LED_RED_PULSE    8
#define LED_ORANGE_PULSE 9

/* Nonzero while BUTTON is held down.  */
LMS_INLINE int
button_pressed (int button)
{
  int s = 0;
  __asm__ volatile ("UI_BUTTON PRESSED, %1, %0" : "+r" (s) : "r" (button));
  return (unsigned char) s;
}

/* Nonzero if BUTTON was pressed and released since the last check.  */
LMS_INLINE int
button_short_press (int button)
{
  int s = 0;
  __asm__ volatile ("UI_BUTTON SHORTPRESS, %1, %0" : "+r" (s) : "r" (button));
  return (unsigned char) s;
}

LMS_INLINE int
button_long_press (int button)
{
  int s = 0;
  __asm__ volatile ("UI_BUTTON LONGPRESS, %1, %0" : "+r" (s) : "r" (button));
  return (unsigned char) s;
}

/* Block until any button is pressed.  */
LMS_INLINE void
button_wait_press (void)
{
  __asm__ volatile ("UI_BUTTON WAIT_FOR_PRESS" ::: "memory");
}

/* Forget all previous button events.  */
LMS_INLINE void
button_flush (void)
{
  __asm__ volatile ("UI_BUTTON FLUSH");
}

/* Disable / enable the firmware's handling of the back button.  */
LMS_INLINE void
button_set_back_block (int block)
{
  __asm__ volatile ("UI_BUTTON SET_BACK_BLOCK, %0" :: "r" (block));
}

LMS_INLINE void
led_set (int pattern)
{
  __asm__ volatile ("UI_WRITE LED, %0" :: "r" (pattern));
}

#ifdef __cplusplus
}
#endif

#endif /* _EV3_BUTTON_H */
