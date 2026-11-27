/* Formatted output.  stdout/stderr write to the brick's terminal with
   UI_WRITE PUT_STRING (visible in the console of the VM process).  */
#include <stdio.h>
#include <string.h>
#include <ev3/task.h>

extern mutex_t __lms_libc_lock;
#define LOCK() mutex_lock (&__lms_libc_lock)
#define UNLOCK() mutex_unlock (&__lms_libc_lock)

struct __lms_file { int dummy; };
static struct __lms_file out_file, err_file;
FILE *const stdout = &out_file;
FILE *const stderr = &err_file;

/* Write N bytes to the terminal (at most 127 per PUT_STRING, since the
   terminator is placed with WRITE8 whose index is a DATA8).  */
extern void __lms_write_hook (const char *, unsigned) __attribute__ ((weak));

static void
term_write (const char *s, size_t n)
{
  if (__lms_write_hook)
    __lms_write_hook (s, n);
  while (n)
    {
      size_t k = n > 127 ? 127 : n;
      __asm__ volatile ("MEMORY_READ __lms_slot, 0, %0, %1, $scr\n\t"
			"WRITE8 0, %1, $scr\n\t"
			"UI_WRITE PUT_STRING, $scr"
			:: "r" (s), "r" (k) : "memory");
      s += k;
      n -= k;
    }
}

static char obuf[128];
static size_t olen;

static void
flush_unlocked (void)
{
  if (olen)
    {
      term_write (obuf, olen);
      olen = 0;
    }
  __asm__ volatile ("UI_WRITE WRITE_FLUSH");
}

int
fflush (FILE *f)
{
  (void) f;
  LOCK ();
  flush_unlocked ();
  UNLOCK ();
  return 0;
}

extern void __lms_dbg_exit (void) __attribute__ ((weak));

/* Priority 101: after all other destructors (C++ global objects).  */
static void __attribute__ ((destructor (101)))
flush_at_exit (void)
{
  fflush (stdout);
  if (__lms_dbg_exit)
    __lms_dbg_exit ();
}

static void
put_unlocked (int c, FILE *f)
{
  obuf[olen++] = (char) c;
  if (olen == sizeof obuf || c == '\n' || f == stderr)
    flush_unlocked ();
}

int
fputc (int c, FILE *f)
{
  LOCK ();
  put_unlocked (c, f);
  UNLOCK ();
  return (unsigned char) c;
}

int
putchar (int c)
{
  return fputc (c, stdout);
}

int
fputs (const char *s, FILE *f)
{
  LOCK ();
  while (*s)
    put_unlocked (*s++, f);
  UNLOCK ();
  return 0;
}

int
puts (const char *s)
{
  LOCK ();
  while (*s)
    put_unlocked (*s++, stdout);
  put_unlocked ('\n', stdout);
  UNLOCK ();
  return 0;
}

/* ---- formatter --------------------------------------------------------- */

typedef void (*outfn) (int, void *);

struct spec
{
  int left, plus, space, alt, zero, width, prec;
};

static int
emit_padded (outfn out, void *ctx, const struct spec *sp, const char *prefix,
	     const char *body, int blen)
{
  int plen = strlen (prefix);
  int zeros = 0;
  if (sp->prec >= 0 && blen < sp->prec)
    zeros = sp->prec - blen;
  int total = plen + zeros + blen;
  int pad = sp->width > total ? sp->width - total : 0;
  int n = 0;
  if (sp->zero && !sp->left && sp->prec < 0)
    {
      zeros += pad;
      pad = 0;
    }
  if (!sp->left)
    for (; pad > 0; pad--, n++)
      out (' ', ctx);
  for (; *prefix; prefix++, n++)
    out (*prefix, ctx);
  for (; zeros > 0; zeros--, n++)
    out ('0', ctx);
  for (int i = 0; i < blen; i++, n++)
    out (body[i], ctx);
  for (; pad > 0; pad--, n++)
    out (' ', ctx);
  return n;
}

static int
utoa (unsigned long long v, int base, int upper, char *buf)
{
  const char *digits = upper ? "0123456789ABCDEF" : "0123456789abcdef";
  char tmp[24];
  int n = 0;
  if ((v >> 32) == 0)
    {
      unsigned int w = (unsigned int) v;
      do
	{
	  tmp[n++] = digits[w % base];
	  w /= base;
	}
      while (w);
    }
  else
    do
      {
	tmp[n++] = digits[v % base];
	v /= base;
      }
    while (v);
  for (int i = 0; i < n; i++)
    buf[i] = tmp[n - 1 - i];
  return n;
}

/* Exact float -> decimal conversion.  A finite non-negative float is
   N / 2^149 with N < 2^277; N is kept in nine 32 bit limbs, split into an
   integer part (converted with base 10^9 division) and a 149 bit binary
   fraction from which decimal digits are produced by multiplying by 10.
   Rounding is round-half-even, matching glibc.  */

typedef unsigned int u32;

struct dec
{
  char idig[48];	/* integer digits, most significant first */
  int ni;
  u32 frac[5];		/* fraction, bits 0..148 */
};

static u32
get_bits (const u32 *n, int len, int pos)
{
  int w = pos >> 5, b = pos & 31;
  u32 lo = w < len ? n[w] : 0;
  u32 hi = w + 1 < len ? n[w + 1] : 0;
  return b ? (lo >> b) | (hi << (32 - b)) : lo;
}

static void
dec_init (struct dec *d, float v)
{
  union { float f; u32 u; } x = { v };
  u32 e = (x.u >> 23) & 0xff, m = x.u & 0x7fffff;
  u32 n[9] = { 0 };
  if (e)
    m |= 0x800000;
  else
    e = 1;
  int pos = (int) e - 1, w = pos >> 5, b = pos & 31;
  n[w] |= m << b;
  if (b && w + 1 < 9)
    n[w + 1] |= m >> (32 - b);
  for (int i = 0; i < 5; i++)
    d->frac[i] = n[i];
  d->frac[4] &= (1u << 21) - 1;
  u32 ip[4];
  for (int i = 0; i < 4; i++)
    ip[i] = get_bits (n, 9, 149 + 32 * i);
  /* integer part to decimal */
  char rev[48];
  int nr = 0;
  for (;;)
    {
      int top = 3;
      while (top >= 0 && ip[top] == 0)
	top--;
      if (top < 0)
	break;
      if (top == 0)
	{
	  u32 v32 = ip[0];
	  while (v32)
	    {
	      rev[nr++] = '0' + v32 % 10;
	      v32 /= 10;
	    }
	  break;
	}
      unsigned long long rem = 0;
      for (int i = top; i >= 0; i--)
	{
	  unsigned long long cur = (rem << 32) | ip[i];
	  ip[i] = (u32) (cur / 1000000000u);
	  rem = cur % 1000000000u;
	}
      u32 r = (u32) rem;
      for (int k = 0; k < 9; k++)
	{
	  rev[nr++] = '0' + r % 10;
	  r /= 10;
	}
    }
  while (nr > 1 && rev[nr - 1] == '0')
    nr--;
  if (nr == 0)
    rev[nr++] = '0';
  d->ni = nr;
  for (int i = 0; i < nr; i++)
    d->idig[i] = rev[nr - 1 - i];
}

static int
frac_zero (const struct dec *d)
{
  return !(d->frac[0] | d->frac[1] | d->frac[2] | d->frac[3] | d->frac[4]);
}

static int
frac_digit (struct dec *d)
{
  u32 carry = 0;
  for (int i = 0; i < 5; i++)
    {
      u32 x = d->frac[i];
      u32 lo = (x & 0xffff) * 10 + carry;
      u32 hi = (x >> 16) * 10 + (lo >> 16);
      d->frac[i] = (hi << 16) | (lo & 0xffff);
      carry = hi >> 16;
    }
  int digit = (int) (d->frac[4] >> 21);
  d->frac[4] &= (1u << 21) - 1;
  return digit;
}

/* Round the digit string DIG[0..n) given the next digit and whether any
   nonzero digits follow; returns 1 if a carry ran out of the front.  */
static int
round_digits (char *dig, int n, int next, int sticky)
{
  int up = next > 5 || (next == 5 && (sticky || (n > 0 && (dig[n - 1] - '0') & 1)));
  if (!up)
    return 0;
  for (int i = n - 1; i >= 0; i--)
    {
      if (dig[i] != '9')
	{
	  dig[i]++;
	  return 0;
	}
      dig[i] = '0';
    }
  return 1;
}

/* %f */
static int
fmt_fixed (float v, int prec, char *buf)
{
  struct dec d;
  dec_init (&d, v);
  char dig[64];
  int n = 0;
  for (int i = 0; i < d.ni; i++)
    dig[n++] = d.idig[i];
  for (int i = 0; i < prec; i++)
    dig[n++] = '0' + frac_digit (&d);
  int next = frac_digit (&d);
  int intlen = d.ni;
  if (round_digits (dig, n, next, !frac_zero (&d)))
    {
      memmove (dig + 1, dig, n);
      dig[0] = '1';
      n++;
      intlen++;
    }
  int k = 0;
  for (int i = 0; i < intlen; i++)
    buf[k++] = dig[i];
  if (prec > 0)
    {
      buf[k++] = '.';
      for (int i = intlen; i < n; i++)
	buf[k++] = dig[i];
    }
  return k;
}

/* Significant digits for %e / %g: NSIG digits into DIG, returns the
   decimal exponent.  */
static int
sig_digits (float v, int nsig, char *dig)
{
  struct dec d;
  dec_init (&d, v);
  int n = 0, exp;
  if (v == 0.0f)
    {
      for (int i = 0; i < nsig; i++)
	dig[i] = '0';
      return 0;
    }
  int next;
  if (!(d.ni == 1 && d.idig[0] == '0'))
    {
      exp = d.ni - 1;
      int i = 0;
      for (; i < d.ni && n < nsig; i++)
	dig[n++] = d.idig[i];
      while (n < nsig)
	dig[n++] = '0' + frac_digit (&d);
      if (i < d.ni)
	{
	  next = d.idig[i++] - '0';
	  int sticky = !frac_zero (&d);
	  for (; i < d.ni; i++)
	    if (d.idig[i] != '0')
	      sticky = 1;
	  if (round_digits (dig, n, next, sticky))
	    {
	      dig[0] = '1';
	      exp++;
	    }
	  return exp;
	}
    }
  else
    {
      exp = -1;
      int c;
      while ((c = frac_digit (&d)) == 0)
	exp--;
      dig[n++] = '0' + c;
      while (n < nsig)
	dig[n++] = '0' + frac_digit (&d);
    }
  next = frac_digit (&d);
  if (round_digits (dig, n, next, !frac_zero (&d)))
    {
      dig[0] = '1';
      exp++;
    }
  return exp;
}

static int
fmt_exp (float v, int prec, int upper, char *buf)
{
  char dig[16];
  int e = sig_digits (v, prec + 1, dig);
  int n = 0;
  buf[n++] = dig[0];
  if (prec > 0)
    {
      buf[n++] = '.';
      for (int i = 1; i <= prec; i++)
	buf[n++] = dig[i];
    }
  buf[n++] = upper ? 'E' : 'e';
  buf[n++] = e < 0 ? '-' : '+';
  if (e < 0)
    e = -e;
  if (e < 10)
    buf[n++] = '0';
  n += utoa (e, 10, 0, buf + n);
  return n;
}

int
__lms_format (outfn out, void *ctx, const char *fmt, va_list ap)
{
  int count = 0;
  char buf[72];
  for (; *fmt; fmt++)
    {
      if (*fmt != '%')
	{
	  out (*fmt, ctx);
	  count++;
	  continue;
	}
      struct spec sp = { 0, 0, 0, 0, 0, 0, -1 };
      fmt++;
      for (;; fmt++)
	{
	  if (*fmt == '-') sp.left = 1;
	  else if (*fmt == '+') sp.plus = 1;
	  else if (*fmt == ' ') sp.space = 1;
	  else if (*fmt == '#') sp.alt = 1;
	  else if (*fmt == '0') sp.zero = 1;
	  else break;
	}
      if (*fmt == '*')
	{
	  sp.width = va_arg (ap, int);
	  if (sp.width < 0)
	    {
	      sp.left = 1;
	      sp.width = -sp.width;
	    }
	  fmt++;
	}
      else
	while (*fmt >= '0' && *fmt <= '9')
	  sp.width = sp.width * 10 + (*fmt++ - '0');
      if (*fmt == '.')
	{
	  fmt++;
	  sp.prec = 0;
	  if (*fmt == '*')
	    {
	      sp.prec = va_arg (ap, int);
	      fmt++;
	    }
	  else
	    while (*fmt >= '0' && *fmt <= '9')
	      sp.prec = sp.prec * 10 + (*fmt++ - '0');
	}
      int lng = 0;
      for (;; fmt++)
	{
	  if (*fmt == 'l') lng++;
	  else if (*fmt == 'h' || *fmt == 'z' || *fmt == 't' || *fmt == 'j') ;
	  else if (*fmt == 'L') ;
	  else break;
	}
      if (*fmt == 'j')
	lng = 2;
      char c = *fmt;
      const char *prefix = "";
      int n;
      switch (c)
	{
	case 'd':
	case 'i':
	  {
	    long long v = lng >= 2 ? va_arg (ap, long long) : va_arg (ap, int);
	    unsigned long long u = v < 0 ? -(unsigned long long) v : (unsigned long long) v;
	    prefix = v < 0 ? "-" : sp.plus ? "+" : sp.space ? " " : "";
	    n = (u == 0 && sp.prec == 0) ? 0 : utoa (u, 10, 0, buf);
	    count += emit_padded (out, ctx, &sp, prefix, buf, n);
	    break;
	  }
	case 'u':
	case 'x':
	case 'X':
	case 'o':
	  {
	    unsigned long long u = lng >= 2 ? va_arg (ap, unsigned long long)
				   : va_arg (ap, unsigned int);
	    int base = c == 'o' ? 8 : c == 'u' ? 10 : 16;
	    if (sp.alt && u && base == 16)
	      prefix = c == 'X' ? "0X" : "0x";
	    if (sp.alt && base == 8)
	      prefix = "0";
	    n = (u == 0 && sp.prec == 0) ? 0 : utoa (u, base, c == 'X', buf);
	    count += emit_padded (out, ctx, &sp, prefix, buf, n);
	    break;
	  }
	case 'p':
	  {
	    unsigned int u = (unsigned int) va_arg (ap, void *);
	    n = utoa (u, 16, 0, buf);
	    count += emit_padded (out, ctx, &sp, "0x", buf, n);
	    break;
	  }
	case 'c':
	  buf[0] = (char) va_arg (ap, int);
	  sp.prec = -1;
	  count += emit_padded (out, ctx, &sp, "", buf, 1);
	  break;
	case 's':
	  {
	    const char *s = va_arg (ap, const char *);
	    if (!s)
	      s = "(null)";
	    int l = sp.prec >= 0 ? (int) strnlen (s, sp.prec) : (int) strlen (s);
	    sp.prec = -1;
	    sp.zero = 0;
	    count += emit_padded (out, ctx, &sp, "", s, l);
	    break;
	  }
	case 'f':
	case 'F':
	case 'e':
	case 'E':
	case 'g':
	case 'G':
	  {
	    float v = (float) va_arg (ap, double);
	    int prec = sp.prec < 0 ? 6 : sp.prec > 9 ? 9 : sp.prec;
	    int neg = __builtin_signbit (v);
	    if (neg)
	      v = -v;
	    prefix = neg ? "-" : sp.plus ? "+" : sp.space ? " " : "";
	    if (v != v)
	      {
		memcpy (buf, c >= 'a' ? "nan" : "NAN", 3);
		n = 3;
	      }
	    else if (v > 3.4028235e38f)
	      {
		memcpy (buf, c >= 'a' ? "inf" : "INF", 3);
		n = 3;
	      }
	    else if (c == 'f' || c == 'F')
	      n = fmt_fixed (v, prec, buf);
	    else if (c == 'e' || c == 'E')
	      n = fmt_exp (v, prec, c == 'E', buf);
	    else
	      {
		/* %g: shortest of %e / %f with PREC significant digits.  */
		if (prec == 0)
		  prec = 1;
		char sd[16];
		int e = sig_digits (v, prec, sd);
		if (e < -4 || e >= prec)
		  n = fmt_exp (v, prec - 1, c == 'G', buf);
		else
		  n = fmt_fixed (v, prec - 1 - e, buf);
		if (!sp.alt)
		  {
		    /* strip trailing zeros of the fraction */
		    int epos = n;
		    for (int i = 0; i < n; i++)
		      if (buf[i] == 'e' || buf[i] == 'E')
			epos = i;
		    int dot = -1;
		    for (int i = 0; i < epos; i++)
		      if (buf[i] == '.')
			dot = i;
		    if (dot >= 0)
		      {
			int end = epos;
			while (end > dot + 1 && buf[end - 1] == '0')
			  end--;
			if (end == dot + 1)
			  end = dot;
			memmove (buf + end, buf + epos, n - epos);
			n = end + (n - epos);
		      }
		  }
	      }
	    sp.prec = -1;
	    count += emit_padded (out, ctx, &sp, prefix, buf, n);
	    break;
	  }
	case 'n':
	  *va_arg (ap, int *) = count;
	  break;
	case '%':
	  out ('%', ctx);
	  count++;
	  break;
	case 0:
	  fmt--;
	  break;
	default:
	  out ('%', ctx);
	  out (c, ctx);
	  count += 2;
	  break;
	}
    }
  return count;
}

static void
out_file_fn (int c, void *ctx)
{
  put_unlocked (c, (FILE *) ctx);
}

struct strbuf
{
  char *p;
  size_t left;
};

static void
out_str (int c, void *ctx)
{
  struct strbuf *b = ctx;
  if (b->left > 1)
    {
      *b->p++ = (char) c;
      b->left--;
    }
}

int
vfprintf (FILE *f, const char *fmt, va_list ap)
{
  LOCK ();
  int r = __lms_format (out_file_fn, f, fmt, ap);
  UNLOCK ();
  return r;
}

int
vprintf (const char *fmt, va_list ap)
{
  return vfprintf (stdout, fmt, ap);
}

int
vsnprintf (char *s, size_t n, const char *fmt, va_list ap)
{
  struct strbuf b = { s, n };
  int r = __lms_format (out_str, &b, fmt, ap);
  if (n)
    *b.p = 0;
  return r;
}

int
vsprintf (char *s, const char *fmt, va_list ap)
{
  return vsnprintf (s, 0x7fffffff, fmt, ap);
}

int
printf (const char *fmt, ...)
{
  va_list ap;
  va_start (ap, fmt);
  int r = vfprintf (stdout, fmt, ap);
  va_end (ap);
  return r;
}

int
fprintf (FILE *f, const char *fmt, ...)
{
  va_list ap;
  va_start (ap, fmt);
  int r = vfprintf (f, fmt, ap);
  va_end (ap);
  return r;
}

int
sprintf (char *s, const char *fmt, ...)
{
  va_list ap;
  va_start (ap, fmt);
  int r = vsprintf (s, fmt, ap);
  va_end (ap);
  return r;
}

int
snprintf (char *s, size_t n, const char *fmt, ...)
{
  va_list ap;
  va_start (ap, fmt);
  int r = vsnprintf (s, n, fmt, ap);
  va_end (ap);
  return r;
}
