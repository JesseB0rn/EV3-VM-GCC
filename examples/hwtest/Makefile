# EV3 project "hwtest" - built with lms-elf-gcc (LMSVM-GCC)
#
#   make                  build build/release/hwtest.rbf
#   make sim              run it in the simulator
#   make simdebug         debug build in the simulator debugger
#   make download         copy to the brick        (CONN=--bt /dev/tty.EV3-SerialPort,
#   make run              copy and start              --wifi, or USB by default)
#   make debug            debug build, download, start and debug on the brick
#   make console          program output of a running debug build
#   make disasm / clean

PROJECT   ?= hwtest
TOOLCHAIN ?= $(abspath ../../install/bin)/
IMPACTOR  ?= $(abspath ../../bin/impactor)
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
