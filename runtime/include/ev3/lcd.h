/* ev3/lcd.h - the 178 x 128 monochrome display.

   Drawing goes to a frame buffer; call lcd_update() to show it.  */
#ifndef _EV3_LCD_H
#define _EV3_LCD_H

#include <lms.h>

#ifdef __cplusplus
extern "C" {
#endif
#define LCD_WIDTH  178
#define LCD_HEIGHT 128

#define LCD_WHITE 0
#define LCD_BLACK 1

#define FONT_NORMAL 0
#define FONT_SMALL  1
#define FONT_LARGE  2
#define FONT_TINY   3

LMS_INLINE void
lcd_update (void)
{
  __asm__ volatile ("UI_DRAW UPDATE" ::: "memory");
}

/* Clear the whole screen (frame buffer).  */
LMS_INLINE void
lcd_clear (void)
{
  __asm__ volatile ("UI_DRAW CLEAN" ::: "memory");
}

/* Fill rows Y .. Y+H-1 with COLOR.  */
LMS_INLINE void
lcd_fill_window (int color, int y, int h)
{
  __asm__ volatile ("UI_DRAW FILLWINDOW, %0, %1, %2" :: "r" (color), "r" (y), "r" (h));
}

/* Show or hide the status line at the top of the screen.  */
LMS_INLINE void
lcd_topline (int enable)
{
  __asm__ volatile ("UI_DRAW TOPLINE, %0" :: "r" (enable));
}

LMS_INLINE void
lcd_pixel (int color, int x, int y)
{
  __asm__ volatile ("UI_DRAW PIXEL, %0, %1, %2" :: "r" (color), "r" (x), "r" (y));
}

LMS_INLINE void
lcd_line (int color, int x0, int y0, int x1, int y1)
{
  __asm__ volatile ("UI_DRAW LINE, %0, %1, %2, %3, %4"
		    :: "r" (color), "r" (x0), "r" (y0), "r" (x1), "r" (y1));
}

/* Dotted line: ON pixels drawn, OFF pixels skipped.  */
LMS_INLINE void
lcd_dotline (int color, int x0, int y0, int x1, int y1, int on, int off)
{
  __asm__ volatile ("UI_DRAW DOTLINE, %0, %1, %2, %3, %4, %5, %6"
		    :: "r" (color), "r" (x0), "r" (y0), "r" (x1), "r" (y1),
		       "r" (on), "r" (off));
}

LMS_INLINE void
lcd_rect (int color, int x, int y, int w, int h)
{
  __asm__ volatile ("UI_DRAW RECT, %0, %1, %2, %3, %4"
		    :: "r" (color), "r" (x), "r" (y), "r" (w), "r" (h));
}

LMS_INLINE void
lcd_fill_rect (int color, int x, int y, int w, int h)
{
  __asm__ volatile ("UI_DRAW FILLRECT, %0, %1, %2, %3, %4"
		    :: "r" (color), "r" (x), "r" (y), "r" (w), "r" (h));
}

LMS_INLINE void
lcd_inverse_rect (int x, int y, int w, int h)
{
  __asm__ volatile ("UI_DRAW INVERSERECT, %0, %1, %2, %3"
		    :: "r" (x), "r" (y), "r" (w), "r" (h));
}

LMS_INLINE void
lcd_circle (int color, int x, int y, int r)
{
  __asm__ volatile ("UI_DRAW CIRCLE, %0, %1, %2, %3"
		    :: "r" (color), "r" (x), "r" (y), "r" (r));
}

LMS_INLINE void
lcd_fill_circle (int color, int x, int y, int r)
{
  __asm__ volatile ("UI_DRAW FILLCIRCLE, %0, %1, %2, %3"
		    :: "r" (color), "r" (x), "r" (y), "r" (r));
}

LMS_INLINE void
lcd_select_font (int font)
{
  __asm__ volatile ("UI_DRAW SELECT_FONT, %0" :: "r" (font));
}

/* Draw the C string S with its top left corner at (X, Y).  */
LMS_INLINE void
lcd_text (int color, int x, int y, const char *s)
{
  __asm__ volatile (LMS_STRING_TO_SCRATCH ("%3")
		    "UI_DRAW TEXT, %0, %1, %2, $scr"
		    :: "r" (color), "r" (x), "r" (y), "r" (s) : "memory");
}

/* Draw a number with FIGURES characters and DECIMALS decimals.  */
LMS_INLINE void
lcd_value (int color, int x, int y, float value, int figures, int decimals)
{
  __asm__ volatile ("UI_DRAW VALUE, %0, %1, %2, %3, %4, %5"
		    :: "r" (color), "r" (x), "r" (y), "r" (value),
		       "r" (figures), "r" (decimals));
}

/* Text console on the display (implemented in libev3).  */
void lcd_printf (int x, int y, const char *fmt, ...)
  __attribute__ ((format (printf, 3, 4)));
void lcd_puts_line (int line, const char *s);

#ifdef __cplusplus
}
#endif

#endif /* _EV3_LCD_H */
