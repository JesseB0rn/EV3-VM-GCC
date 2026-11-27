/* Computed goto, -g, conversions between 64 bit and float, unsigned
   arithmetic corner cases.  */
#include <stdio.h>
#include <stdint.h>

static int interp(const unsigned char *code)
{
  static void *ops[] = { &&op_push, &&op_add, &&op_mul, &&op_end };
  int stack[16], sp = 0, pc = 0;
#define NEXT goto *ops[code[pc++]]
  NEXT;
op_push: stack[sp++] = code[pc++]; NEXT;
op_add: sp--; stack[sp - 1] += stack[sp]; NEXT;
op_mul: sp--; stack[sp - 1] *= stack[sp]; NEXT;
op_end: return stack[0];
}

static volatile float fv[] = { 0.0f, 1.0f, 3e9f, 1.5e18f, -7.25f, -4e12f };
static volatile int64_t lv[] = { 0, 1, -1, 1000000000000LL, -123456789012345LL, 0x7fffffffffffffffLL };

int main(void)
{
  static const unsigned char prog[] = { 0, 6, 0, 7, 2, 0, 8, 1, 3 };
  printf("%d\n", interp(prog));
  for (int i = 0; i < 6; i++)
    printf("%lld %.6g\n", (long long)fv[i], (float)lv[i]);
  for (int i = 0; i < 4; i++)
    printf("%llu\n", (unsigned long long)fv[i]);
  volatile uint32_t u = 0xfffffff0u;
  printf("%u %u %u %u\n", u / 3, u % 7, u / 0x80000001u, u >> 28);
  volatile uint16_t h = 65535;
  volatile uint8_t b = 255;
  printf("%u %u %d\n", (unsigned)(h + 1), (unsigned)(uint8_t)(b + 1), (int)(int16_t)h);
  return 0;
}
