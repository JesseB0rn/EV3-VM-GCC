# Runtime libraries for lms-elf-gcc: libgcc.a (compiler support),
# libc.a (C library subset) and libev3.a (EV3 helpers).
ROOT    := $(abspath ..)
PREFIX  ?= $(ROOT)/install
TARGET  := lms-elf
CC      := $(PREFIX)/bin/$(TARGET)-gcc
CXX     := $(PREFIX)/bin/$(TARGET)-g++
AR      := $(PREFIX)/bin/$(TARGET)-ar
GCCVER  := $(shell $(CC) -dumpversion 2>/dev/null)
CFLAGS  := -O2 -Wall -ffreestanding -fno-builtin -fno-tree-loop-distribute-patterns \
           -ffunction-sections -fdata-sections \
           -nostdinc -isystem $(CURDIR)/include \
           -isystem $(shell $(CC) -print-file-name=include 2>/dev/null)
CXXFLAGS := -O2 -Wall -ffreestanding -fno-exceptions -fno-rtti \
           -ffunction-sections -fdata-sections \
           -nostdinc -nostdinc++ -isystem $(CURDIR)/include/c++ -isystem $(CURDIR)/include \
           -isystem $(shell $(CC) -print-file-name=include 2>/dev/null)
OUT     := $(CURDIR)/out

LIBGCC_SRC := libgcc/lmsgcc.c
LIBC_SRC   := $(wildcard libc/*.c) libc/setjmp.s
LIBEV3_SRC := $(wildcard libev3/*.c)
LIBCXX_SRC := $(wildcard libcxx/*.cc)

obj = $(patsubst %,$(OUT)/%.o,$(basename $(1)))

all: $(OUT)/libgcc.a $(OUT)/libc.a $(OUT)/libev3.a $(OUT)/libm.a $(OUT)/libstdc++.a

$(OUT)/%.o: %.c $(wildcard include/*.h include/ev3/*.h)
	@mkdir -p $(dir $@)
	$(CC) $(CFLAGS) -c $< -o $@

$(OUT)/%.o: %.cc $(wildcard include/*.h include/ev3/*.h include/c++/*)
	@mkdir -p $(dir $@)
	$(CXX) $(CXXFLAGS) -c $< -o $@

$(OUT)/%.o: %.s
	@mkdir -p $(dir $@)
	$(CC) -c $< -o $@

$(OUT)/libgcc.a: $(call obj,$(LIBGCC_SRC))
	rm -f $@ && $(AR) rcs $@ $^
$(OUT)/libc.a: $(call obj,$(LIBC_SRC))
	rm -f $@ && $(AR) rcs $@ $^
$(OUT)/libev3.a: $(call obj,$(LIBEV3_SRC))
	rm -f $@ && $(AR) rcs $@ $^
# g++ links -lm: the math functions live in libc; libm is an alias.
$(OUT)/libm.a: $(OUT)/libc/math.o
	rm -f $@ && $(AR) rcs $@ $^
# C++ ABI support (operator new/delete, guards, __cxa_atexit); g++ links it
# as -lstdc++.
$(OUT)/libstdc++.a: $(call obj,$(LIBCXX_SRC))
	rm -f $@ && $(AR) rcs $@ $^

install: all
	mkdir -p $(PREFIX)/$(TARGET)/include/ev3 $(PREFIX)/$(TARGET)/lib $(PREFIX)/lib/gcc/$(TARGET)/$(GCCVER)
	cp include/*.h $(PREFIX)/$(TARGET)/include/
	cp include/ev3/*.h $(PREFIX)/$(TARGET)/include/ev3/
	cp $(OUT)/libc.a $(OUT)/libev3.a $(OUT)/libm.a $(OUT)/libstdc++.a $(PREFIX)/$(TARGET)/lib/
	mkdir -p $(PREFIX)/$(TARGET)/include/c++/$(GCCVER)
	cp include/c++/* $(PREFIX)/$(TARGET)/include/c++/$(GCCVER)/
	cp $(OUT)/libgcc.a $(PREFIX)/lib/gcc/$(TARGET)/$(GCCVER)/

clean:
	rm -rf $(OUT)

.PHONY: all install clean
