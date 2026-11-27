/* Parallel tasks demo: motor on port A, colour sensor on port 1.

     blink task   flashes the button LED
     drive task   reads the reflected light and runs motor A at
                  (reflection - 50) % speed
     beep task    beeps whenever the reflection rises above 70 %
     main         shows everything on the display; ENTER quits

   Build: lms-elf-gcc -O2 tasks.c -o tasks.rbf   (task slots are added
   automatically; -mtasks=N / -mtask-stack=SIZE to tune).  */

#include <ev3.h>
#include <ev3/task.h>
#include <stdio.h>

#ifndef DEMO_SECONDS
#define DEMO_SECONDS 0              /* 0: run until ENTER */
#endif

static volatile int reflection;     /* written by drive, read by the others */
static volatile int speed;
static volatile int beeps;
static volatile int blinks;

static void blink(void *arg)
{
  (void) arg;
  for (;;)
    {
      led_set(LED_GREEN);
      wait_ms(250);
      led_set(LED_OFF);
      wait_ms(250);
      blinks++;
    }
}

static void drive(void *arg)
{
  (void) arg;
  for (;;)
    {
      reflection = color_reflected(IN_1);
      int s = reflection - 50;
      if (s > 40)
        s = 40;
      if (s < -40)
        s = -40;
      speed = s;
      motor_on(OUT_A, s);
      wait_ms(50);
    }
}

static void beep(void *arg)
{
  (void) arg;
  int above = 0;
  for (;;)
    {
      int now = reflection > 70;
      if (now && !above)
        {
          sound_tone(20, 1320, 80);
          beeps++;
        }
      above = now;
      wait_ms(20);
    }
}

int main(void)
{
  task_t tasks[3] = {
    task_start(blink, 0),
    task_start(drive, 0),
    task_start(beep, 0),
  };
  printf("started tasks %d %d %d (%d slots)\n", tasks[0], tasks[1], tasks[2], task_slots());

  unsigned start = timer_ms();
  while (!button_pressed(BUTTON_ENTER))
    {
      if (DEMO_SECONDS && timer_ms() - start > DEMO_SECONDS * 1000u)
        break;
      lcd_clear();
      lcd_select_font(FONT_NORMAL);
      lcd_fill_rect(LCD_BLACK, 0, 0, LCD_WIDTH, 14);
      lcd_text(LCD_WHITE, 2, 2, "Parallel tasks");
      lcd_select_font(FONT_LARGE);
      lcd_printf(10, 22, "light %3d%%", reflection);
      lcd_select_font(FONT_NORMAL);
      lcd_printf(10, 50, "motor A %+4d %%  %d deg", speed, motor_get_count(MOTOR_A));
      lcd_printf(10, 64, "blinks %d  beeps %d", blinks, beeps);
      for (int i = 0; i < 3; i++)
        lcd_printf(10 + 52 * i, 82, "T%d:%s", i + 1, task_running(tasks[i]) ? "run" : "---");
      lcd_text(LCD_BLACK, 10, 110, "ENTER: quit");
      lcd_update();
      wait_ms(100);
    }

  for (int i = 0; i < 3; i++)
    task_stop(tasks[i]);
  motor_off(OUT_A);
  led_set(LED_GREEN);
  printf("light %d, motor %d deg, %d blinks, %d beeps\n", reflection,
         motor_get_count(MOTOR_A), blinks, beeps);
  return 0;
}
