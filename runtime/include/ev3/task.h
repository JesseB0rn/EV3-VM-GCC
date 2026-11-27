/* ev3/task.h - parallel tasks (VM threads).

   Each task runs in its own VMTHREAD object of the image, with its own
   registers and stack; all tasks share the program's memory.  The VM
   switches threads every 200 instructions and whenever a thread waits
   (wait_ms, motor_wait, sound_wait, task_yield, ...).

   The linker reserves task slots when this API is used: 4 by default,
   -mtasks=N (0..7) to change, -mtask-stack=SIZE for the per-task stack
   (default 4k).  Returning from main() or calling exit() in any task stops
   all tasks.

       static void blink(void *arg)
       {
         for (;;) { led_set(LED_GREEN); wait_ms(300); led_set(LED_OFF); wait_ms(300); }
       }

       int main(void)
       {
         task_t t = task_start(blink, 0);
         ...
         task_stop(t);
       }

   Shared data: the VM has no atomic read-modify-write instruction, so
   mutex_t is Lamport's bakery algorithm (plain reads and writes only).
   malloc/free and stdio are already protected internally.  */
#ifndef _EV3_TASK_H
#define _EV3_TASK_H

#include <lms.h>

#ifdef __cplusplus
extern "C" {
#endif
#define TASK_MAX_THREADS 8      /* main + up to 7 tasks */

typedef int task_t;

/* Start FN (ARG) in a free task slot; returns a task handle (> 0) or -1 if
   all slots are busy.  Handles stay unique when a slot is reused.  */
task_t task_start (void (*fn) (void *), void *arg);

/* Wait until task T has finished.  */
void task_join (task_t t);

/* Nonzero while task T runs.  */
int task_running (task_t t);

/* Stop task T immediately (it must not hold a mutex).  */
void task_stop (task_t t);

/* Number of task slots linked into the program.  */
int task_slots (void);

/* Thread number of the caller: 0 for main, 1..N for the task slot.  */
LMS_INLINE int
task_self (void)
{
  int id;
  __asm__ volatile ("MOVE32_32 $tid, %0" : "=r" (id));
  return id;
}

/* Give the rest of the time slice to the other threads.  */
LMS_INLINE void
task_yield (void)
{
  __asm__ volatile ("SLEEP" ::: "memory");
}

typedef struct
{
  volatile int choosing[TASK_MAX_THREADS];
  volatile unsigned number[TASK_MAX_THREADS];
} mutex_t;

#define MUTEX_INITIALIZER { { 0 }, { 0 } }

void mutex_init (mutex_t *m);
void mutex_lock (mutex_t *m);
void mutex_unlock (mutex_t *m);

#ifdef __cplusplus
}
#endif

#endif /* _EV3_TASK_H */
