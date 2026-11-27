/* Parallel tasks (see <ev3/task.h>).  Task slot i is VM object i + 2;
   the linker provides the slot table __lms_tasks and the stubs that run
   fn (arg) and clear the state when the function returns.  */
#include <ev3/task.h>

struct lms_task
{
  void (*volatile fn) (void *);
  void *volatile arg;
  volatile int state;		/* 0 free, 1 running */
  int generation;		/* makes task handles unique across reuse */
};

extern struct lms_task __lms_tasks[];
extern char __lms_ntasks[];	/* absolute symbol: number of slots */

static mutex_t start_lock;

int
task_slots (void)
{
  return (int) __lms_ntasks;
}

task_t
task_start (void (*fn) (void *), void *arg)
{
  int n = task_slots ();
  task_t id = -1;
  mutex_lock (&start_lock);
  for (int i = 0; i < n; i++)
    if (!__lms_tasks[i].state)
      {
	int gen = (__lms_tasks[i].generation + 1) & 0xffffff;
	__lms_tasks[i].generation = gen;
	__lms_tasks[i].fn = fn;
	__lms_tasks[i].arg = arg;
	__lms_tasks[i].state = 1;
	int obj = i + 2;
	__asm__ volatile ("OBJECT_START %0" :: "r" (obj) : "memory");
	id = (i + 1) | (gen << 4);
	break;
      }
  mutex_unlock (&start_lock);
  return id;
}

/* Slot (1..N) of handle T if it still refers to the task it was created
   for, else 0.  */
static int
slot_of (task_t t)
{
  int slot = t & 15;
  if (t < 0 || slot < 1 || slot > task_slots ()
      || __lms_tasks[slot - 1].generation != (t >> 4))
    return 0;
  return slot;
}

int
task_running (task_t t)
{
  int slot = slot_of (t);
  return slot && __lms_tasks[slot - 1].state;
}

void
task_join (task_t t)
{
  while (task_running (t))
    task_yield ();
}

void
task_stop (task_t t)
{
  int slot = slot_of (t);
  if (!slot || slot == task_self () || !__lms_tasks[slot - 1].state)
    return;
  int obj = slot + 1;
  __asm__ volatile ("OBJECT_STOP %0" :: "r" (obj) : "memory");
  __lms_tasks[slot - 1].state = 0;
}
