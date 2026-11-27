#ifndef _STDLIB_H
#define _STDLIB_H
#include <stddef.h>

#ifdef __cplusplus
extern "C" {
#endif
#define EXIT_SUCCESS 0
#define EXIT_FAILURE 1
#define RAND_MAX 0x7fffffff

typedef struct { int quot, rem; } div_t;
typedef struct { long quot, rem; } ldiv_t;

void *malloc (size_t);
void *calloc (size_t, size_t);
void *realloc (void *, size_t);
void free (void *);

void exit (int) __attribute__ ((noreturn));
void _Exit (int) __attribute__ ((noreturn));
void abort (void) __attribute__ ((noreturn));
int atexit (void (*) (void));

int abs (int);
long labs (long);
long long llabs (long long);
div_t div (int, int);
ldiv_t ldiv (long, long);

int atoi (const char *);
long atol (const char *);
float atof (const char *);
long strtol (const char *, char **, int);
unsigned long strtoul (const char *, char **, int);
long long strtoll (const char *, char **, int);
float strtof (const char *, char **);
double strtod (const char *, char **);

int rand (void);
void srand (unsigned);

void qsort (void *, size_t, size_t, int (*) (const void *, const void *));
void *bsearch (const void *, const void *, size_t, size_t,
	       int (*) (const void *, const void *));
#ifdef __cplusplus
}
#endif

#endif
