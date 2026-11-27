/* Math library on top of the VM's MATH instruction (DATAF, degrees for
   trigonometry).  double is the same type as float on this target.  */
#include <math.h>

#define RAD2DEG 57.29577951308232f
#define DEG2RAD 0.017453292519943295f

#define MATH1(name, sub)						\
  float name (float x)							\
  {									\
    float r;								\
    __asm__ ("MATH " sub ", %1, %0" : "=r" (r) : "r" (x));		\
    return r;								\
  }

MATH1 (sqrtf, "SQRT")
MATH1 (floorf, "FLOOR")
MATH1 (ceilf, "CEIL")
MATH1 (expf, "EXP")
MATH1 (logf, "LN")
MATH1 (log10f, "LOG")

float
fabsf (float x)
{
  return __builtin_fabsf (x);
}

float
truncf (float x)
{
  float r;
  __asm__ ("MATH TRUNC, %1, 0, %0" : "=r" (r) : "r" (x));
  return r;
}

float
roundf (float x)
{
  return x >= 0.0f ? floorf (x + 0.5f) : ceilf (x - 0.5f);
}

float
fmodf (float x, float y)
{
  float r;
  __asm__ ("MATH MOD, %1, %2, %0" : "=r" (r) : "r" (x), "r" (y));
  return r;
}

float
powf (float x, float y)
{
  float r;
  __asm__ ("MATH POW, %1, %2, %0" : "=r" (r) : "r" (x), "r" (y));
  return r;
}

float
log2f (float x)
{
  return logf (x) * 1.4426950408889634f;
}

#define TRIG(name, sub)							\
  float name (float x)							\
  {									\
    float r, d = x * RAD2DEG;						\
    __asm__ ("MATH " sub ", %1, %0" : "=r" (r) : "r" (d));		\
    return r;								\
  }

#define ATRIG(name, sub)						\
  float name (float x)							\
  {									\
    float r;								\
    __asm__ ("MATH " sub ", %1, %0" : "=r" (r) : "r" (x));		\
    return r * DEG2RAD;							\
  }

TRIG (sinf, "SIN")
TRIG (cosf, "COS")
TRIG (tanf, "TAN")
ATRIG (asinf, "ASIN")
ATRIG (acosf, "ACOS")
ATRIG (atanf, "ATAN")

float
atan2f (float y, float x)
{
  if (x > 0.0f)
    return atanf (y / x);
  if (x < 0.0f)
    return y >= 0.0f ? atanf (y / x) + (float) M_PI : atanf (y / x) - (float) M_PI;
  if (y > 0.0f)
    return (float) M_PI / 2;
  if (y < 0.0f)
    return -(float) M_PI / 2;
  return 0.0f;
}

float hypotf (float x, float y) { return sqrtf (x * x + y * y); }
float fminf (float a, float b) { return a != a ? b : b != b ? a : a < b ? a : b; }
float fmaxf (float a, float b) { return a != a ? b : b != b ? a : a > b ? a : b; }
float copysignf (float x, float y) { return __builtin_copysignf (x, y); }

float
ldexpf (float x, int e)
{
  while (e > 0) { x *= 2.0f; e--; }
  while (e < 0) { x *= 0.5f; e++; }
  return x;
}

/* double == float: the double API forwards to the float functions.  */
double sqrt (double x) { return sqrtf (x); }
double fabs (double x) { return fabsf (x); }
double floor (double x) { return floorf (x); }
double ceil (double x) { return ceilf (x); }
double round (double x) { return roundf (x); }
double trunc (double x) { return truncf (x); }
double fmod (double x, double y) { return fmodf (x, y); }
double pow (double x, double y) { return powf (x, y); }
double exp (double x) { return expf (x); }
double log (double x) { return logf (x); }
double log10 (double x) { return log10f (x); }
double log2 (double x) { return log2f (x); }
double sin (double x) { return sinf (x); }
double cos (double x) { return cosf (x); }
double tan (double x) { return tanf (x); }
double asin (double x) { return asinf (x); }
double acos (double x) { return acosf (x); }
double atan (double x) { return atanf (x); }
double atan2 (double y, double x) { return atan2f (y, x); }
double hypot (double x, double y) { return hypotf (x, y); }
double fmin (double a, double b) { return fminf (a, b); }
double fmax (double a, double b) { return fmaxf (a, b); }
double copysign (double x, double y) { return copysignf (x, y); }
double ldexp (double x, int e) { return ldexpf (x, e); }
