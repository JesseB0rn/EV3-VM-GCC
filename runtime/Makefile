# Runtime libraries for lms-elf-gcc: libgcc.a (compiler support),
# libc.a (C library subset) and libev3.a (EV3 helpers).
ROOT    := $(abspath ..)
PREFIX  ?= $(ROOT)/install
TARGET  := lms-elf
CC      := $(PREFIX)/bin/$(TARGET)-gcc
AR      := $(PREFIX)/bin/$(TARGET)-ar
GCCVER  := $(shell $(CC) -dumpversion 2>/dev/null)
CFLAGS  := -O2 -Wall -ffreestanding -fno-builtin -fno-tree-loop-distribute-patterns \
           -nostdinc -isystem $(CURDIR)/include \
           -isystem $(shell $(CC) -print-file-name=include 2>/dev/null)
OUT     := $(CURDIR)/out

LIBGCC_SRC := libgcc/lmsgcc.c
LIBC_SRC   := $(wildcard libc/*.c) libc/setjmp.s
LIBEV3_SRC := $(wildcard libev3/*.c)

obj = $(patsubst %,$(OUT)/%.o,$(basename $(1)))

all: $(OUT)/libgcc.a $(OUT)/libc.a $(OUT)/libev3.a

$(OUT)/%.o: %.c $(wildcard include/*.h include/ev3/*.h)
	@mkdir -p $(dir $@)
	$(CC) $(CFLAGS) -c $< -o $@

$(OUT)/%.o: %.s
	@mkdir -p $(dir $@)
	$(CC) -c $< -o $@

$(OUT)/libgcc.a: $(call obj,$(LIBGCC_SRC))
	rm -f $@ && $(AR) rcs $@ $^
$(OUT)/libc.a: $(call obj,$(LIBC_SRC))
	rm -f $@ && $(AR) rcs $@ $^
$(OUT)/libev3.a: $(call obj,$(LIBEV3_SRC))
	rm -f $@ && $(AR) rcs $@ $^

install: all
	mkdir -p $(PREFIX)/$(TARGET)/include/ev3 $(PREFIX)/$(TARGET)/lib $(PREFIX)/lib/gcc/$(TARGET)/$(GCCVER)
	cp include/*.h $(PREFIX)/$(TARGET)/include/
	cp include/ev3/*.h $(PREFIX)/$(TARGET)/include/ev3/
	cp $(OUT)/libc.a $(OUT)/libev3.a $(PREFIX)/$(TARGET)/lib/
	cp $(OUT)/libgcc.a $(PREFIX)/lib/gcc/$(TARGET)/$(GCCVER)/

clean:
	rm -rf $(OUT)

.PHONY: all install clean
