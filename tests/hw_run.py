#!/usr/bin/env python3
"""Run the differential tests (tests/c) on a real EV3 brick.

Each program is linked with the debug stub (-u __lms_debug) so its printf
output is forwarded over the connection; the output must match the native
build.  Usage:  build/venv/bin/python tests/hw_run.py [--bt DEV|--wifi IP] [tests]
"""

import argparse
import io
import os
import subprocess
import sys
import tempfile
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))

from lmstools.impactor import ev3com                      # noqa: E402
sys.path.insert(0, os.path.join(ROOT, "tests"))
from run import test_names, host_compile, lms_compile      # noqa: E402
from lmstools.impactor.debugger import Debugger, DebugInfo, BrickTarget  # noqa: E402

GCC = os.path.join(ROOT, "install", "bin", "lms-elf-gcc")
TESTS = os.path.join(ROOT, "tests", "c")


def run_on_brick(brick, img, timeout=300):
    data = open(img, "rb").read()
    path = ev3com.brick_path("lmstest")
    brick.download(path, data)
    out = io.StringIO()
    d = Debugger(BrickTarget(brick), data, DebugInfo(img + ".dbg"), out=out)
    brick.start_program(path)
    d.attach(pause=True)
    d.brick_wait()
    out.seek(0)
    out.truncate()                      # drop the "paused at program start" note
    t0 = time.time()
    d.onecmd("c")
    return out.getvalue().replace("[program exiting]\n", "").replace("[program stopped]\n", ""), \
        time.time() - t0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("tests", nargs="*")
    ap.add_argument("--bt")
    ap.add_argument("--wifi")
    ap.add_argument("-O", dest="opts", action="append")
    a = ap.parse_args()
    brick = ev3com.connect(bt=a.bt, wifi=a.wifi)
    names = a.tests or test_names()
    tmp = tempfile.mkdtemp(prefix="lmshw")
    failed = total = 0
    for name in names:
        exp_file = os.path.join(TESTS, name + ".expected")
        if os.path.exists(exp_file):
            expected = open(exp_file).read()
            if expected.startswith("#rc="):
                expected = expected.split("\n", 1)[1]
        else:
            host = os.path.join(tmp, name)
            host_compile(name, host).check_returncode()
            expected = subprocess.run([host], capture_output=True, text=True).stdout
        for o in a.opts or ["0", "1", "2", "s"]:
            total += 1
            img = os.path.join(tmp, "%s-O%s.rbf" % (name, o))
            lms_compile(name, o, img, ["-g", "-u", "__lms_debug"]).check_returncode()
            got, secs = run_on_brick(brick, img)
            ok = got == expected
            failed += not ok
            print("%s %-10s -O%s  %5.1fs" % ("ok  " if ok else "FAIL", name, o, secs))
            if not ok:
                el, gl = expected.splitlines(), got.splitlines()
                for i in range(max(len(el), len(gl))):
                    e = el[i] if i < len(el) else "<missing>"
                    g = gl[i] if i < len(gl) else "<missing>"
                    if e != g:
                        print("   line %d: expected %r\n            got      %r" % (i + 1, e, g))
            sys.stdout.flush()
    brick.delete(ev3com.brick_path("lmstest"))
    print("%d/%d passed on the brick" % (total - failed, total))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
