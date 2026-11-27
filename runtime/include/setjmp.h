#ifndef _SETJMP_H
#define _SETJMP_H
/* r16..r31, $fp, $lr, $sp */
typedef int jmp_buf[19];
int setjmp (jmp_buf) __attribute__ ((returns_twice));
void longjmp (jmp_buf, int) __attribute__ ((noreturn));
#endif
