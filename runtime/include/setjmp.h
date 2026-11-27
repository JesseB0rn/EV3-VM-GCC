#ifndef _SETJMP_H
#define _SETJMP_H
#ifdef __cplusplus
extern "C" {
#endif
/* r16..r31, $fp, $lr, $sp */
typedef int jmp_buf[19];
int setjmp (jmp_buf) __attribute__ ((returns_twice));
void longjmp (jmp_buf, int) __attribute__ ((noreturn));
#ifdef __cplusplus
}
#endif

#endif
