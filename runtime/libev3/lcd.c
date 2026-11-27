/* Text output on the EV3 display.  */
#include <ev3/lcd.h>
#include <stdio.h>
#include <stdarg.h>

void
lcd_printf (int x, int y, const char *fmt, ...)
{
  char buf[64];
  va_list ap;
  va_start (ap, fmt);
  vsnprintf (buf, sizeof buf, fmt, ap);
  va_end (ap);
  lcd_text (LCD_BLACK, x, y, buf);
}

/* Replace text line LINE (0..11, 10 pixels each in the normal font).  */
void
lcd_puts_line (int line, const char *s)
{
  int y = line * 10;
  lcd_fill_rect (LCD_WHITE, 0, y, LCD_WIDTH, 10);
  lcd_text (LCD_BLACK, 0, y, s);
}
