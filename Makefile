# Convenience targets.  The real work is done by scripts/build-toolchain.sh.
PREFIX ?= $(CURDIR)/install

all: toolchain

toolchain:
	scripts/build-toolchain.sh

# Re-sync the backend into the GCC tree and rebuild the compiler only.
gcc:
	cp gcc/config/lms/* build/gcc-15.2.0/gcc/config/lms/
	$(MAKE) -C build/gcc-obj all-gcc
	$(MAKE) -C build/gcc-obj install-gcc

runtime:
	$(MAKE) -C runtime PREFIX=$(PREFIX) install

test:
	python3 tests/run.py

EXAMPLES := $(patsubst examples/%.c,build/examples/%.rbf,$(wildcard examples/*.c)) \
            $(patsubst examples/%.cpp,build/examples/%.rbf,$(wildcard examples/*.cpp))

examples: $(EXAMPLES)

build/examples/%.rbf: examples/%.c
	@mkdir -p build/examples
	$(PREFIX)/bin/lms-elf-gcc -O2 -Wall $< -o $@

build/examples/%.rbf: examples/%.cpp
	@mkdir -p build/examples
	$(PREFIX)/bin/lms-elf-g++ -O2 -Wall -std=gnu++20 $< -o $@

.PHONY: all toolchain gcc runtime test examples
