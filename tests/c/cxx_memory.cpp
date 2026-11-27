// C++: new/delete, placement and aligned new, move semantics, RAII
// handles, initializer_list, member pointers, references.
#include <cstdio>
#include <cstdint>
#include <cstring>
#include <new>
#include <utility>
#include <algorithm>
#include <initializer_list>

static int live_objects;

struct Counted
{
  int value;
  explicit Counted(int v = 0) : value(v) { live_objects++; }
  Counted(const Counted &o) : value(o.value) { live_objects++; }
  ~Counted() { live_objects--; }
};

template <typename T>
class Owner
{
  T *p_;
public:
  explicit Owner(T *p = nullptr) : p_(p) {}
  Owner(Owner &&o) noexcept : p_(o.p_) { o.p_ = nullptr; }
  Owner &operator=(Owner &&o) noexcept { if (this != &o) { delete p_; p_ = o.p_; o.p_ = nullptr; } return *this; }
  Owner(const Owner &) = delete;
  ~Owner() { delete p_; }
  T *operator->() const { return p_; }
  explicit operator bool() const { return p_ != nullptr; }
};

template <typename T>
class Vector
{
  T *data_ = nullptr;
  int size_ = 0, cap_ = 0;
public:
  Vector() = default;
  Vector(std::initializer_list<T> il) { for (const T &v : il) push(v); }
  ~Vector() { for (int i = 0; i < size_; i++) data_[i].~T(); ::operator delete(data_); }
  void push(const T &v)
  {
    if (size_ == cap_)
      {
        int nc = cap_ ? cap_ * 2 : 2;
        T *nd = static_cast<T *>(::operator new(nc * sizeof(T)));
        for (int i = 0; i < size_; i++) { new (&nd[i]) T(std::move(data_[i])); data_[i].~T(); }
        ::operator delete(data_);
        data_ = nd;
        cap_ = nc;
      }
    new (&data_[size_++]) T(v);
  }
  int size() const { return size_; }
  T &operator[](int i) { return data_[i]; }
  T *begin() { return data_; }
  T *end() { return data_ + size_; }
};

struct alignas(16) Aligned { char bytes[24]; };

struct Machine
{
  int speed = 2;
  int run(int t) { return speed * t; }
  virtual int power(int t) { return t + 1; }
  virtual ~Machine() {}
};
struct Turbo : Machine { int power(int t) override { return t * 100; } };

static void bump(int &r) { r += 5; }
static int &pick(int &a, int &b, bool first) { return first ? a : b; }

int main()
{
  {
    Counted *one = new Counted(7);
    Counted *many = new Counted[5];
    for (int i = 0; i < 5; i++) many[i].value = i * i;
    std::printf("new %d %d live %d\n", one->value, many[4].value, live_objects);
    delete one;
    delete[] many;
  }
  std::printf("live after delete %d\n", live_objects);

  alignas(8) unsigned char buf[sizeof(Counted)];
  Counted *pc = new (buf) Counted(42);
  std::printf("placement %d %d\n", pc->value, (int)((void *)pc == (void *)buf));
  pc->~Counted();

  Aligned *al = new Aligned;
  Aligned *arr = new Aligned[3];
  std::printf("aligned %d %d\n", (int)(((uintptr_t)al & 15) == 0), (int)(((uintptr_t)&arr[1] & 15) == 0));
  delete al;
  delete[] arr;

  Owner<Counted> o1(new Counted(3));
  Owner<Counted> o2(std::move(o1));
  Owner<Counted> o3;
  o3 = std::move(o2);
  std::printf("owner %d %d %d live %d\n", (int)(bool)o1, (int)(bool)o2, o3->value, live_objects);

  Vector<Counted> vc;
  for (int i = 0; i < 9; i++)
    vc.push(Counted(i * 3));
  int s = 0;
  for (Counted &c : vc)
    s += c.value;
  Vector<int> vi = {5, 6, 7, 8};
  std::printf("vector %d %d %d live %d\n", vc.size(), s, vi[2] + vi.size(), live_objects);

  Turbo turbo;
  Machine &m = turbo;
  int (Machine::*run)(int) = &Machine::run;
  int (Machine::*pw)(int) = &Machine::power;
  int Machine::*field = &Machine::speed;
  m.*field = 4;
  std::printf("memptr %d %d %d\n", (m.*run)(5), (m.*pw)(3), turbo.speed);

  int a = 1, b = 2;
  bump(a);
  pick(a, b, false) = 50;
  std::printf("refs %d %d\n", a, b);

  int x = 1, y = 2;
  std::swap(x, y);
  int old = std::exchange(x, 9);
  std::printf("utility %d %d %d %d\n", x, y, old, std::max(3, std::min(10, 7)));
  int nums[] = {9, 3, 7, 1, 8, 2, 6};
  std::sort(nums, nums + 7);
  std::sort(vi.begin(), vi.end(), [](int p, int q) { return p > q; });
  std::printf("sort %d %d %d %d %d\n", nums[0], nums[3], nums[6], vi[0],
              (int)std::count_if(nums, nums + 7, [](int v) { return v % 2; }));
  return 0;
}
