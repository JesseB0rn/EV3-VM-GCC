#ifndef _INTTYPES_H
#define _INTTYPES_H
#include <stdint.h>
#ifdef __cplusplus
extern "C" {
#endif
#define PRId8 "d"
#define PRId16 "d"
#define PRId32 "ld"
#define PRId64 "lld"
#define PRIi32 "ld"
#define PRIu8 "u"
#define PRIu16 "u"
#define PRIu32 "lu"
#define PRIu64 "llu"
#define PRIx32 "lx"
#define PRIx64 "llx"
#define PRIX32 "lX"
#define PRIdPTR "d"
#define PRIuPTR "u"
#define PRIxPTR "x"
#ifdef __cplusplus
}
#endif

#endif
