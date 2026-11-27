/* Compiler support routines (libgcc replacement) for the LMS2012 VM.

   The VM has signed 32 bit arithmetic only, no right shift and no 64 bit
   operations; GCC calls these functions for what the backend cannot
   open code.  They must not use the operations they implement: variable
   right shifts and unsigned divisions are written with the VM's signed
   division (inline assembly so the compiler cannot turn them back into
   shifts).  */

typedef int si;
typedef unsigned int usi;
typedef long long di;
typedef unsigned long long udi;

static inline si
vm_div (si a, si b)
{
  si r;
  __asm__ ("DIV32 %1, %2, %0" : "=r" (r) : "r" (a), "r" (b));
  return r;
}

static inline si
vm_pow2 (si n)
{
  si r;
  __asm__ ("RL32 1, %1, %0" : "=r" (r) : "r" (n));
  return r;
}

/* ---- 32 bit ---------------------------------------------------------- */

si
__ashlsi3 (si a, si b)
{
  return a << (b & 31);
}

si
__ashrsi3 (si a, si b)
{
  b &= 31;
  if (b == 0)
    return a;
  si m = a < 0 ? -1 : 0;
  /* (a ^ m) >= 0; dividing by INT_MIN (b == 31) yields 0 as required.  */
  return vm_div (a ^ m, vm_pow2 (b)) ^ m;
}

usi
__lshrsi3 (usi a, si b)
{
  b &= 31;
  if (b == 0)
    return a;
  si t = vm_div ((si) (a & 0x7fffffffu), vm_pow2 (b));
  if ((si) a < 0)
    t |= vm_pow2 (31 - b);
  return (usi) t;
}

usi
__udivsi3 (usi n, usi d)
{
  if (d == 0)
    return 0xffffffffu;
  if ((si) d < 0)		/* d >= 2^31: quotient is 0 or 1 */
    return n >= d;
  if ((si) n >= 0)
    return (usi) vm_div ((si) n, (si) d);
  /* n >= 2^31, d < 2^31.  */
  usi q = (usi) vm_div ((si) (n >> 1), (si) d) << 1;
  usi r = n - q * d;
  if (r >= d)
    q++;
  return q;
}

usi
__umodsi3 (usi n, usi d)
{
  if (d == 0)
    return n;
  return n - __udivsi3 (n, d) * d;
}

si
__divsi3 (si a, si b)
{
  return vm_div (a, b);
}

si
__modsi3 (si a, si b)
{
  return a - vm_div (a, b) * b;
}

si
__mulsi3 (si a, si b)
{
  return a * b;
}

/* ---- 64 bit ---------------------------------------------------------- */

typedef union
{
  di ll;
  struct { usi lo; si hi; } s;
} dwunion;

di
__ashldi3 (di u, si b)
{
  dwunion w = { .ll = u }, r;
  b &= 63;
  if (b == 0)
    return u;
  if (b >= 32)
    {
      r.s.lo = 0;
      r.s.hi = (si) (w.s.lo << (b - 32));
    }
  else
    {
      r.s.lo = w.s.lo << b;
      r.s.hi = (si) (((usi) w.s.hi << b) | __lshrsi3 (w.s.lo, 32 - b));
    }
  return r.ll;
}

di
__lshrdi3 (di u, si b)
{
  dwunion w = { .ll = u }, r;
  b &= 63;
  if (b == 0)
    return u;
  if (b >= 32)
    {
      r.s.hi = 0;
      r.s.lo = __lshrsi3 ((usi) w.s.hi, b - 32);
    }
  else
    {
      r.s.hi = (si) __lshrsi3 ((usi) w.s.hi, b);
      r.s.lo = __lshrsi3 (w.s.lo, b) | ((usi) w.s.hi << (32 - b));
    }
  return r.ll;
}

di
__ashrdi3 (di u, si b)
{
  dwunion w = { .ll = u }, r;
  b &= 63;
  if (b == 0)
    return u;
  if (b >= 32)
    {
      r.s.hi = w.s.hi < 0 ? -1 : 0;
      r.s.lo = (usi) __ashrsi3 (w.s.hi, b - 32);
    }
  else
    {
      r.s.hi = __ashrsi3 (w.s.hi, b);
      r.s.lo = __lshrsi3 (w.s.lo, b) | ((usi) w.s.hi << (32 - b));
    }
  return r.ll;
}

/* 32 x 32 -> 64 bit unsigned multiply using 16 bit halves.  */
static udi
umul32x32 (usi a, usi b)
{
  usi al = a & 0xffff, ah = a >> 16, bl = b & 0xffff, bh = b >> 16;
  usi ll = al * bl, lh = al * bh, hl = ah * bl, hh = ah * bh;
  usi mid = (ll >> 16) + (lh & 0xffff) + (hl & 0xffff);
  usi lo = (ll & 0xffff) | (mid << 16);
  usi hi = hh + (lh >> 16) + (hl >> 16) + (mid >> 16);
  dwunion r;
  r.s.lo = lo;
  r.s.hi = (si) hi;
  return (udi) r.ll;
}

di
__muldi3 (di u, di v)
{
  dwunion a = { .ll = u }, b = { .ll = v }, r;
  r.ll = (di) umul32x32 (a.s.lo, b.s.lo);
  r.s.hi += (si) (a.s.lo * (usi) b.s.hi + (usi) a.s.hi * b.s.lo);
  return r.ll;
}

udi
__udivmoddi4 (udi n, udi d, udi *rp)
{
  udi q = 0, r = 0;
  if (d == 0)
    {
      if (rp)
	*rp = n;
      return ~(udi) 0;
    }
  if ((d >> 32) == 0 && (n >> 32) == 0)
    {
      usi nn = (usi) n, dd = (usi) d;
      usi qq = __udivsi3 (nn, dd);
      if (rp)
	*rp = nn - qq * dd;
      return qq;
    }
  for (int i = 63; i >= 0; i--)
    {
      r = (r << 1) | ((n >> 63) & 1);
      n <<= 1;
      q <<= 1;
      if (r >= d)
	{
	  r -= d;
	  q |= 1;
	}
    }
  if (rp)
    *rp = r;
  return q;
}

udi
__udivdi3 (udi n, udi d)
{
  return __udivmoddi4 (n, d, 0);
}

udi
__umoddi3 (udi n, udi d)
{
  udi r;
  __udivmoddi4 (n, d, &r);
  return r;
}

di
__divdi3 (di a, di b)
{
  int neg = 0;
  udi ua = (udi) a, ub = (udi) b;
  if (a < 0)
    {
      ua = -ua;
      neg = !neg;
    }
  if (b < 0)
    {
      ub = -ub;
      neg = !neg;
    }
  udi q = __udivmoddi4 (ua, ub, 0);
  return neg ? -(di) q : (di) q;
}

di
__moddi3 (di a, di b)
{
  udi ua = (udi) a, ub = (udi) b, r;
  if (a < 0)
    ua = -ua;
  if (b < 0)
    ub = -ub;
  __udivmoddi4 (ua, ub, &r);
  return a < 0 ? -(di) r : (di) r;
}

di
__negdi2 (di a)
{
  return -a;
}

si
__cmpdi2 (di a, di b)
{
  return a < b ? 0 : a > b ? 2 : 1;
}

si
__ucmpdi2 (udi a, udi b)
{
  return a < b ? 0 : a > b ? 2 : 1;
}

/* ---- bit operations -------------------------------------------------- */

si
__clzsi2 (usi x)
{
  si n = 0;
  if (x == 0)
    return 32;
  if ((x & 0xffff0000u) == 0) { n += 16; x <<= 16; }
  if ((x & 0xff000000u) == 0) { n += 8; x <<= 8; }
  if ((x & 0xf0000000u) == 0) { n += 4; x <<= 4; }
  if ((x & 0xc0000000u) == 0) { n += 2; x <<= 2; }
  if ((x & 0x80000000u) == 0) n += 1;
  return n;
}

si
__ctzsi2 (usi x)
{
  si n = 0;
  if (x == 0)
    return 32;
  while ((x & 1) == 0)
    {
      x = x >> 1;
      n++;
    }
  return n;
}

si
__ffssi2 (usi x)
{
  return x ? __ctzsi2 (x) + 1 : 0;
}

si
__popcountsi2 (usi x)
{
  si n = 0;
  while (x)
    {
      x &= x - 1;
      n++;
    }
  return n;
}

si
__paritysi2 (usi x)
{
  return __popcountsi2 (x) & 1;
}

si
__clzdi2 (udi x)
{
  usi hi = (usi) (x >> 32);
  return hi ? __clzsi2 (hi) : 32 + __clzsi2 ((usi) x);
}

si
__ctzdi2 (udi x)
{
  usi lo = (usi) x;
  return lo ? __ctzsi2 (lo) : 32 + __ctzsi2 ((usi) (x >> 32));
}

si
__popcountdi2 (udi x)
{
  return __popcountsi2 ((usi) x) + __popcountsi2 ((usi) (x >> 32));
}

si
__paritydi2 (udi x)
{
  return __popcountdi2 (x) & 1;
}

si
__ffsdi2 (udi x)
{
  return x ? __ctzdi2 (x) + 1 : 0;
}

usi
__bswapsi2 (usi x)
{
  return (x << 24) | ((x & 0xff00) << 8) | ((x >> 8) & 0xff00) | (x >> 24);
}

udi
__bswapdi2 (udi x)
{
  return ((udi) __bswapsi2 ((usi) x) << 32) | __bswapsi2 ((usi) (x >> 32));
}

/* ---- floating point conversions -------------------------------------- */

float
__floatunsisf (usi a)
{
  if ((si) a >= 0)
    return (float) (si) a;
  /* Halve, keeping a sticky bit for correct rounding.  */
  return (float) (si) ((a >> 1) | (a & 1)) * 2.0f;
}

usi
__fixunssfsi (float f)
{
  if (!(f >= 0.0f))
    return 0;
  if (f < 2147483648.0f)
    return (usi) (si) f;
  if (f >= 4294967296.0f)
    return 0xffffffffu;
  return (usi) (si) (f - 2147483648.0f) + 0x80000000u;
}

float
__floatundisf (udi a)
{
  usi hi = (usi) (a >> 32), lo = (usi) a;
  if (hi == 0)
    return __floatunsisf (lo);
  /* Keep 31 significant bits plus a sticky bit.  */
  int shift = 0;
  while (hi)
    {
      lo = (lo >> 1) | (lo & 1) | ((hi & 1) << 31);
      hi >>= 1;
      shift++;
    }
  float f = __floatunsisf (lo);
  while (shift--)
    f *= 2.0f;
  return f;
}

float
__floatdisf (di a)
{
  if (a < 0)
    return -__floatundisf (-(udi) a);
  return __floatundisf ((udi) a);
}

udi
__fixunssfdi (float f)
{
  if (!(f >= 0.0f))
    return 0;
  if (f < 4294967296.0f)
    return __fixunssfsi (f);
  if (f >= 18446744073709551616.0f)
    return ~(udi) 0;
  float hi = f / 4294967296.0f;
  usi h = __fixunssfsi (hi);
  float rest = f - (float) __floatunsisf (h) * 4294967296.0f;
  if (rest < 0.0f)
    rest = 0.0f;
  return ((udi) h << 32) + __fixunssfsi (rest);
}

di
__fixsfdi (float f)
{
  if (f < 0.0f)
    return -(di) __fixunssfdi (-f);
  return (di) __fixunssfdi (f);
}

float
__powisf2 (float x, si n)
{
  int neg = n < 0;
  usi m = neg ? -(usi) n : (usi) n;
  float r = 1.0f;
  while (m)
    {
      if (m & 1)
	r *= x;
      x *= x;
      m >>= 1;
    }
  return neg ? 1.0f / r : r;
}

/* ---- misc -------------------------------------------------------------- */

void
__clear_cache (void *beg, void *end)
{
  (void) beg;
  (void) end;
}
