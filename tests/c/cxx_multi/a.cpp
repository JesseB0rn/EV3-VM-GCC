#include "shapes.h"
#include <cstdio>
int from_a() { Square s(3); return s.twice() + clamp_to(50, 0, 10) + counter(); }
int main()
{
  int a = from_a();
  int b = from_b();
  std::printf("a %d b %d counter %d\n", a, b, counter());
  return 0;
}
