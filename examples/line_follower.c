/* Proportional line follower: colour sensor on port 3, motors on B and C.
   Press ENTER to stop.  */
#include <ev3.h>

#define TARGET 50      /* reflected light at the line edge (percent) */
#define BASE   30      /* base speed */
#define KP     1.2f

int main(void)
{
  int left = OUT_B, right = OUT_C;
  while (!button_pressed(BUTTON_ENTER))
    {
      int light = color_reflected(IN_3);
      int turn = (int)(KP * (light - TARGET));
      motor_on(left, BASE + turn);
      motor_on(right, BASE - turn);
      lcd_clear();
      lcd_printf(0, 0, "light %3d turn %4d", light, turn);
      lcd_update();
      wait_ms(10);
    }
  motor_off(left | right);
  return 0;
}
