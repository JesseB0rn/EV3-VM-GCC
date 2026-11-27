/* Hello world on the EV3 display.  */
#include <ev3.h>

int main(void)
{
  lcd_clear();
  lcd_select_font(FONT_LARGE);
  lcd_text(LCD_BLACK, 10, 40, "Hello, EV3!");
  lcd_select_font(FONT_NORMAL);
  lcd_printf(10, 80, "battery %d%%", battery_level());
  lcd_update();
  led_set(LED_GREEN_PULSE);
  sound_tone(50, 440, 200);
  button_wait_press();
  led_set(LED_GREEN);
  return 0;
}
