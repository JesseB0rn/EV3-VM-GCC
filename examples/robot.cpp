// C++ example: small RAII wrappers around the EV3 API.
// Motor on port A follows the reflected light of the colour sensor on
// port 1; ENTER quits (the motor stops when its wrapper goes out of scope).
#include <ev3.h>
#include <algorithm>
#include <cstdio>

class Motor
{
  int ports_;

public:
  explicit Motor(int ports) : ports_(ports) { motor_reset(ports_); }
  ~Motor() { motor_off(ports_); }
  Motor(const Motor &) = delete;
  Motor &operator=(const Motor &) = delete;

  void speed(int s) { motor_on(ports_, std::clamp(s, -100, 100)); }
};

class ColorSensor
{
  int port_;

public:
  explicit ColorSensor(int port) : port_(port) {}
  int reflected() const { return color_reflected(port_); }
};

// Exponential moving average with a compile time weight 1/N.
template <int N>
class Smooth
{
  int value_ = 0;
  bool primed_ = false;

public:
  int operator()(int sample)
  {
    value_ = primed_ ? value_ + (sample - value_) / N : sample;
    primed_ = true;
    return value_;
  }
};

int main()
{
  Motor motor(OUT_A);
  ColorSensor sensor(IN_1);
  Smooth<4> smooth;

  while (!button_pressed(BUTTON_ENTER))
    {
      int light = smooth(sensor.reflected());
      motor.speed((light - 50) * 2);
      lcd_clear();
      lcd_select_font(FONT_LARGE);
      lcd_printf(20, 40, "light %d%%", light);
      lcd_update();
      wait_ms(50);
    }
  std::printf("bye\n");
  return 0;
}
