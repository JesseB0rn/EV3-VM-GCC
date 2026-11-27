#include "shapes.h"
int from_b() { Square s(5); const Shape &r = s; return r.twice() + clamp_to(-4, 0, 10) + counter() * 100; }
