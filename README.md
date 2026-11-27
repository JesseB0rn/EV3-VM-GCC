# EV3-VM-GCC

**A GCC C/C++ compiler, toolchain and debugger for the LEGO® MINDSTORMS® EV3 virtual machine.**

`lms-elf-gcc` and `lms-elf-g++` compile C and C++ straight to **LMS2012 bytecode**, the instruction set
of the virtual machine inside the *stock* EV3 firmware. The output is an
ordinary `.rbf` program: it shows up in the brick's file browser and runs next
to programs made with the LEGO software. You don't need custom firmware, Linux
on the brick or an SD card.

```c
#include <ev3.h>

int main(void)
{
  motor_on(OUT_B | OUT_C, 40);            /* drive until something is close */
  while (ultrasonic_cm(IN_4) > 20.0f)
    wait_ms(10);
  motor_off(OUT_B | OUT_C);

  lcd_clear();
  lcd_printf(10, 50, "reflected: %d%%", color_reflected(IN_1));
  lcd_update();
  sound_tone(50, 880, 300);
  button_wait_press();
  return 0;
}
```

```sh
lms-elf-gcc -O2 robot.c -o robot.rbf
impactor download --run robot.rbf          # USB, Bluetooth or WiFi
```

### Features

* **Full C (C17/C23 via GCC 15.2)** at all optimisation levels: recursion,
  function pointers, structs, `long long`, floats, varargs, `setjmp`, VLAs,
  `malloc`, and inline VM assembly.
* **C++20 without exceptions and RTTI**: classes, virtual and multiple
  inheritance, templates, lambdas, `constexpr`, RAII, global constructors and
  destructors, thread-safe static locals, and `new`/`delete`.
* **EV3 API** (`<ev3.h>`): motors, sensors, display, sound, buttons, LEDs,
  timers and battery. Each call compiles to a single firmware instruction.
* **Parallel tasks** on the VM's own threads (`<ev3/task.h>`): each task
  has its own registers and stack, with mutexes, join and stop.
* **Small C library**: `stdio` (exact `printf`, including floats), `string`,
  `stdlib`, `math`, `ctype` and `setjmp`.
* **EV3 Impactor**: downloads, runs and manages programs over USB, Bluetooth
  or WiFi. It includes a source-level debugger that works both on the brick
  and in a bundled VM simulator.
* **Project template** with a Makefile: `make`, `make sim`, `make run`,
  `make debug`.
* **Tested on hardware**: the compiler's differential test suite passes on a
  real EV3 at -O0, -O1, -O2 and -Os.

---

## Contents

* [Installation](#installation)
* [Writing programs](#writing-programs)
* [C++](#c)
* [Parallel tasks](#parallel-tasks)
* [EV3 Impactor](#ev3-impactor-download-run-debug)
* [How it works](#how-it-works)
* [Testing](#testing)
* [Limitations](#limitations)
* [Repository layout](#repository-layout)
* [License](#license)

## Installation

Requirements:

* A Unix-like host (developed on macOS/arm64; Linux should work)
* A C/C++ compiler, `make`, `curl`
* GMP, MPFR and MPC (`brew install gmp mpfr libmpc`, or
  `apt install libgmp-dev libmpfr-dev libmpc-dev`)
* Python ≥ 3.8

```sh
git clone https://github.com/jesseb0rn/EV3-VM-GCC.git
cd EV3-VM-GCC
scripts/build-toolchain.sh        # downloads GCC 15.2, builds it, installs into ./install
export PATH=$PWD/install/bin:$PWD/bin:$PATH
```

The build takes about 10–20 minutes. Afterwards `install/bin` contains
`lms-elf-gcc`, `lms-elf-g++` and the assembler, linker, archiver,
disassembler and simulator.

For **USB** connections Impactor needs `hidapi`. `bin/impactor` uses this
virtualenv automatically when it exists:

```sh
python3 -m venv build/venv && build/venv/bin/pip install hidapi
```

Bluetooth (`--bt /dev/tty.EV3-SerialPort`) and WiFi (`--wifi`) need no
extra packages.

## Writing programs

### Start a project

```sh
impactor new myrobot              # or: impactor new --cpp myrobot
cd myrobot
make            # build/release/myrobot.rbf
make sim        # run it in the simulator
make run        # download to the brick and start it   (CONN="--bt DEV" / "--wifi")
make debug      # debug build: download, start and debug on the brick
make simdebug   # the same debugger in the simulator
```

Put sources (`*.c`, `*.cpp`) in `src/` and headers in `include/`. On the brick the program
appears in the file browser under `myrobot`.

### The EV3 API

All functions are `static inline` wrappers around firmware bytecodes
(`runtime/include/ev3/*.h`).

| Header | Functions |
|--------|-----------|
| `ev3/motor.h` | `motor_on/off`, `motor_power`, `motor_speed`, `motor_start`, `motor_stop`, `motor_step_power/speed`, `motor_time_power/speed`, `motor_step_sync`, `motor_time_sync`, `motor_wait`, `motor_busy`, `motor_get_count`, `motor_read`, `motor_clear_count`, `motor_polarity` |
| `ev3/sensor.h` | `sensor_read_pct[_mode]`, `sensor_read_si[_mode]`, `sensor_typemode`, `sensor_wait_ready`, `sensor_clear_all`, `touch_pressed`, `color_reflected/ambient/color`, `ultrasonic_cm`, `gyro_angle/rate`, `ir_proximity` |
| `ev3/lcd.h` | `lcd_clear`, `lcd_update`, `lcd_text`, `lcd_printf`, `lcd_pixel`, `lcd_line`, `lcd_rect`, `lcd_fill_rect`, `lcd_circle`, `lcd_fill_circle`, `lcd_select_font`, `lcd_value` |
| `ev3/sound.h` | `sound_tone`, `sound_play`, `sound_stop`, `sound_busy`, `sound_wait` |
| `ev3/button.h` | `button_pressed`, `button_short_press`, `button_long_press`, `button_wait_press`, `led_set` |
| `ev3/timer.h` | `wait_ms`, `timer_ms`, `timer_us` |
| `ev3/system.h` | `battery_voltage`, `battery_level`, `keep_alive`, `ev3_random`, `set_volume` |
| `ev3/task.h` | `task_start`, `task_join`, `task_stop`, `task_running`, `task_self`, `task_yield`, `mutex_lock/unlock` (see [Parallel tasks](#parallel-tasks)) |
| `ev3/debug.h` | `dbg_break`, `dbg_attached` (see [Debugging](#debugging-on-the-brick)) |

Motor `PORTS` arguments are bit masks (`OUT_A | OUT_B`), and `PORT` arguments
are port numbers (`MOTOR_A`…`MOTOR_D`). Sensor ports are `IN_1`…`IN_4`. A
motor plugged into an output also appears as input device `16 + port`.

`printf` goes to the brick's terminal, which is invisible over USB. Use
`lcd_printf` for the screen, or a debug build: Impactor forwards the output of
debug builds.

### Inline VM assembly

Every VM instruction is available from C. In inline assembly, operands print
as VM variables (`$rN`) or constants:

```c
static inline int read_pct(int port)
{
  int v = 0;
  __asm__ volatile ("INPUT_READ 0, %1, 0, -1, %0" : "+r"(v) : "r"(port));
  return (signed char)v;          /* the firmware writes only the low byte */
}
```

### Compiler options

| Option | |
|--------|-|
| `-O0` … `-O3`, `-Os`, `-g`, … | as usual |
| `-mstack=SIZE`, `-mheap=SIZE` | stack and heap reserved in the VM globals (default 16k / 32k) |
| `-mslot=N` | program slot the image runs in (default 1, the user slot) |
| `-mtasks=N`, `-mtask-stack=SIZE` | parallel task slots (0–7; default 4 when `<ev3/task.h>` is used) and their stack size (default 4k) |
| `-Wl,-Map=FILE` | linker map |
| `-Wl,--no-gc-sections` | keep unused functions and data (by default each function and object gets its own section and the linker drops unreferenced ones, roughly halving typical images) |
| `-g` (at link time) | also writes `IMAGE.rbf.dbg` (symbols and line table for the debugger) |

`lms-elf-objdump prog.rbf` disassembles an image, `lms-elf-gcc -S` shows the
generated LMS assembly, and `lms-elf-run [--trace] [--log] prog.rbf` runs it in
the simulator.

## C++

```cpp
#include <ev3.h>
#include <algorithm>

class Motor
{
  int ports_;
public:
  explicit Motor(int ports) : ports_(ports) {}
  ~Motor() { motor_off(ports_); }          // stops when it goes out of scope
  void speed(int s) { motor_on(ports_, std::clamp(s, -100, 100)); }
};

int main()
{
  Motor m(OUT_A);
  while (!button_pressed(BUTTON_ENTER))
    m.speed(color_reflected(IN_1) - 50);
}
```

`lms-elf-g++` compiles C++ (default `-std=gnu++17`, `-std=c++20` works)
with **`-fno-exceptions -fno-rtti` as the default**: there is no unwinder
for the VM, and exceptions are not planned.

What works:

* the whole language apart from `throw`/`try`, `dynamic_cast` and `typeid`,
  including multiple and virtual inheritance, templates, lambdas,
  `constexpr`, pointers to members and `init_priority`
* global constructors and destructors, which run on exit (`__cxa_atexit`), and
  thread-safe static local initialisation (works with parallel tasks)
* `new`/`delete` in all forms (array, sized, aligned, nothrow, placement)
* inline functions, templates and vtables emitted in several files are kept
  once (COMDAT / linkonce)
* the C library and `<ev3.h>`, which are usable from C++ (`extern "C"`)

The standard library is a freestanding subset written for this target:
`<new>`, `<initializer_list>`, `<utility>`, `<type_traits>` (common traits),
`<algorithm>` (`min`/`max`/`clamp`, `sort`, `find`, `count`, `fill`, `copy`,
…), and the C wrappers `<cstdio>`, `<cstdlib>`, `<cstring>`, `<cstdint>`,
`<cstddef>`, `<cmath>`, `<climits>`, `<cfloat>`, `<cctype>`, `<cassert>`,
`<cstdarg>` and `<cinttypes>`. Containers, `std::string` and iostreams are
not included.

## Parallel tasks

```c
#include <ev3.h>
#include <ev3/task.h>

static volatile int light;

static void sensor_task(void *arg)
{
  for (;;) { light = color_reflected(IN_1); wait_ms(20); }
}

static void blink_task(void *arg)
{
  for (;;) { led_set(LED_GREEN); wait_ms(250); led_set(LED_OFF); wait_ms(250); }
}

int main(void)
{
  task_start(sensor_task, 0);
  task_start(blink_task, 0);
  while (!button_pressed(BUTTON_ENTER))
    {
      motor_on(OUT_A, light - 50);
      wait_ms(50);
    }
  return 0;                       /* stops all tasks */
}
```

Tasks are the VM's own threads. The linker adds one extra VMTHREAD object
per task slot (4 by default, set with `-mtasks=`). Each slot has its own
locals, so it gets its own register file and its own stack, while all tasks
share the code and the program's memory. The firmware switches threads every
200 instructions and whenever a thread waits (`wait_ms`, `motor_wait`,
`sound_wait`, `task_yield`, …).

* `task_start(fn, arg)` returns a handle, or -1 when all slots are busy.
  Slots are reused, but a handle stays unique, so a stale handle never
  affects a newer task.
* `task_join`, `task_running`, `task_stop` and `task_self` (0 = `main`).
* `mutex_t` (`mutex_lock`/`mutex_unlock`): the VM has no atomic
  read-modify-write instruction, so mutexes use Lamport's bakery algorithm.
  `malloc`/`free` and `stdio` are protected internally.
* Returning from `main` or calling `exit()` in any task ends the program and
  stops all tasks.
* The debugger names the thread of every halt (`[task 2]`). `info threads`
  lists the slots, and in the simulator also each thread's current location.

See `examples/tasks.c` for a demo that uses a motor, a sensor, the LED and
sound at the same time.

## EV3 Impactor: download, run, debug

`impactor` implements the protocol of LEGO's *EV3 Communication Developer
Kit*: system commands for files, and direct commands (small bytecode programs
the VM runs alongside the user program) for everything else.

```
impactor [--usb | --bt DEVICE | --wifi [IP] | --emulator] COMMAND
```

| Command | |
|---------|-|
| `download IMAGE [--name N] [--run]` | copy to `../prjs/N/N.rbf` (shown in the brick's file browser) |
| `run NAME\|PATH`, `stop` | start or stop the user program |
| `ls [PATH]`, `upload PATH [-o FILE]`, `rm PATH`, `mkdir PATH` | brick file system (fetch data logs, clean up) |
| `info`, `tone` | name, firmware, battery, program status / connection test |
| `debug IMAGE` | download, start and debug a program on the brick |
| `console IMAGE` | show the output of a running debug build |
| `sim IMAGE [--run] [-b LOC] [--sensor PORT=VALUE]` | run or debug in the simulator |
| `new DIR` | create a project from the template |

`--emulator` is a built-in simulated brick that speaks the same protocol. It
is useful for trying Impactor without hardware and for the test suite. Its
state only lasts for one `impactor` invocation.

### Debugging

```
(impactor) break square            # FUNCTION, FILE:LINE or *ADDRESS
(impactor) c
breakpoint: entering 1739 <square+0> at dbgprog.c:10
=>   10  {
(impactor) bt
#0  1739 <square+0> at dbgprog.c:10
#1  1891 <accumulate+64> at dbgprog.c:18
(impactor) p counter
counter = 5 (0x00000005)
(impactor) set counter = 100
```

C++ names are shown demangled (via the host's `c++filt`), and breakpoints
accept them (`break Screen::show`).

Commands: `run`, `continue`, `step`, `next`, `stepi`, `finish`, `pause`
(Ctrl-C), `break`, `delete`, `info b|functions|threads|status`, `print[/x|d|u|f|s|c]`,
`x/N`, `set`, `regs`, `bt`, `list`, `disas`, `kill`, `quit`.

**In the simulator** you get the full set: instruction and line
breakpoints, single stepping, `next`/`finish` and a call stack.

#### Debugging on the brick

The stock firmware cannot pause a program from outside. Its own breakpoints
drop into a monitor that waits for keys on the brick's serial console.
Impactor therefore reads and writes the program's memory and registers with
`MEMORY_READ`/`MEMORY_WRITE` direct commands while it runs. Run control relies
on a small cooperative stub, `<ev3/debug.h>`, which the template links into
`DEBUG=1` builds:

* `impactor debug` holds the program before `main`, so breakpoints can be set
  first.
* `dbg_break(id)` halts the program while a debugger is attached and does
  nothing otherwise. Debug builds also run stand-alone; they wait up to 1.5 s
  at start for a debugger.
* `-finstrument-functions` lets every function entry check for breakpoints
  (up to 8 function entries), `step` (stop at the next function entry) and
  `pause` requests.
* `printf` output is copied into a 1 KiB ring buffer, which the debugger and
  `impactor console` show.

## How it works

### Machine model

The LMS VM is a *memory-to-memory* bytecode machine. Every operand is a
constant, a **local variable** of the running object or a **global variable**
of the program. There are no registers and no pointers. The backend maps C
onto it as follows:

* **One VMTHREAD object holds all the code.** `opCALL` cannot recurse, so a
  call stores the return address (an image offset) in `$lr` and jumps, and a
  return jumps through a computed relative offset (`JR` with a variable
  operand).
* **Registers are locals.** GCC sees 32 general registers `$r0..$r31` plus
  `$fp`, `$lr` and `$sp`. Each is a 4-byte local slot, and the hottest ones
  fit the 1-byte operand encoding. The VM's typed opcodes (`ADD32`, `ADDF`, …)
  decide how a register's bytes are interpreted.
* **C memory is the global area.** A pointer is a byte offset into the
  globals. Memory at a link-time-constant, aligned address is used directly as
  an operand (`@sym`). Everything else goes through
  `opMEMORY_READ`/`opMEMORY_WRITE`, which copy bytes and therefore work at any
  alignment.
* **No data in the image.** The firmware validator rejects anything in the
  code stream that is not an instruction, so the linker generates startup code
  that writes the initialised data. The VM zeroes the globals, which covers
  `.bss`.

### VM quirks handled by the toolchain

All of these were confirmed in the firmware source, and several were also
found on real hardware:

| Quirk | Handling |
|-------|----------|
| The validator range-checks constants per type and rejects `-128`, `-32768` and `0x80000000` (the VM's "NaN" values) | the assembler substitutes reserved locals (`$k80`, `$k8000`, `$kmin`) holding those values |
| The validator requires aligned 16/32-bit variables | registers are 4-aligned; direct operands are used only at known alignment, and the linker re-validates every image |
| `MOVE8_32`/`MOVE16_32` map -128/-32768 to NaN and saturate | extensions are done arithmetically |
| `MOVE32_F` turns `INT_MIN` into NaN | fixed up with `SELECT32` |
| No right shift, no unsigned compare or division | `DIV32` sequences for constant shifts, sign-bit flipping for unsigned compares, `libgcc` for the rest |
| Floats are single precision only | `double` = `long double` = `float` (32 bit) |
| `MATH SIN/COS/…` use degrees | `libm` converts to radians |
| `OUTPUT_GET_COUNT` takes a port number (the PDF says a bit field) | `motor_get_count(port)` |
| Direct-command variables are not cleared, so a `MEMORY_READ` of a stopped program returns stale bytes | Impactor checks the program status in the same command |
| `CREATE_DIR` on an existing folder returns `NO_PERMISSION` | downloads rely on the automatic folder creation |

### Calling convention

* `char` is signed 8 bit, `short` 16, `int`/`long`/pointers 32, `long long`
  64, floats 32; little endian.
* Arguments go in `$r0..$r7`, the rest on the stack; variadic arguments always
  go on the stack. Results come back in `$r0` (`$r0:$r1` for 64-bit values).
  Structs larger than 8 bytes are returned through a hidden pointer.
* `$r0..$r15` and `$lr` are call-clobbered; `$r16..$r31` and `$fp` are
  callee-saved. Callee-saved registers occupy consecutive locals, so a
  prologue saves them with a single `MEMORY_WRITE`.
* The stack grows down from the top of the globals.

## Testing

```sh
python3 tests/run.py                           # compiler: native vs simulator, -O0/-O1/-O2/-Os
python3 tests/impactor/test_impactor.py        # protocol, emulator, debuggers, template
build/venv/bin/python tests/hw_run.py          # compiler test suite on a connected brick
```

* `tests/run.py` compiles every program in `tests/c/` (C, C++ and
  multi-file C++ tests) natively and with `lms-elf-gcc`/`lms-elf-g++`,
  runs the image in the simulator, and compares the output.
* `tests/hw_run.py` does the same on a real EV3, capturing the output through
  the debug stub.
* `examples/hwtest` is an interactive self-test for a motor on port A and a
  colour sensor on port 1. It covers detection, timed and stepped motor moves
  with tacho checks, sound, LCD graphics and a live reflected-light display.

**Status:** verified on an EV3 with firmware V1.09H over USB. All 44 runs of
the test suite (C, C++ and parallel tasks, -O0 to -Os) pass on the brick, and
so do the hardware self-test (medium motor and colour sensor), the tasks
demo and the debugger features (also for C++ programs). Bluetooth and WiFi are implemented from the
protocol specification but have not been tested on hardware yet.

## Limitations

* At most 7 parallel tasks plus `main`. A task stopped with `task_stop`
  must not be holding a mutex. When several tasks halt in the debugger at
  once, the brick debugger follows only one of them.
* Memory accessed through pointers costs about two VM instructions; variables
  the compiler keeps in registers are faster. Variable right shifts and
  unsigned division are library calls.
* Every initialised global costs startup code, which matters for large tables.
* Programs assume they run in the user slot (1), which is where the brick UI
  and Impactor start them (`-mslot=` overrides this).
* The debugger reads symbols and line numbers, but not DWARF type or variable
  information: it prints globals, registers and memory, not locals by name.
* C++ has no exceptions and no RTTI, and the standard library is a small
  freestanding subset (see [C++](#c)).
* No trampolines (taking the address of a nested function).
* The simulator models the firmware services (motors, sensors, display,
  sound, timers) in simplified form.

## Repository layout

| Path | |
|------|-|
| `gcc/config/lms/` | the GCC backend (machine description, target hooks) |
| `scripts/build-toolchain.sh` | downloads and patches GCC 15.2, builds compiler and runtime |
| `tools/lmstools/` | assembler, linker, archiver, disassembler and VM simulator (pure Python) |
| `tools/lmstools/impactor/` | EV3 Impactor: protocol, brick emulator, debugger, project template |
| `bin/` | command wrappers (`impactor`, `lms-as`, `lms-ld`, `lms-run`, …) |
| `runtime/` | `libgcc` replacement, C library, C++ ABI support and headers, EV3 API headers, debug stub |
| `examples/` | example programs (`hello`, `line_follower`, `drive_square`, `tasks`, `robot.cpp`) and the `hwtest` hardware self-test project |
| `tests/` | compiler, Impactor and on-hardware test suites |

## License

GPL-3.0-or-later, see [`LICENSE`](LICENSE). The backend in `gcc/config/lms` is
part of a GCC port and carries GCC's license.

`tools/lmstools/opcodes.json` (opcode numbers and parameter types) was
generated from the tables in LEGO's GPLv2 EV3 firmware sources
([mindboards/ev3sources](https://github.com/mindboards/ev3sources)).
The design follows LEGO's *EV3 Firmware Developer Kit* and *EV3 Communication
Developer Kit*. Those documents belong to LEGO and are not included here.

LEGO® and MINDSTORMS® are trademarks of the LEGO Group, which does not
sponsor, authorise or endorse this project.
