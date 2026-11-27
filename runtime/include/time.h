#ifndef _TIME_H
#define _TIME_H
#include <stddef.h>
#ifdef __cplusplus
extern "C" {
#endif
typedef unsigned long clock_t;
typedef long time_t;
#define CLOCKS_PER_SEC 1000
clock_t clock (void);
#ifdef __cplusplus
}
#endif

#endif
