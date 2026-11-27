"""EV3 Impactor - download, run and debug LMS programs on a LEGO MINDSTORMS EV3.

Connection options (before the command):  --usb (default), --bt DEVICE,
--wifi [IP], --emulator (built-in brick emulator, for testing).
"""

import argparse
import os
import sys
import time

from . import ev3com
from .ev3com import EV3Error
from .debugger import Debugger, DebugInfo, SimTarget, BrickTarget, DebugError
from . import template


def dbg_path(image):
    return image + ".dbg"


def load_image(path):
    data = open(path, "rb").read()
    if data[:4] != b"LEGO":
        raise EV3Error("%s is not an .rbf image" % path)
    return data


def project_name(image, name):
    return name or os.path.splitext(os.path.basename(image))[0]


def remote_path(arg):
    """'prog' -> ../prjs/prog/prog.rbf; paths are kept."""
    if "/" in arg or arg.endswith(".rbf"):
        return arg
    return ev3com.brick_path(arg)


def progress(done, total):
    sys.stdout.write("\r  %d / %d bytes" % (done, total))
    if done >= total:
        sys.stdout.write("\n")
    sys.stdout.flush()


# ---------------------------------------------------------------------------
# commands
# ---------------------------------------------------------------------------

def cmd_download(brick, a):
    data = load_image(a.image)
    name = project_name(a.image, a.name)
    path = ev3com.brick_path(name)
    brick.download(path, data, progress=None if a.quiet else progress)
    print("downloaded %s -> %s" % (a.image, path))
    if a.run:
        brick.start_program(path)
        print("started")


def cmd_run(brick, a):
    path = remote_path(a.program)
    brick.start_program(path)
    print("started %s" % path)


def cmd_stop(brick, a):
    brick.stop_program()
    print("stopped")


def cmd_ls(brick, a):
    folders, files = brick.list_files(a.path)
    for f in folders:
        print("%s/" % f)
    for name, size, md5 in files:
        print("%-32s %8s" % (name, size if size is not None else "?"))


def cmd_upload(brick, a):
    data = brick.upload(a.path)
    out = a.output or os.path.basename(a.path)
    with open(out, "wb") as f:
        f.write(data)
    print("%s -> %s (%d bytes)" % (a.path, out, len(data)))


def cmd_rm(brick, a):
    brick.delete(a.path)


def cmd_mkdir(brick, a):
    brick.mkdir(a.path)


def cmd_info(brick, a):
    info = brick.info()
    print("brick:     %s" % info["name"])
    print("firmware:  %s" % info["firmware"])
    print("os:        %s" % info["os"])
    print("battery:   %.2f V (%d%%)" % (info["battery_voltage"], info["battery_level"]))
    print("program:   %s" % brick.program_status())


def cmd_tone(brick, a):
    brick.tone(a.volume, a.freq, a.ms)


def make_debugger(brick, image_path, out=sys.stdout):
    image = load_image(image_path)
    info = DebugInfo(dbg_path(image_path))
    if not info.available:
        print("warning: no debug info (%s); link with -g" % dbg_path(image_path))
    return Debugger(BrickTarget(brick), image, info, out=out)


def cmd_console(brick, a):
    d = make_debugger(brick, a.image)
    if d.block is None:
        raise EV3Error("the program has no debug stub; build with DEBUG=1 (-u __lms_debug)")
    d.attach()
    print("[console - Ctrl-C to quit]")
    try:
        while True:
            d.drain_log()
            if d.stub_halted():
                d.report(d.stub_halted())
                print("[halted; continuing]")
                d.stub_resume(1)
            time.sleep(0.2)
    except KeyboardInterrupt:
        pass
    finally:
        d.detach()


def cmd_debug(brick, a):
    name = project_name(a.image, a.name)
    path = ev3com.brick_path(name)
    if not a.no_download:
        brick.download(path, load_image(a.image))
        print("downloaded %s" % path)
    d = make_debugger(brick, a.image)
    if d.block is None:
        print("warning: no debug stub (build with DEBUG=1): only memory inspection works")

    def restart():
        brick.start_program(path)
        time.sleep(0.05)
        d.halt = None
        d.attach()
        d.sync_breakpoints()
        print("[started %s]" % path)
        d.brick_wait()

    d.restart_brick = restart
    if not a.attach:
        brick.start_program(path)
        print("[started %s]" % path)
    if d.block is not None and not a.attach:
        d.attach(pause=True)
        d.brick_wait()
    else:
        d.attach()
        d.say("attached - the program is running ('c' waits for a halt)")
    d.say("'help' lists the commands")
    try:
        d.loop(open(a.script) if a.script else None)
    finally:
        try:
            d.detach()
        except EV3Error:
            pass


def cmd_sim(brick, a):
    image = load_image(a.image)
    info = DebugInfo(dbg_path(a.image))
    target = SimTarget(image)
    d = Debugger(target, image, info)
    for s in a.sensor:
        port, value = s.split("=")
        target.vm.sensors[int(port)] = float(value)
    d.attach()
    if a.run:
        d.sim_run("continue")
        return 0 if d.halt and d.halt.get("exit") is not None else 1
    if not info.available:
        print("warning: no debug info (%s); link with -g for symbols and lines" % dbg_path(a.image))
    for b in a.breakpoint:
        d.onecmd("break " + b)
    print("simulator ready at the program entry - 'run' or 'c' starts, 'help' lists commands")
    d.loop(open(a.script) if a.script else None)
    return 0


def cmd_new(brick, a):
    path = template.create(a.directory, a.name, cpp=a.cpp)
    print("created project %s" % path)
    print("  cd %s && make && make sim" % a.directory)


# ---------------------------------------------------------------------------

def main(argv=None):
    ap = argparse.ArgumentParser(prog="impactor", description=__doc__.split("\n\n")[0])
    conn = ap.add_mutually_exclusive_group()
    conn.add_argument("--usb", action="store_true", help="connect over USB (default)")
    conn.add_argument("--bt", metavar="DEVICE", help="Bluetooth serial device")
    conn.add_argument("--wifi", nargs="?", const="", metavar="IP", help="WiFi")
    conn.add_argument("--emulator", action="store_true", help="built-in brick emulator")
    ap.add_argument("-v", "--verbose", action="store_true", help="dump packets")
    sub = ap.add_subparsers(dest="cmd", metavar="COMMAND")

    p = sub.add_parser("download", help="copy an .rbf to the brick")
    p.add_argument("image")
    p.add_argument("--name", help="project name on the brick (default: file name)")
    p.add_argument("--run", action="store_true", help="start it afterwards")
    p.add_argument("-q", "--quiet", action="store_true")
    p.set_defaults(fn=cmd_download)

    p = sub.add_parser("run", help="start a program on the brick")
    p.add_argument("program", help="project name or path (../prjs/x/x.rbf)")
    p.set_defaults(fn=cmd_run)

    p = sub.add_parser("stop", help="stop the running user program")
    p.set_defaults(fn=cmd_stop)

    p = sub.add_parser("ls", help="list files on the brick")
    p.add_argument("path", nargs="?", default="../prjs")
    p.set_defaults(fn=cmd_ls)

    p = sub.add_parser("upload", help="copy a file from the brick")
    p.add_argument("path")
    p.add_argument("-o", "--output")
    p.set_defaults(fn=cmd_upload)

    p = sub.add_parser("rm", help="delete a file or empty folder on the brick")
    p.add_argument("path")
    p.set_defaults(fn=cmd_rm)

    p = sub.add_parser("mkdir", help="create a folder on the brick")
    p.add_argument("path")
    p.set_defaults(fn=cmd_mkdir)

    p = sub.add_parser("info", help="brick name, firmware, battery, program status")
    p.set_defaults(fn=cmd_info)

    p = sub.add_parser("tone", help="beep (connection test)")
    p.add_argument("--volume", type=int, default=2)
    p.add_argument("--freq", type=int, default=1000)
    p.add_argument("--ms", type=int, default=300)
    p.set_defaults(fn=cmd_tone)

    p = sub.add_parser("console", help="show the output of a running debug build")
    p.add_argument("image", help="the .rbf (its .dbg locates the debug block)")
    p.set_defaults(fn=cmd_console)

    p = sub.add_parser("debug", help="download, start and debug a program on the brick")
    p.add_argument("image")
    p.add_argument("--name")
    p.add_argument("--no-download", action="store_true")
    p.add_argument("--attach", action="store_true", help="attach to the running program")
    p.add_argument("--script", help="read debugger commands from a file")
    p.set_defaults(fn=cmd_debug)

    p = sub.add_parser("sim", help="run / debug a program in the simulator")
    p.add_argument("image")
    p.add_argument("--run", action="store_true", help="just run it (no debugger prompt)")
    p.add_argument("-b", "--breakpoint", action="append", default=[], metavar="LOC")
    p.add_argument("--sensor", action="append", default=[], metavar="PORT=VALUE")
    p.add_argument("--script", help="read debugger commands from a file")
    p.set_defaults(fn=cmd_sim, local=True)

    p = sub.add_parser("new", help="create a project from the template")
    p.add_argument("directory")
    p.add_argument("--name", help="project name (default: directory name)")
    p.add_argument("--cpp", action="store_true", help="C++ project (src/main.cpp)")
    p.set_defaults(fn=cmd_new, local=True)

    a = ap.parse_args(argv)
    if not a.cmd:
        ap.print_help()
        return 1
    brick = None
    try:
        if not getattr(a, "local", False):
            brick = ev3com.connect(bt=a.bt, wifi=a.wifi, emulator=True if a.emulator else None,
                                   verbose=a.verbose)
        rc = a.fn(brick, a)
        return rc or 0
    except (EV3Error, DebugError, OSError) as e:
        sys.stderr.write("impactor: %s\n" % e)
        return 1
    except KeyboardInterrupt:
        return 130
    finally:
        if brick is not None:
            brick.close()


if __name__ == "__main__":
    sys.exit(main())
