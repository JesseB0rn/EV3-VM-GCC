/* First fit allocator over the heap reserved by the linker
   (__heap_start .. __heap_end, size set with -mheap=).  */
#include <stdlib.h>
#include <string.h>
#include <ev3/task.h>

extern mutex_t __lms_libc_lock;

extern char __heap_start[], __heap_end[];

/* Block header: size of the block including the header, low bit = used.  */
typedef struct { size_t size; } hdr;

static hdr *heap;

static void
init (void)
{
  heap = (hdr *) __heap_start;
  heap->size = (size_t) (__heap_end - __heap_start) & ~(size_t) 7;
}

static void *malloc_unlocked (size_t n);

void *
malloc (size_t n)
{
  mutex_lock (&__lms_libc_lock);
  void *p = malloc_unlocked (n);
  mutex_unlock (&__lms_libc_lock);
  return p;
}

static void *
malloc_unlocked (size_t n)
{
  if (!heap)
    init ();
  if (n == 0)
    n = 1;
  size_t need = (n + sizeof (hdr) + 7) & ~(size_t) 7;
  char *end = __heap_end;
  for (hdr *h = heap; (char *) h < end; h = (hdr *) ((char *) h + (h->size & ~(size_t) 1)))
    {
      if (h->size & 1)
	continue;
      /* Merge following free blocks.  */
      for (;;)
	{
	  hdr *nx = (hdr *) ((char *) h + h->size);
	  if ((char *) nx >= end || (nx->size & 1) || nx->size == 0)
	    break;
	  h->size += nx->size;
	}
      if (h->size >= need)
	{
	  if (h->size - need >= 16)
	    {
	      hdr *rest = (hdr *) ((char *) h + need);
	      rest->size = h->size - need;
	      h->size = need;
	    }
	  h->size |= 1;
	  return h + 1;
	}
      if (h->size == 0)
	break;
    }
  return 0;
}

void
free (void *p)
{
  if (p)
    {
      mutex_lock (&__lms_libc_lock);
      ((hdr *) p - 1)->size &= ~(size_t) 1;
      mutex_unlock (&__lms_libc_lock);
    }
}

void *
calloc (size_t n, size_t m)
{
  size_t t = n * m;
  if (m && t / m != n)
    return 0;
  void *p = malloc (t);
  if (p)
    memset (p, 0, t);
  return p;
}

void *
realloc (void *p, size_t n)
{
  if (!p)
    return malloc (n);
  size_t old = (((hdr *) p - 1)->size & ~(size_t) 1) - sizeof (hdr);
  if (old >= n)
    return p;
  void *q = malloc (n);
  if (q)
    {
      memcpy (q, p, old);
      free (p);
    }
  return q;
}
