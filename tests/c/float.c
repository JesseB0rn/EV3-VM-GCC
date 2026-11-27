/* Single precision floating point (double is float on the LMS VM).  */
#include <stdio.h>
#include <math.h>

static volatile float f[] = { 0.0f, 1.0f, -1.0f, 0.5f, 3.25f, -2.75f, 1000.125f, 1e-3f, 12345.678f };
#define N (int)(sizeof f / sizeof f[0])
static volatile int iv[] = { 0, 1, -1, 1000, -1000, 16777217, -2147483647 - 1, 2147483647 };
static volatile unsigned uv[] = { 0u, 1u, 3000000000u, 4294967295u };

int main(void)
{
  for (int i = 0; i < N; i++)
    {
      float a = f[i];
      printf("%.3f %.3f %.3f %d %d", a + 1.5f, a * a, -a, (int)a, a < 0.5f);
      if (a != 0.0f)
        printf(" %.4f", 1.0f / a);
      printf("\n");
    }
  for (int i = 0; i < 8; i++)
    printf("%.1f\n", (float)iv[i]);
  for (int i = 0; i < 4; i++)
    printf("%.1f %u\n", (float)uv[i], (unsigned)(float)(uv[i] / 2));
  printf("%.4f %.4f %.4f %.4f\n", sqrtf(f[4]), fabsf(f[5]), floorf(f[5]), ceilf(f[5]));
  printf("%.3f %.3f %.3f\n", sinf(0.5f), cosf(0.5f), atan2f(1.0f, -1.0f));
  printf("%.3f %.3f %.3f\n", expf(1.0f), logf(10.0f), powf(2.0f, 10.0f));
  printf("%g %g %g %e\n", 0.0001f, 123456.0f, 1.5f, 31415.9f);
  float nan = f[0] / f[0];
  printf("%d %d %d %d\n", nan == nan, nan != nan, nan < 1.0f, !(nan >= 1.0f));
  return 0;
}
