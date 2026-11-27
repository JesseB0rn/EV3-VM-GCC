/* Integer arithmetic, shifts, comparisons (signed and unsigned).  */
#include <stdio.h>
#include <stdint.h>

static volatile int32_t vals[] = { 0, 1, -1, 7, -7, 100, -100, 12345, -12345,
                                   2147483647, -2147483647 - 1, 0x55aa55aa, 255, 256, -129 };
#define N (int)(sizeof vals / sizeof vals[0])

__attribute__((noinline)) static int32_t sh_r(int32_t a, int n) { return a >> n; }
__attribute__((noinline)) static uint32_t sh_ru(uint32_t a, int n) { return a >> n; }
__attribute__((noinline)) static int32_t sh_l(int32_t a, int n) { return (int32_t)((uint32_t)a << n); }

int main(void)
{
  uint32_t h = 0;
  for (int i = 0; i < N; i++)
    for (int j = 0; j < N; j++)
      {
        int32_t a = vals[i], b = vals[j];
        uint32_t ua = a, ub = b;
        h = h * 31 + (uint32_t)(a + b);
        h = h * 31 + (uint32_t)(a - b);
        h = h * 31 + (uint32_t)a * (uint32_t)b;
        if (b != 0 && !(a == -2147483647 - 1 && b == -1))
          {
            h = h * 31 + (uint32_t)(a / b);
            h = h * 31 + (uint32_t)(a % b);
          }
        if (ub != 0)
          {
            h = h * 31 + ua / ub;
            h = h * 31 + ua % ub;
          }
        h = h * 31 + (a < b) + 2 * (a <= b) + 4 * (a > b) + 8 * (a >= b) + 16 * (a == b);
        h = h * 31 + (ua < ub) + 2 * (ua <= ub) + 4 * (ua > ub) + 8 * (ua >= ub);
        h = h * 31 + (uint32_t)(a & b) + (uint32_t)(a | b) * 3 + (uint32_t)(a ^ b) * 5;
      }
  printf("hash1 %u\n", h);

  h = 0;
  for (int i = 0; i < N; i++)
    for (int s = 0; s < 32; s++)
      {
        h = h * 31 + (uint32_t)sh_r(vals[i], s);
        h = h * 31 + sh_ru((uint32_t)vals[i], s);
        h = h * 31 + (uint32_t)sh_l(vals[i], s);
      }
  printf("hash2 %u\n", h);

  /* constant shifts */
  int32_t x = vals[8];
  uint32_t ux = (uint32_t)vals[11];
  printf("%d %d %d %d %d\n", x >> 1, x >> 3, x >> 17, x >> 31, x << 5);
  printf("%u %u %u %u\n", ux >> 1, ux >> 4, ux >> 30, ux >> 31);
  printf("%d %d %d\n", (int)(int8_t)vals[12], (int)(int8_t)vals[14], (int)(int16_t)vals[11]);
  printf("%d %d\n", (int)(uint8_t)vals[14], (int)(uint16_t)vals[2]);
  int mn = vals[10];
  printf("%d %d %d\n", mn, mn == -2147483647 - 1, -mn);
  printf("%d %d %d %d\n", x < 0 ? -x : x, x > 5 ? x : 5, x < 5 ? x : 5, vals[3] > vals[4]);
  return 0;
}
