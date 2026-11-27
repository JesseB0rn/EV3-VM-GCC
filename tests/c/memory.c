/* Pointers, arrays, structs, strings, malloc.  */
#include <stdio.h>
#include <string.h>
#include <stdlib.h>
#include <stdint.h>

struct point { int16_t x; int8_t tag; int32_t y; };
struct __attribute__((packed)) packed { char c; int32_t v; short s; };

static struct point pts[5] = { {1, 'a', 10}, {2, 'b', 20}, {-3, 'c', -30} };
static const char *names[] = { "alpha", "beta", "gamma" };
static char buffer[64];
static struct packed pk = { 'z', 0x11223344, -5 };

static struct point make(int x, int y) { struct point p = { (int16_t)x, 'q', y }; return p; }

static int cmp(const void *a, const void *b) { return *(const int *)a - *(const int *)b; }

int main(void)
{
  int sum = 0;
  for (int i = 0; i < 5; i++)
    sum += pts[i].x * 100 + pts[i].y + pts[i].tag;
  printf("sum %d\n", sum);
  struct point p = make(7, 70), q;
  q = p;
  q.x++;
  printf("%d %c %d / %d\n", q.x, q.tag, q.y, p.x);
  strcpy(buffer, names[1]);
  strcat(buffer, "-");
  strcat(buffer, names[2]);
  printf("%s %d %d\n", buffer, (int)strlen(buffer), strcmp(names[0], names[1]) < 0);
  printf("%s\n", strstr(buffer, "gam"));
  pk.v += 1;
  printf("%c %x %d\n", pk.c, pk.v, pk.s);
  int *a = malloc(10 * sizeof *a);
  for (int i = 0; i < 10; i++)
    a[i] = (i * 7919) % 31;
  qsort(a, 10, sizeof *a, cmp);
  for (int i = 0; i < 10; i++)
    printf("%d ", a[i]);
  printf("\n");
  char *big = calloc(1000, 1);
  memset(big, 'x', 999);
  memmove(big + 1, big, 500);
  big[3] = 0;
  printf("%s %d\n", big, (int)strlen(big + 4));
  free(big);
  free(a);
  char local[40];
  snprintf(local, sizeof local, "[%5d|%-4s|%04x|%+d]", 42, "ab", 0xbeef, 7);
  printf("%s\n", local);
  uint8_t bytes[8] = { 1, 2, 3, 4, 5, 6, 7, 8 };
  uint32_t w;
  memcpy(&w, bytes + 1, 4);
  printf("%08x\n", w);
  return 0;
}
