/* math.h - on the LMS VM double and float are both IEEE single precision.
   Trigonometric functions use radians (the firmware uses degrees; the
   library converts).  */
#ifndef _MATH_H
#define _MATH_H

#ifdef __cplusplus
extern "C" {
#endif
#define M_PI 3.14159265358979323846
#define M_E 2.7182818284590452354
#define HUGE_VALF __builtin_huge_valf ()
#define HUGE_VAL __builtin_huge_val ()
#define INFINITY __builtin_inff ()
#define NAN __builtin_nanf ("")
#define isnan(x) __builtin_isnan (x)
#define isinf(x) __builtin_isinf (x)
#define isfinite(x) __builtin_isfinite (x)
#define signbit(x) __builtin_signbit (x)

float sqrtf (float);
float fabsf (float);
float floorf (float);
float ceilf (float);
float roundf (float);
float truncf (float);
float fmodf (float, float);
float powf (float, float);
float expf (float);
float logf (float);
float log10f (float);
float log2f (float);
float sinf (float);
float cosf (float);
float tanf (float);
float asinf (float);
float acosf (float);
float atanf (float);
float atan2f (float, float);
float hypotf (float, float);
float fminf (float, float);
float fmaxf (float, float);
float copysignf (float, float);
float ldexpf (float, int);

double sqrt (double);
double fabs (double);
double floor (double);
double ceil (double);
double round (double);
double trunc (double);
double fmod (double, double);
double pow (double, double);
double exp (double);
double log (double);
double log10 (double);
double log2 (double);
double sin (double);
double cos (double);
double tan (double);
double asin (double);
double acos (double);
double atan (double);
double atan2 (double, double);
double hypot (double, double);
double fmin (double, double);
double fmax (double, double);
double copysign (double, double);
double ldexp (double, int);
#ifdef __cplusplus
}
#endif

#endif
