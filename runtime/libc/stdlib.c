#include <stdlib.h>
#include <stdio.h>
#include <ctype.h>
#include <string.h>

int errno;

#define MAX_ATEXIT 8
static void (*atexit_fns[MAX_ATEXIT]) (void);
static int natexit;

int
atexit (void (*f) (void))
{
  if (natexit >= MAX_ATEXIT)
    return -1;
  atexit_fns[natexit++] = f;
  return 0;
}

void
_Exit (int code)
{
  /* $r16 carries the exit status through the fini code to OBJECT_END.  */
  __asm__ volatile ("MOVE32_32 %0, $r16\n\tJR __lms_exit" :: "r" (code));
  __builtin_unreachable ();
}

void
exit (int code)
{
  while (natexit > 0)
    atexit_fns[--natexit] ();
  fflush (stdout);
  _Exit (code);
}

extern void __lms_dbg_fault (int) __attribute__ ((weak));

void
abort (void)
{
  fputs ("abort\n", stderr);
  if (__lms_dbg_fault)
    __lms_dbg_fault (134);
  exit (134);
}

void
__assert_fail (const char *expr, const char *file, int line, const char *fn)
{
  fprintf (stderr, "%s:%d: %s: assertion `%s' failed\n", file, line, fn, expr);
  abort ();
}

int abs (int x) { return x < 0 ? -x : x; }
long labs (long x) { return x < 0 ? -x : x; }
long long llabs (long long x) { return x < 0 ? -x : x; }
div_t div (int a, int b) { div_t r = { a / b, a % b }; return r; }
ldiv_t ldiv (long a, long b) { ldiv_t r = { a / b, a % b }; return r; }

static int
digit (int c, int base)
{
  int d = isdigit (c) ? c - '0' : islower (c) ? c - 'a' + 10 : isupper (c) ? c - 'A' + 10 : 99;
  return d < base ? d : -1;
}

unsigned long long
__lms_strtoull (const char *s, char **end, int base, int *neg)
{
  const char *p = s;
  unsigned long long v = 0;
  while (isspace (*p))
    p++;
  *neg = 0;
  if (*p == '-' || *p == '+')
    *neg = *p++ == '-';
  if ((base == 0 || base == 16) && p[0] == '0' && (p[1] == 'x' || p[1] == 'X')
      && digit (p[2], 16) >= 0)
    {
      p += 2;
      base = 16;
    }
  else if (base == 0)
    base = *p == '0' ? 8 : 10;
  const char *start = p;
  int d;
  while ((d = digit (*p, base)) >= 0)
    {
      v = v * base + d;
      p++;
    }
  if (end)
    *end = (char *) (p == start ? s : p);
  return v;
}

long long
strtoll (const char *s, char **end, int base)
{
  int neg;
  unsigned long long v = __lms_strtoull (s, end, base, &neg);
  return neg ? -(long long) v : (long long) v;
}

long
strtol (const char *s, char **end, int base)
{
  int neg;
  unsigned long long v = __lms_strtoull (s, end, base, &neg);
  if (v > 0x7fffffffull + neg)
    return neg ? (long) 0x80000000ul : 0x7fffffffl;
  return neg ? -(long) v : (long) v;
}

unsigned long
strtoul (const char *s, char **end, int base)
{
  int neg;
  unsigned long long v = __lms_strtoull (s, end, base, &neg);
  if (v > 0xffffffffull)
    return 0xfffffffful;
  return neg ? -(unsigned long) v : (unsigned long) v;
}

int atoi (const char *s) { return (int) strtol (s, 0, 10); }
long atol (const char *s) { return strtol (s, 0, 10); }

float
strtof (const char *s, char **end)
{
  const char *p = s;
  float v = 0.0f, scale = 1.0f;
  int neg = 0, any = 0;
  while (isspace (*p))
    p++;
  if (*p == '-' || *p == '+')
    neg = *p++ == '-';
  while (isdigit (*p))
    {
      v = v * 10.0f + (*p++ - '0');
      any = 1;
    }
  if (*p == '.')
    {
      p++;
      while (isdigit (*p))
	{
	  scale *= 0.1f;
	  v += (*p++ - '0') * scale;
	  any = 1;
	}
    }
  if (any && (*p == 'e' || *p == 'E'))
    {
      char *e;
      long x = strtol (p + 1, &e, 10);
      if (e != p + 1)
	{
	  p = e;
	  while (x > 0) { v *= 10.0f; x--; }
	  while (x < 0) { v *= 0.1f; x++; }
	}
    }
  if (end)
    *end = (char *) (any ? p : s);
  return neg ? -v : v;
}

double strtod (const char *s, char **end) { return strtof (s, end); }
float atof (const char *s) { return strtof (s, 0); }

static unsigned long rand_state = 1;

int
rand (void)
{
  rand_state = rand_state * 1103515245u + 12345u;
  return (int) ((rand_state >> 1) & RAND_MAX);
}

void
srand (unsigned seed)
{
  rand_state = seed;
}

static void
swap (char *a, char *b, size_t n)
{
  while (n--)
    {
      char t = *a;
      *a++ = *b;
      *b++ = t;
    }
}

void
qsort (void *base, size_t n, size_t size, int (*cmp) (const void *, const void *))
{
  /* Shell sort: small, no recursion.  */
  char *b = base;
  for (size_t gap = n / 2; gap > 0; gap /= 2)
    for (size_t i = gap; i < n; i++)
      for (size_t j = i; j >= gap && cmp (b + (j - gap) * size, b + j * size) > 0; j -= gap)
	swap (b + (j - gap) * size, b + j * size, size);
}

void *
bsearch (const void *key, const void *base, size_t n, size_t size,
	 int (*cmp) (const void *, const void *))
{
  const char *b = base;
  size_t lo = 0, hi = n;
  while (lo < hi)
    {
      size_t mid = lo + (hi - lo) / 2;
      int c = cmp (key, b + mid * size);
      if (c == 0)
	return (void *) (b + mid * size);
      if (c < 0)
	hi = mid;
      else
	lo = mid + 1;
    }
  return 0;
}

unsigned long
clock (void)
{
  unsigned t;
  __asm__ volatile ("TIMER_READ %0" : "=r" (t));
  return t;
}
