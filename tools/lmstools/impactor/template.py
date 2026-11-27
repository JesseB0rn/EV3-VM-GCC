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
OBJDUMP   := $(TOOLCHAIN)lms-elf-objdump

SRCDIR    := src
CFLAGS    := -g -Wall -Wextra -Iinclude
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

SRCS      := $(wildcard $(SRCDIR)/*.c)
OBJS      := $(SRCS:$(SRCDIR)/%.c=$(BUILD)/%.o)
IMAGE     := $(BUILD)/$(PROJECT).rbf

all: $(IMAGE)

$(BUILD)/%.o: $(SRCDIR)/%.c | $(BUILD)
	$(CC) $(CFLAGS) -MMD -MP -c $< -o $@

$(IMAGE): $(OBJS)
	$(CC) $(LDFLAGS) $(OBJS) $(LDLIBS) -o $@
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

README = r"""# @NAME@

An EV3 program in C, built with lms-elf-gcc (LMSVM-GCC).

    make            # build build/release/@NAME@.rbf
    make sim        # run in the simulator
    make simdebug   # simulator debugger (break main, step, print counter, ...)
    make run        # copy to the brick and start (USB; CONN="--bt DEV" / "--wifi")
    make debug      # debug on the brick (dbg_break, function breakpoints, console)

Sources go into src/, headers into include/.  The EV3 API is in <ev3.h>.
"""

GITIGNORE = "build/\n"


def create(directory, name=None):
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
    files = {"Makefile": MAKEFILE, "src/main.c": MAIN_C, "README.md": README,
             ".gitignore": GITIGNORE}
    for rel, text in files.items():
        with open(os.path.join(directory, rel), "w") as f:
            f.write(subst(text))
    return os.path.abspath(directory)
