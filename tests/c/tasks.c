/* Parallel tasks (VM threads): start/join/stop, mutexes, per-thread
   registers and stacks, waits, slot exhaustion, exit with tasks running.  */
#include <stdio.h>
#include <stdlib.h>
#include <ev3/task.h>
#include <ev3/timer.h>

static mutex_t lock = MUTEX_INITIALIZER;
static volatile int shared;
static volatile int unprotected_ok = 1;
static int ids[8];

static void adder(void *arg)
{
  int n = (int) arg;
  for (int i = 0; i < n; i++)
    {
      mutex_lock(&lock);
      int v = shared;            /* read-modify-write spanning many instructions */
      for (volatile int d = 0; d < 3; d++)
        ;
      shared = v + 1;
      mutex_unlock(&lock);
    }
  ids[task_self()] = task_self();
}

static int depth_sum(int d)      /* recursion on the task's own stack */
{
  return d == 0 ? 0 : d + depth_sum(d - 1);
}

struct job { int depth; volatile int result; };

static void recurse(void *arg)
{
  struct job *j = arg;
  j->result = depth_sum(j->depth);
}

static volatile int ticks;

static void spinner(void *arg)
{
  (void) arg;
  for (;;)
    {
      ticks++;
      task_yield();
    }
}

static volatile int order[8], order_n;

static void sleeper(void *arg)
{
  wait_ms((int) arg);
  mutex_lock(&lock);
  order[order_n++] = (int) arg;
  mutex_unlock(&lock);
}

static void allocator(void *arg)
{
  for (int i = 0; i < 20; i++)
    {
      char *p = malloc(16 + i);
      if (!p)
        unprotected_ok = 0;
      for (int k = 0; k < 16; k++)
        p[k] = (char) (int) arg;
      for (int k = 0; k < 16; k++)
        if (p[k] != (char) (int) arg)
          unprotected_ok = 0;
      free(p);
    }
}

int main(void)
{
  printf("slots %d self %d\n", task_slots(), task_self());

  task_t t[4];
  for (int i = 0; i < 3; i++)
    t[i] = task_start(adder, (void *) 300);
  adder((void *) 300);           /* main takes part too */
  for (int i = 0; i < 3; i++)
    task_join(t[i]);
  printf("shared %d ids %d %d %d\n", shared, ids[1], ids[2], ids[3]);

  struct job jobs[3] = { { 10, 0 }, { 20, 0 }, { 30, 0 } };
  for (int i = 0; i < 3; i++)
    t[i] = task_start(recurse, &jobs[i]);
  for (int i = 0; i < 3; i++)
    task_join(t[i]);
  printf("recursion %d %d %d\n", jobs[0].result, jobs[1].result, jobs[2].result);

  t[0] = task_start(sleeper, (void *) 60);
  t[1] = task_start(sleeper, (void *) 20);
  t[2] = task_start(sleeper, (void *) 40);
  for (int i = 0; i < 3; i++)
    task_join(t[i]);
  printf("wake order %d %d %d\n", order[0], order[1], order[2]);

  for (int i = 0; i < 4; i++)
    t[i] = task_start(allocator, (void *) (i + 'a'));
  printf("fifth start %d\n", task_start(allocator, 0));
  for (int i = 0; i < 4; i++)
    task_join(t[i]);
  printf("malloc ok %d\n", unprotected_ok);

  task_t s = task_start(spinner, 0);
  while (ticks < 100)
    task_yield();
  task_stop(s);
  int after = ticks;
  for (int i = 0; i < 50; i++)
    task_yield();
  printf("spinner stopped %d running %d\n", ticks == after, task_running(s));
  task_t a = task_start(recurse, &jobs[0]), b;
  task_join(a);
  b = task_start(spinner, 0);    /* reuses a's slot */
  task_stop(a);                  /* stale handle: must not stop b */
  printf("stale handle ignored %d %d\n", task_running(b), task_running(a));
  task_stop(b);

  task_start(spinner, 0);        /* still running when main returns */
  printf("done\n");
  return 3;
}
