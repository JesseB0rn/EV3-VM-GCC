/* 64 bit integer arithmetic.  */
#include <stdio.h>
#include <stdint.h>

static volatile int64_t v[] = { 0, 1, -1, 3, -3, 1000000007LL, -1000000007LL,
  0x123456789abcdefLL, -0x123456789abcdefLL, 0x7fffffffffffffffLL, 4294967296LL, 4294967295LL };
#define N (int)(sizeof v / sizeof v[0])

int main(void)
{
  uint64_t h = 0;
  for (int i = 0; i < N; i++)
    for (int j = 0; j < N; j++)
      {
        int64_t a = v[i], b = v[j];
        h = h * 1099511628211ULL + (uint64_t)(a + b);
        h = h * 1099511628211ULL + (uint64_t)(a - b);
        h = h * 1099511628211ULL + (uint64_t)a * (uint64_t)b;
        if (b)
          {
            h = h * 1099511628211ULL + (uint64_t)(a / b);
            h = h * 1099511628211ULL + (uint64_t)(a % b);
            h = h * 1099511628211ULL + (uint64_t)a / (uint64_t)b;
          }
        h = h * 1099511628211ULL + (a < b) + 2 * ((uint64_t)a < (uint64_t)b) + 4 * (a == b);
      }
  printf("%llu\n", (unsigned long long)h);
  for (int s = 0; s < 64; s += 7)
    printf("%lld %llu %lld\n", (long long)(v[7] >> s), (unsigned long long)((uint64_t)v[8] >> s),
           (long long)((uint64_t)v[7] << s));
  printf("%lld %lld\n", (long long)v[9], (long long)-v[9]);
  printf("%llx %llX\n", (unsigned long long)v[7], (unsigned long long)v[8]);
  return 0;
}
