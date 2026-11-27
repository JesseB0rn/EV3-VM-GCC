#ifndef _ALLOCA_H
#define _ALLOCA_H
#include <stddef.h>
#ifdef __cplusplus
extern "C" {
#endif
#define alloca(n) __builtin_alloca (n)
#ifdef __cplusplus
}
#endif

#endif
