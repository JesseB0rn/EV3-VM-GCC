/* Drive a square with synchronised motors B+C, beeping at the corners.  */
#include <ev3.h>

int main(void)
{
  for (int side = 0; side < 4; side++)
    {
      motor_step_sync(OUT_BC, 40, 0, 720, MOTOR_BRAKE);   /* 2 wheel turns */
      motor_wait(OUT_BC);
      sound_tone(30, 880, 100);
      motor_step_sync(OUT_BC, 30, 200, 180, MOTOR_BRAKE); /* spin ~90 deg */
      motor_wait(OUT_BC);
    }
  return 0;
}
