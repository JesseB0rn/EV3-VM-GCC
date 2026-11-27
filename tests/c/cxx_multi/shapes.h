// Shared header: inline functions, templates and a class with an inline
// virtual function are emitted in every translation unit (COMDAT).
#pragma once
struct Shape
{
  virtual ~Shape() {}
  virtual int area() const { return 0; }
  int twice() const { return 2 * area(); }
};
struct Square : Shape
{
  int s;
  explicit Square(int v) : s(v) {}
  int area() const override { return s * s; }
};
template <typename T> T clamp_to(T v, T lo, T hi) { return v < lo ? lo : v > hi ? hi : v; }
inline int counter() { static int n; return ++n; }
int from_a();
int from_b();
