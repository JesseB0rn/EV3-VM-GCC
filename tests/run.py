#!/usr/bin/env python3
"""Differential test runner.

Every tests/c/*.c program is compiled natively (host cc) and with
lms-elf-gcc at several optimisation levels; the LMS image is run in the
simulator and its output / exit status must match the native run.
Tests that cannot run natively (EV3 API) provide a <name>.expected file.
"""

import argparse
import os
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
GCC = os.path.join(ROOT, "install", "bin", "lms-elf-gcc")
RUN = os.path.join(ROOT, "bin", "lms-run")
TESTS = os.path.join(ROOT, "tests", "c")


def sh(cmd, **kw):
    return subprocess.run(cmd, capture_output=True, text=True, **kw)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("tests", nargs="*")
    ap.add_argument("-O", dest="opts", action="append",
                    help="optimisation levels (default: 0 1 2 s)")
    ap.add_argument("-v", action="store_true")
    a = ap.parse_args()
    opts = a.opts or ["0", "1", "2", "s"]
    names = a.tests or sorted(f[:-2] for f in os.listdir(TESTS) if f.endswith(".c"))
    tmp = tempfile.mkdtemp(prefix="lmstest")
    failed = 0
    total = 0
    for name in names:
        src = os.path.join(TESTS, name + ".c")
        exp_file = os.path.join(TESTS, name + ".expected")
        if os.path.exists(exp_file):
            lines = open(exp_file).read()
            exp_rc = 0
            if lines.startswith("#rc="):
                first, lines = lines.split("\n", 1)
                exp_rc = int(first[4:])
            expected = (lines, exp_rc)
        else:
            host = os.path.join(tmp, name + ".host")
            r = sh(["cc", "-O1", "-w", "-o", host, src, "-lm"])
            if r.returncode:
                print("HOST BUILD FAILED %s\n%s" % (name, r.stderr))
                failed += 1
                continue
            r = sh([host])
            expected = (r.stdout, r.returncode)
        for o in opts:
            total += 1
            img = os.path.join(tmp, "%s.O%s.rbf" % (name, o))
            r = sh([GCC, "-O" + o, "-Wall", "-o", img, src])
            tag = "%-12s -O%s" % (name, o)
            if r.returncode:
                print("FAIL %s: compile error\n%s" % (tag, r.stderr))
                failed += 1
                continue
            r = sh([RUN, "--max-steps", "50000000", img])
            got = (r.stdout, r.returncode)
            if got != expected:
                failed += 1
                print("FAIL %s: rc=%d (expected %d) %s" % (tag, got[1], expected[1], r.stderr.strip()))
                el, gl = expected[0].splitlines(), got[0].splitlines()
                for i in range(max(len(el), len(gl))):
                    e = el[i] if i < len(el) else "<missing>"
                    g = gl[i] if i < len(gl) else "<missing>"
                    if e != g:
                        print("   line %d: expected %r\n            got      %r" % (i + 1, e, g))
            elif a.v:
                print("ok   %s  (%d bytes)" % (tag, os.path.getsize(img)))
    print("%d/%d passed" % (total - failed, total))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
