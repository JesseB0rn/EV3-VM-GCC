/* Lamport's bakery mutex: mutual exclusion for up to TASK_MAX_THREADS VM
   threads using only plain reads and writes (each VM instruction is atomic
   with respect to thread switches, but there is no read-modify-write).  */
#include <ev3/task.h>

extern char __lms_ntasks[];

void
mutex_init (mutex_t *m)
{
  for (int i = 0; i < TASK_MAX_THREADS; i++)
    {
      m->choosing[i] = 0;
      m->number[i] = 0;
    }
}

void
mutex_lock (mutex_t *m)
{
  int n = (int) __lms_ntasks + 1;
  if (n == 1)
    return;			/* single threaded program */
  int me = task_self ();
  m->choosing[me] = 1;
  unsigned max = 0;
  for (int j = 0; j < n; j++)
    if (m->number[j] > max)
      max = m->number[j];
  m->number[me] = max + 1;
  m->choosing[me] = 0;
  for (int j = 0; j < n; j++)
    {
      if (j == me)
	continue;
      while (m->choosing[j])
	task_yield ();
      for (;;)
	{
	  unsigned nj = m->number[j];
	  if (!nj || nj > m->number[me] || (nj == m->number[me] && j > me))
	    break;
	  task_yield ();
	}
    }
}

void
mutex_unlock (mutex_t *m)
{
  if ((int) __lms_ntasks == 0)
    return;
  m->number[task_self ()] = 0;
}

/* The C library's own lock (malloc, stdio).  */
mutex_t __lms_libc_lock;
