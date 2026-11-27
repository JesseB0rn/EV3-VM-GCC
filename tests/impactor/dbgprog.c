/* Program used by the Impactor debugger tests.  */
#include <stdio.h>
#include <ev3/debug.h>

int counter = 5;
float ratio = 1.5f;
char message[16] = "hello";

static int square(int x)
{
  return x * x;
}

int accumulate(int n)
{
  int sum = 0;
  for (int i = 1; i <= n; i++)
    sum += square(i);
  return sum;
}

int main(void)
{
  printf("start\n");
  counter = accumulate(3);
  dbg_break(7);
  printf("counter=%d\n", counter);
  counter += accumulate(2);
  printf("final=%d\n", counter);
  printf("%s %.1f\n", message, ratio);
  return counter;
}
