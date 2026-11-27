"""Project template: impactor new DIR."""

import os
import re

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", ".."))

MAKEFILE = r"""# EV3 project "@NAME@" - built with lms-elf-gcc (LMSVM-GCC)
#
#   make                  build build/release/@NAME@.rbf
#   make sim              run it in the simulator
#   make simdebug         debug build in the simulator debugger
#   make download         copy to the brick        (CONN=--bt /dev/tty.EV3-SerialPort,
#   make run              copy and start              --wifi, or USB by default)
#   make debug            debug build, download, start and debug on the brick
#   make console          program output of a running debug build
#   make disasm / clean

PROJECT   ?= @NAME@
TOOLCHAIN ?= @TOOLCHAIN@
IMPACTOR  ?= @IMPACTOR@
CONN      ?=

CC        := $(TOOLCHAIN)lms-elf-gcc
CXX       := $(TOOLCHAIN)lms-elf-g++
OBJDUMP   := $(TOOLCHAIN)lms-elf-objdump

SRCDIR    := src
CFLAGS    := -g -Wall -Wextra -Iinclude
# C++: no exceptions / RTTI (the default for lms-elf-g++)
CXXFLAGS_EXTRA := -std=gnu++20
LDFLAGS   := -g -mstack=16k -mheap=32k
LDLIBS    :=

ifeq ($(DEBUG),1)
BUILD     := build/debug
CFLAGS    += -Og -finstrument-functions -DEV3_DEBUG
LDFLAGS   += -u __lms_debug
else
BUILD     := build/release
CFLAGS    += -O2
endif

CSRCS     := $(wildcard $(SRCDIR)/*.c)
CXXSRCS   := $(wildcard $(SRCDIR)/*.cpp)
OBJS      := $(CSRCS:$(SRCDIR)/%.c=$(BUILD)/%.o) $(CXXSRCS:$(SRCDIR)/%.cpp=$(BUILD)/%.o)
LINK      := $(if $(CXXSRCS),$(CXX),$(CC))
IMAGE     := $(BUILD)/$(PROJECT).rbf

all: $(IMAGE)

$(BUILD)/%.o: $(SRCDIR)/%.c | $(BUILD)
	$(CC) $(CFLAGS) -MMD -MP -c $< -o $@

$(BUILD)/%.o: $(SRCDIR)/%.cpp | $(BUILD)
	$(CXX) $(CFLAGS) $(CXXFLAGS_EXTRA) -MMD -MP -c $< -o $@

$(IMAGE): $(OBJS)
	$(LINK) $(LDFLAGS) $(OBJS) $(LDLIBS) -o $@
	@echo "built $@ ($$(wc -c < $@) bytes)"

$(BUILD):
	mkdir -p $@

sim: $(IMAGE)
	$(IMPACTOR) sim --run $(IMAGE)

simdebug:
	$(MAKE) DEBUG=1
	$(IMPACTOR) sim build/debug/$(PROJECT).rbf

download: $(IMAGE)
	$(IMPACTOR) $(CONN) download $(IMAGE) --name $(PROJECT)

run: $(IMAGE)
	$(IMPACTOR) $(CONN) download $(IMAGE) --name $(PROJECT) --run

stop:
	$(IMPACTOR) $(CONN) stop

debug:
	$(MAKE) DEBUG=1
	$(IMPACTOR) $(CONN) debug build/debug/$(PROJECT).rbf --name $(PROJECT)

console:
	$(IMPACTOR) $(CONN) console build/debug/$(PROJECT).rbf

disasm: $(IMAGE)
	$(OBJDUMP) $(IMAGE)

clean:
	rm -rf build

.PHONY: all sim simdebug download run stop debug console disasm clean

-include $(OBJS:.o=.d)
"""

MAIN_C = r"""/* @NAME@ - EV3 program.  */
#include <ev3.h>
#include <stdio.h>
#ifdef EV3_DEBUG
#include <ev3/debug.h>
#endif

static int counter;

static void show(int n)
{
  lcd_clear();
  lcd_select_font(FONT_LARGE);
  lcd_text(LCD_BLACK, 10, 20, "@NAME@");
  lcd_select_font(FONT_NORMAL);
  lcd_printf(10, 70, "count %d", n);
  lcd_printf(10, 85, "battery %d%%", battery_level());
  lcd_update();
}

int main(void)
{
  led_set(LED_GREEN_PULSE);
  printf("@NAME@ started\n");
  for (counter = 0; counter < 5; counter++)
    {
      show(counter);
#ifdef EV3_DEBUG
      if (counter == 2)
        dbg_break(counter);          /* halts here under "make debug" */
#endif
      sound_tone(20, 440 + 110 * counter, 100);
      wait_ms(500);
    }
  printf("done after %d rounds\n", counter);
  led_set(LED_GREEN);
  return 0;
}
"""

MAIN_CPP = r"""// @NAME@ - EV3 program in C++.
#include <ev3.h>
#include <cstdio>
#ifdef EV3_DEBUG
#include <ev3/debug.h>
#endif

class Led
{
public:
  explicit Led(int pattern) { led_set(pattern); }
  ~Led() { led_set(LED_GREEN); }            // restored when main returns
};

class Screen
{
  const char *title_;

public:
  explicit Screen(const char *title) : title_(title) {}

  void show(int round) const
  {
    lcd_clear();
    lcd_select_font(FONT_LARGE);
    lcd_text(LCD_BLACK, 10, 20, title_);
    lcd_select_font(FONT_NORMAL);
    lcd_printf(10, 70, "count %d", round);
    lcd_printf(10, 85, "battery %d%%", battery_level());
    lcd_update();
  }
};

template <int Base, int Step>
struct Scale
{
  static constexpr int note(int i) { return Base + Step * i; }
};

int main()
{
  Led led(LED_GREEN_PULSE);
  Screen screen("@NAME@");
  std::printf("@NAME@ started\n");
  for (int round = 0; round < 5; round++)
    {
      screen.show(round);
#ifdef EV3_DEBUG
      if (round == 2)
        dbg_break(round);                   // halts here under "make debug"
#endif
      sound_tone(20, Scale<440, 110>::note(round), 100);
      wait_ms(500);
    }
  std::printf("done after 5 rounds\n");
  return 0;
}
"""

README = r"""# @NAME@

An EV3 program in C, built with lms-elf-gcc (LMSVM-GCC).

    make            # build build/release/@NAME@.rbf
    make sim        # run in the simulator
    make simdebug   # simulator debugger (break main, step, print counter, ...)
    make run        # copy to the brick and start (USB; CONN="--bt DEV" / "--wifi")
    make debug      # debug on the brick (dbg_break, function breakpoints, console)

Sources (`*.c` and `*.cpp`) go into src/, headers into include/.  The EV3
API is in <ev3.h>.  C++ is compiled without exceptions and RTTI.
"""

GITIGNORE = "build/\n"


def create(directory, name=None, cpp=False):
    name = name or os.path.basename(os.path.abspath(directory))
    if not re.match(r"^[A-Za-z0-9_-]+$", name):
        raise ValueError("project name must be letters, digits, _ or -: %r" % name)
    if os.path.exists(directory) and os.listdir(directory):
        raise OSError("%s exists and is not empty" % directory)
    toolchain = os.path.join(ROOT, "install", "bin") + "/"
    if not os.path.exists(toolchain + "lms-elf-gcc"):
        toolchain = ""               # use lms-elf-gcc from PATH
    impactor = os.path.join(ROOT, "bin", "impactor")
    subst = lambda s: (s.replace("@NAME@", name).replace("@TOOLCHAIN@", toolchain)
                       .replace("@IMPACTOR@", impactor))
    os.makedirs(os.path.join(directory, "src"), exist_ok=True)
    os.makedirs(os.path.join(directory, "include"), exist_ok=True)
    files = {"Makefile": MAKEFILE, "README.md": README, ".gitignore": GITIGNORE}
    if cpp:
        files["src/main.cpp"] = MAIN_CPP
    else:
        files["src/main.c"] = MAIN_C
    for rel, text in files.items():
        with open(os.path.join(directory, rel), "w") as f:
            f.write(subst(text))
    return os.path.abspath(directory)
