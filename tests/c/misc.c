/* Struct passing, bitfields, small types, VLAs, constructors, pointer
   initialisers, register pressure.  */
#include <stdio.h>
#include <string.h>
#include <stdint.h>
#include <alloca.h>

struct big { int a[6]; char tag; };
struct pair { short x, y; };
struct bits { unsigned a : 3; signed b : 5; unsigned c : 12; unsigned d : 1; };

static struct big mkbig(int base)
{
  struct big b;
  for (int i = 0; i < 6; i++)
    b.a[i] = base + i * i;
  b.tag = 'T';
  return b;
}

static int sumbig(struct big b, struct pair p, int extra)
{
  int s = extra + p.x * 1000 + p.y;
  for (int i = 0; i < 6; i++)
    s += b.a[i];
  return s + b.tag;
}

static struct pair swap(struct pair p) { struct pair q = { p.y, p.x }; return q; }

static int counter;
__attribute__((constructor)) static void init_counter(void) { counter = 1000; }

static int twice(int x) { return 2 * x; }
static int square(int x) { return x * x; }
struct entry { const char *name; int (*fn)(int); int *slot; };
static int slot_a = 5, slot_b = 9;
static const struct entry table[] = { { "twice", twice, &slot_a }, { "square", square, &slot_b } };

static int vla(int n)
{
  int arr[n];
  for (int i = 0; i < n; i++)
    arr[i] = i * 3;
  char *p = alloca(n + 1);
  memset(p, 'a', n);
  p[n] = 0;
  return arr[n - 1] + (int)strlen(p);
}

__attribute__((noinline)) static int pressure(int a, int b, int c, int d)
{
  int v0 = a + b, v1 = a - b, v2 = a * c, v3 = b * d, v4 = c - d, v5 = c + d, v6 = a ^ d,
      v7 = b | c, v8 = a & d, v9 = v0 * v1, v10 = v2 - v3, v11 = v4 * v5, v12 = v6 + v7,
      v13 = v8 - v9, v14 = v10 + v11, v15 = v12 * v13, v16 = v14 - v15, v17 = v0 + v16,
      v18 = v1 * v17, v19 = v2 + v18, v20 = v3 - v19, v21 = v4 + v20, v22 = v5 * v21,
      v23 = v6 + v22, v24 = v7 - v23, v25 = v8 + v24, v26 = v9 * v25, v27 = v10 + v26,
      v28 = v11 - v27, v29 = v12 + v28, v30 = v13 * v29, v31 = v14 + v30, v32 = v15 - v31,
      v33 = v16 + v32, v34 = v17 * v33, v35 = v18 + v34;
  return v0 + v1 + v2 + v3 + v4 + v5 + v6 + v7 + v8 + v9 + v10 + v11 + v12 + v13 + v14 + v15
         + v16 + v17 + v18 + v19 + v20 + v21 + v22 + v23 + v24 + v25 + v26 + v27 + v28 + v29
         + v30 + v31 + v32 + v33 + v34 + v35 + twice(v35) + v0 * v35;
}

int main(void)
{
  struct big b = mkbig(10);
  struct pair p = { 3, -4 };
  printf("%d\n", sumbig(b, p, 7));
  struct pair q = swap(p);
  printf("%d %d\n", q.x, q.y);

  struct bits bf = { 5, -7, 3000, 1 };
  bf.a += 3;
  bf.b -= 9;
  bf.c ^= 0x555;
  printf("%u %d %u %u %d\n", bf.a, bf.b, bf.c, bf.d, (int)sizeof bf);

  uint8_t u8 = 250;
  int8_t s8 = -100;
  uint16_t u16 = 65000;
  int16_t s16 = -30000;
  for (int i = 0; i < 10; i++)
    {
      u8 += 3;
      s8 -= 7;
      u16 += 100;
      s16 -= 1000;
    }
  printf("%u %d %u %d\n", u8, s8, u16, s16);
  char c = -128;
  unsigned char uc = 128;
  printf("%d %d %d\n", c, uc, (int)(signed char)uc);

  printf("counter %d\n", counter);
  for (int i = 0; i < 2; i++)
    printf("%s(%d) = %d\n", table[i].name, *table[i].slot, table[i].fn(*table[i].slot));
  printf("vla %d %d\n", vla(5), vla(40));
  printf("pressure %d\n", pressure(3, 5, 7, 11));
  long double ld = 1.5L;
  printf("%d\n", (int)(ld * 4));
  return 0;
}
