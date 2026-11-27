// C++: classes, inheritance (multiple, virtual), operators, templates,
// lambdas, RAII, static locals, global constructor order.
#include <cstdio>
#include <cstdint>
#include <cstring>

static int log_pos;
static char log_buf[256];
static void note(const char *s)
{
  for (; *s && log_pos < 255; s++)
    log_buf[log_pos++] = *s;
}

struct Tracer
{
  const char *name;
  Tracer(const char *n) : name(n) { note("+"); note(n); }
  ~Tracer() { note("-"); note(name); }
};

Tracer late __attribute__((init_priority(2000))) ("late");
Tracer early __attribute__((init_priority(1000))) ("early");

struct Animal
{
  virtual ~Animal() {}
  virtual const char *sound() const = 0;
  virtual int legs() const { return 4; }
};
struct Dog : Animal { const char *sound() const override { return "woof"; } };
struct Bird : Animal
{
  const char *sound() const override { return "tweet"; }
  int legs() const override { return 2; }
};

// multiple and virtual inheritance (this-adjusting thunks)
struct A { int a = 1; virtual int fa() { return a; } virtual ~A() {} };
struct B { int b = 2; virtual int fb() { return b * 10; } virtual ~B() {} };
struct C : A, B { int c = 3; int fa() override { return a + c; } int fb() override { return b + c * 100; } };
struct VBase { int v = 7; virtual int get() { return v; } virtual ~VBase() {} };
struct L : virtual VBase { int l = 1; };
struct R : virtual VBase { int r = 2; int get() override { return v * 2; } };
struct D : L, R { int d = 3; };

struct Vec
{
  int x, y;
  constexpr Vec operator+(const Vec &o) const { return {x + o.x, y + o.y}; }
  constexpr Vec operator*(int k) const { return {x * k, y * k}; }
  bool operator==(const Vec &o) const { return x == o.x && y == o.y; }
  Vec &operator+=(const Vec &o) { x += o.x; y += o.y; return *this; }
};

template <typename T, int N>
struct Ring
{
  T data[N] = {};
  int head = 0, count = 0;
  void push(T v) { data[(head + count) % N] = v; if (count < N) count++; else head = (head + 1) % N; }
  T sum() const { T s = 0; for (int i = 0; i < count; i++) s += data[(head + i) % N]; return s; }
};

template <typename T> constexpr T square(T x) { return x * x; }
template <> constexpr int square<int>(int x) { return x * x + 0; }

template <typename... Ts> constexpr int count_args(Ts...) { return sizeof...(Ts); }
template <typename T> T sum_all(T v) { return v; }
template <typename T, typename... Ts> T sum_all(T v, Ts... rest) { return v + sum_all(rest...); }

constexpr int fib(int n) { return n < 2 ? n : fib(n - 1) + fib(n - 2); }
static_assert(fib(10) == 55, "constexpr");

namespace geo { namespace detail { inline int scale = 3; } int scaled(int v) { return v * detail::scale; } }

enum class Color : uint8_t { Red = 1, Green = 2, Blue = 4 };
constexpr Color operator|(Color a, Color b) { return Color(uint8_t(a) | uint8_t(b)); }

static int next_id()
{
  static int id = []() { note("[init]"); return 100; }();
  return id++;
}

template <typename F> int apply_twice(F f, int v) { return f(f(v)); }

int main()
{
  Dog dog;
  Bird bird;
  Animal *zoo[] = {&dog, &bird, &dog};
  int legs = 0;
  for (Animal *a : zoo)
    {
      std::printf("%s ", a->sound());
      legs += a->legs();
    }
  std::printf("legs %d\n", legs);

  C c;
  A *pa = &c;
  B *pb = &c;
  std::printf("mi %d %d %d\n", pa->fa(), pb->fb(), (int)((char *)pb - (char *)pa > 0));
  D d;
  VBase *vb = &d;
  L *pl = &d;
  std::printf("vi %d %d %d\n", vb->get(), pl->v, d.l + d.r + d.d);

  constexpr Vec v = Vec{1, 2} + Vec{3, 4} * 2;
  Vec w = v;
  w += Vec{1, 1};
  std::printf("vec %d %d %d\n", w.x, w.y, (int)(v == Vec{7, 10}));

  Ring<int, 4> r;
  for (int i = 1; i <= 6; i++)
    r.push(i * i);
  Ring<float, 3> rf;
  rf.push(0.5f); rf.push(1.25f);
  std::printf("ring %d %.2f\n", r.sum(), rf.sum());

  std::printf("tmpl %d %.2f %d %d %lld\n", square(7), square(1.5f), count_args(1, 'a', 2.0f, "x"),
              sum_all(1, 2, 3, 4), (long long)sum_all(10000000000LL, 5LL));
  std::printf("ns %d color %d fib %d\n", geo::scaled(14), (int)(Color::Red | Color::Blue), fib(15));

  int base = 5;
  auto add = [base](int x) { return x + base; };
  auto mul = [&base](int x) { return x * base; };
  base = 10;
  std::printf("lambda %d %d %d\n", add(1), mul(2), apply_twice([](int x) { return x * 3; }, 2));

  {
    Tracer t1("a");
    Tracer t2("b");
  }
  std::printf("static %d %d %d\n", next_id(), next_id(), next_id());
  std::printf("log %s\n", log_buf);
  return 0;
}
