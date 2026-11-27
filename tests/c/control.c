/* Calls, recursion, function pointers, switch tables, varargs, setjmp.  */
#include <stdio.h>
#include <stdarg.h>
#include <setjmp.h>

static int fib(int n) { return n < 2 ? n : fib(n - 1) + fib(n - 2); }

static int ack(int m, int n)
{
  if (m == 0) return n + 1;
  if (n == 0) return ack(m - 1, 1);
  return ack(m - 1, ack(m, n - 1));
}

static int add(int a, int b) { return a + b; }
static int mul(int a, int b) { return a * b; }
static int (*ops[])(int, int) = { add, mul };

static const char *kind(int x)
{
  switch (x)
    {
    case 0: return "zero";
    case 1: return "one";
    case 2: return "two";
    case 3: return "three";
    case 4: return "four";
    case 5: return "five";
    case 6: return "six";
    case 10: return "ten";
    default: return "many";
    }
}

static int sum(int n, ...)
{
  va_list ap;
  va_start(ap, n);
  int s = 0;
  for (int i = 0; i < n; i++)
    s += va_arg(ap, int);
  va_end(ap);
  return s;
}

static int many(int a, int b, int c, int d, int e, int f, int g, int h, int i, int j, int k)
{
  return a + 2 * b + 3 * c + 4 * d + 5 * e + 6 * f + 7 * g + 8 * h + 9 * i + 10 * j + 11 * k;
}

static jmp_buf jb;
static void thrower(int depth) { if (depth == 0) longjmp(jb, 42); thrower(depth - 1); }

int main(void)
{
  printf("fib %d ack %d\n", fib(15), ack(2, 3));
  printf("%d %d\n", ops[0](3, 4), ops[1](3, 4));
  for (int i = 0; i < 12; i += 1)
    printf("%s ", kind(i));
  printf("\n");
  printf("%d %d\n", sum(3, 1, 2, 3), sum(6, 10, 20, 30, 40, 50, 60));
  printf("%d\n", many(1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11));
  int r = setjmp(jb);
  if (r == 0)
    thrower(5);
  printf("setjmp %d\n", r);
  int x = 0;
  for (int i = 0; i < 100; i++)
    {
      if (i % 3 == 0) continue;
      if (i > 50) break;
      x += i;
    }
  int y = 0;
  do y += 3; while (y < 20);
  printf("%d %d\n", x, y);
  return 7;
}
