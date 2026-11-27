/* stdio.h - formatted output.  stdout goes to the brick's terminal
   (UI_WRITE PUT_STRING); use lcd_printf() from <ev3/lcd.h> for the screen.  */
#ifndef _STDIO_H
#define _STDIO_H
#include <stddef.h>
#include <stdarg.h>

#ifdef __cplusplus
extern "C" {
#endif
#define EOF (-1)

typedef struct __lms_file FILE;
extern FILE *const stdout;
extern FILE *const stderr;

int putchar (int);
int puts (const char *);
int fputs (const char *, FILE *);
int fputc (int, FILE *);
#define putc fputc
int printf (const char *, ...) __attribute__ ((format (printf, 1, 2)));
int fprintf (FILE *, const char *, ...) __attribute__ ((format (printf, 2, 3)));
int sprintf (char *, const char *, ...) __attribute__ ((format (printf, 2, 3)));
int snprintf (char *, size_t, const char *, ...) __attribute__ ((format (printf, 3, 4)));
int vprintf (const char *, va_list);
int vfprintf (FILE *, const char *, va_list);
int vsprintf (char *, const char *, va_list);
int vsnprintf (char *, size_t, const char *, va_list);
int fflush (FILE *);

/* Core formatter: calls OUT (c, ctx) for every character.  */
int __lms_format (void (*out) (int, void *), void *ctx, const char *fmt, va_list ap);
#ifdef __cplusplus
}
#endif

#endif
