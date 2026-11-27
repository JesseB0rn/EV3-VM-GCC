/* hwtest - hardware self test for the EV3 brick.

   Expects a medium (or large) motor on output port A and an EV3 colour
   sensor on input port 1.  The test

     1. checks that both devices are detected,
     2. runs the motor forward and backward (timed, regulated speed) and a
        stepped 360 degree move, checking the tacho counts,
     3. plays a short scale,
     4. shows a summary, then the live reflected light value of the colour
        sensor (number + bar graph) until ENTER is pressed.

   Results are also printed (visible with "make debug" / "impactor console").
   Build with -DLIVE_SECONDS=N to leave the live view after N seconds.  */

#include <ev3.h>
#include <stdio.h>

#ifndef LIVE_SECONDS
#define LIVE_SECONDS 0          /* 0: until ENTER is pressed */
#endif

#define MOTOR_PORT   MOTOR_A
#define MOTOR_MASK   OUT_A
#define SENSOR_PORT  IN_1
#define LINE_H       12

static int line;                /* next text line on the results screen */
static int failures;

static void say(const char *text, int ok)
{
  lcd_text(LCD_BLACK, 2, 2 + line * LINE_H, text);
  if (ok >= 0)
    lcd_text(LCD_BLACK, 150, 2 + line * LINE_H, ok ? "OK" : "FAIL");
  lcd_update();
  printf("%-28s %s\n", text, ok < 0 ? "" : ok ? "OK" : "FAIL");
  if (ok == 0)
    failures++;
  line++;
}

static void title(const char *text)
{
  lcd_clear();
  lcd_select_font(FONT_NORMAL);
  lcd_fill_rect(LCD_BLACK, 0, 0, LCD_WIDTH, LINE_H + 2);
  lcd_text(LCD_WHITE, 2, 2, text);
  lcd_update();
  line = 1;
}

/* Device type on an input port, or on an output port (16 + port).  */
static int device_type(int port)
{
  int type, mode;
  sensor_typemode(port, &type, &mode);
  return type;
}

static void test_detection(void)
{
  char buf[32];
  int st = device_type(SENSOR_PORT);
  snprintf(buf, sizeof buf, "sensor 1: type %d", st);
  say(buf, st == SENSOR_EV3_COLOR);

  /* Output ports appear as input devices 16..19: 7 = large, 8 = medium
     motor.  125 means "something is there but could not be identified",
     typically a bad cable or connector; 126 means nothing is connected.  */
  int mt = device_type(16 + MOTOR_PORT);
  snprintf(buf, sizeof buf, "motor A: %s", mt == MOTOR_MEDIUM ? "medium"
           : mt == MOTOR_LARGE ? "large" : mt == 125 ? "check cable"
           : mt == 126 ? "missing" : "type ?");
  say(buf, mt == MOTOR_MEDIUM || mt == MOTOR_LARGE);
}

/* Run at SPEED for MS milliseconds; returns the degrees turned.  */
static int run_timed(int speed, int ms)
{
  int start = motor_get_count(MOTOR_PORT);
  motor_on(MOTOR_MASK, speed);
  wait_ms(ms);
  motor_off(MOTOR_MASK);
  wait_ms(300);                 /* let it come to rest */
  return motor_get_count(MOTOR_PORT) - start;
}

static void test_motor(void)
{
  char buf[32];
  motor_reset(MOTOR_MASK);
  motor_clear_count(MOTOR_MASK);

  int fwd = run_timed(30, 1000);
  snprintf(buf, sizeof buf, "forward  %+5d deg", fwd);
  say(buf, fwd > 90);

  int back = run_timed(-30, 1000);
  snprintf(buf, sizeof buf, "backward %+5d deg", back);
  say(buf, back < -90);

  /* Exactly one turn: ramp 60, run 240, ramp down 60 degrees, brake.  */
  int start = motor_get_count(MOTOR_PORT);
  motor_step_speed(MOTOR_MASK, 40, 60, 240, 60, MOTOR_BRAKE);
  motor_wait(MOTOR_MASK);
  wait_ms(200);
  int step = motor_get_count(MOTOR_PORT) - start;
  snprintf(buf, sizeof buf, "step 360 -> %d deg", step);
  say(buf, step > 330 && step < 400);
  motor_stop(MOTOR_MASK, MOTOR_FLOAT);
}

static void test_sound(void)
{
  static const int notes[] = { 523, 587, 659, 698, 784, 880, 988, 1047 };
  for (unsigned i = 0; i < sizeof notes / sizeof notes[0]; i++)
    {
      sound_tone(20, notes[i], 120);
      sound_wait();
    }
  say("sound: scale played", -1);
}

static void test_lcd(void)
{
  /* A frame and a few shapes; the summary screen follows.  */
  lcd_clear();
  lcd_rect(LCD_BLACK, 0, 0, LCD_WIDTH, LCD_HEIGHT);
  for (int r = 8; r < 60; r += 10)
    lcd_circle(LCD_BLACK, LCD_WIDTH / 2, LCD_HEIGHT / 2, r);
  lcd_line(LCD_BLACK, 0, 0, LCD_WIDTH - 1, LCD_HEIGHT - 1);
  lcd_line(LCD_BLACK, 0, LCD_HEIGHT - 1, LCD_WIDTH - 1, 0);
  lcd_select_font(FONT_LARGE);
  lcd_text(LCD_BLACK, 40, 55, "LCD OK?");
  lcd_update();
  wait_ms(1500);
}

static void live_reflection(void)
{
  unsigned start = timer_ms();
  int lo = 100, hi = 0;
  button_flush();
  while (!button_pressed(BUTTON_ENTER))
    {
      if (LIVE_SECONDS && timer_ms() - start > LIVE_SECONDS * 1000u)
        break;
      int v = color_reflected(SENSOR_PORT);
      if (v < lo) lo = v;
      if (v > hi) hi = v;

      lcd_clear();
      lcd_select_font(FONT_NORMAL);
      lcd_fill_rect(LCD_BLACK, 0, 0, LCD_WIDTH, LINE_H + 2);
      lcd_text(LCD_WHITE, 2, 2, "Reflected light");
      lcd_select_font(FONT_LARGE);
      lcd_printf(50, 30, "%3d %%", v);
      lcd_select_font(FONT_NORMAL);
      lcd_rect(LCD_BLACK, 10, 64, 158, 16);
      lcd_fill_rect(LCD_BLACK, 12, 66, v * 154 / 100, 12);
      lcd_printf(10, 88, "min %d  max %d", lo, hi);
      lcd_text(LCD_BLACK, 10, 110, "ENTER: quit");
      lcd_update();

      motor_power(MOTOR_MASK, 0);   /* keep the motor floating */
      wait_ms(100);
    }
  printf("reflection: min %d max %d\n", lo, hi);
}

int main(void)
{
  led_set(LED_ORANGE);
  printf("hwtest: motor port A, colour sensor port 1\n");

  title("1/3 Devices");
  test_detection();
  wait_ms(800);

  title("2/3 Motor A");
  test_motor();
  wait_ms(800);

  title("3/3 Sound");
  test_sound();
  test_lcd();

  title(failures ? "Result: FAIL" : "Result: all OK");
  char buf[32];
  snprintf(buf, sizeof buf, "%d failure(s)", failures);
  say(buf, -1);
  say("ENTER: live sensor view", -1);
  led_set(failures ? LED_RED : LED_GREEN);
  sound_tone(30, failures ? 220 : 1320, 300);
  wait_ms(2500);

  live_reflection();

  lcd_clear();
  lcd_update();
  led_set(LED_GREEN);
  printf("hwtest finished, %d failure(s)\n", failures);
  return failures;
}
