#!/bin/sh
# Build the lms-elf cross compiler (GCC C front end + LMS backend) and the
# runtime libraries.  Usage: scripts/build-toolchain.sh [--jobs N] [--no-runtime]
#
# Result: install/bin/lms-elf-gcc, lms-elf-g++ and friends.
set -eu

ROOT=$(cd "$(dirname "$0")/.." && pwd)
GCC_VERSION=${GCC_VERSION:-15.2.0}
BUILD=${BUILD:-$ROOT/build}
PREFIX=${PREFIX:-$ROOT/install}
TARGET=lms-elf
JOBS=$(sysctl -n hw.ncpu 2>/dev/null || nproc 2>/dev/null || echo 4)
RUNTIME=1

while [ $# -gt 0 ]; do
  case "$1" in
    --jobs) JOBS=$2; shift ;;
    --no-runtime) RUNTIME=0 ;;
    *) echo "unknown option $1" >&2; exit 1 ;;
  esac
  shift
done

SRC=$BUILD/gcc-$GCC_VERSION
OBJ=$BUILD/gcc-obj

mkdir -p "$BUILD" "$PREFIX/bin" "$PREFIX/$TARGET/bin"

# --- 1. GCC sources ---------------------------------------------------------
if [ ! -d "$SRC" ]; then
  echo ">>> downloading gcc-$GCC_VERSION"
  (cd "$BUILD" && curl -sSLO "https://ftp.gnu.org/gnu/gcc/gcc-$GCC_VERSION/gcc-$GCC_VERSION.tar.xz" \
     && tar xf "gcc-$GCC_VERSION.tar.xz")
fi

# --- 2. Add the LMS target to the GCC tree -----------------------------------
echo ">>> installing the LMS backend into $SRC"
rm -rf "$SRC/gcc/config/lms"
cp -R "$ROOT/gcc/config/lms" "$SRC/gcc/config/lms"

if ! grep -q '| lms \\' "$SRC/config.sub"; then
  sed -i.orig 's/^\([[:space:]]*\)| moxie \\$/\1| lms \\\
\1| moxie \\/' "$SRC/config.sub"
fi
[ -f "$SRC/gcc/config.gcc.pristine" ] || cp "$SRC/gcc/config.gcc" "$SRC/gcc/config.gcc.pristine"
awk '/^moxie-\*-elf\)/ && !done {
       print "lms-*-elf*)"
       print "\ttm_file=\"elfos.h newlib-stdint.h ${tm_file}\""
       print "\tuse_gcc_stdint=provide"
       print "\ttarget_has_targetm_common=no"
       print "\tdefault_use_cxa_atexit=yes"
       print "\tgcc_cv_initfini_array=yes"
       print "\t;;"
       done = 1 }
     { print }' "$SRC/gcc/config.gcc.pristine" > "$SRC/gcc/config.gcc"
if ! grep -q '^lms-\*-\*' "$SRC/libgcc/config.host"; then
  awk '/^moxie-\*-elf \|/ && !done { print "lms-*-*)"; print "\t;;"; done = 1 } { print }' \
    "$SRC/libgcc/config.host" > "$SRC/libgcc/config.host.new"
  mv "$SRC/libgcc/config.host.new" "$SRC/libgcc/config.host"
fi

# --- 3. Assembler, linker and friends -----------------------------------------
for t in as ld ar ranlib objdump run upload; do
  ln -sf "$ROOT/bin/lms-$t" "$PREFIX/bin/$TARGET-$t"
  ln -sf "$ROOT/bin/lms-$t" "$PREFIX/$TARGET/bin/$t"
done

# --- 4. Configure and build GCC ----------------------------------------------
dep() {  # locate a Homebrew prefix for a dependency, if any
  if command -v brew >/dev/null 2>&1; then brew --prefix "$1" 2>/dev/null || true; fi
}
EXTRA=""
for lib in gmp mpfr; do
  p=$(dep $lib); [ -n "$p" ] && EXTRA="$EXTRA --with-$lib=$p"
done
p=$(dep libmpc); [ -n "$p" ] && EXTRA="$EXTRA --with-mpc=$p"

mkdir -p "$OBJ"
if [ ! -f "$OBJ/Makefile" ]; then
  echo ">>> configuring"
  (cd "$OBJ" && "$SRC/configure" \
      --target=$TARGET --prefix="$PREFIX" \
      --enable-languages=c,c++ \
      --with-as="$PREFIX/bin/$TARGET-as" --with-ld="$PREFIX/bin/$TARGET-ld" \
      --without-headers --with-newlib \
      --disable-nls --disable-shared --disable-threads --disable-multilib \
      --disable-bootstrap --disable-lto --disable-plugin --disable-libssp \
      --disable-libquadmath --disable-libatomic --disable-libgomp \
      --disable-werror --disable-gcov --disable-libcc1 --with-system-zlib --enable-host-pie $EXTRA)
fi
echo ">>> building gcc (make -j$JOBS all-gcc)"
(cd "$OBJ" && make -j"$JOBS" all-gcc && make install-gcc)

# --- 5. Runtime libraries -----------------------------------------------------
if [ "$RUNTIME" = 1 ]; then
  echo ">>> building runtime"
  make -C "$ROOT/runtime" PREFIX="$PREFIX" install
fi
echo ">>> done: $PREFIX/bin/$TARGET-gcc"
