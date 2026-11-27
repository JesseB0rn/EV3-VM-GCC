/* Memory block functions.  Copies go through the 256 byte scratch buffer
   in the VM locals with opMEMORY_READ / opMEMORY_WRITE.  */
#include <string.h>

#define CHUNK 256

static inline void
copy_chunk (char *d, const char *s, size_t n)
{
  __asm__ volatile ("MEMORY_READ __lms_slot, 0, %1, %2, $scr\n\t"
		    "MEMORY_WRITE __lms_slot, 0, %0, %2, $scr"
		    :: "r" (d), "r" (s), "r" (n) : "memory");
}

void *
memcpy (void *dst, const void *src, size_t n)
{
  char *d = dst;
  const char *s = src;
  while (n)
    {
      size_t k = n > CHUNK ? CHUNK : n;
      copy_chunk (d, s, k);
      d += k;
      s += k;
      n -= k;
    }
  return dst;
}

void *
memmove (void *dst, const void *src, size_t n)
{
  char *d = dst;
  const char *s = src;
  if (d <= s || d >= s + n)
    return memcpy (dst, src, n);
  /* Overlapping, destination above source: copy backwards in chunks.  */
  while (n)
    {
      size_t k = n > CHUNK ? CHUNK : n;
      n -= k;
      copy_chunk (d + n, s + n, k);
    }
  return dst;
}

void *
memset (void *dst, int c, size_t n)
{
  char *d = dst;
  if (n == 0)
    return dst;
  d[0] = (char) c;
  size_t done = 1;
  while (done < n)
    {
      size_t k = done;
      if (k > CHUNK)
	k = CHUNK;
      if (k > n - done)
	k = n - done;
      copy_chunk (d + done, d, k);
      done += k;
    }
  return dst;
}

int
memcmp (const void *a, const void *b, size_t n)
{
  const unsigned char *p = a, *q = b;
  for (; n; n--, p++, q++)
    if (*p != *q)
      return *p - *q;
  return 0;
}

void *
memchr (const void *s, int c, size_t n)
{
  const unsigned char *p = s;
  for (; n; n--, p++)
    if (*p == (unsigned char) c)
      return (void *) p;
  return 0;
}
