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
GXX = os.path.join(ROOT, "install", "bin", "lms-elf-g++")
CXXFLAGS = ["-std=c++20", "-fno-exceptions", "-fno-rtti"]
RUN = os.path.join(ROOT, "bin", "lms-run")
TESTS = os.path.join(ROOT, "tests", "c")


def test_names():
    """Tests: NAME.c, NAME.cpp, or a directory NAME/ of sources."""
    out = []
    for f in sorted(os.listdir(TESTS)):
        p = os.path.join(TESTS, f)
        if f.endswith((".c", ".cpp")) or (os.path.isdir(p) and not f.startswith(".")):
            out.append(os.path.splitext(f)[0])
    return out


def sources(name):
    """-> (list of source files, is C++)"""
    d = os.path.join(TESTS, name)
    if os.path.isdir(d):
        srcs = sorted(os.path.join(d, f) for f in os.listdir(d) if f.endswith((".c", ".cpp")))
    elif os.path.exists(d + ".cpp"):
        srcs = [d + ".cpp"]
    else:
        srcs = [d + ".c"]
    return srcs, any(s.endswith(".cpp") for s in srcs)


def host_compile(name, out):
    srcs, cxx = sources(name)
    cmd = (["c++"] + CXXFLAGS if cxx else ["cc"]) + ["-O1", "-w", "-o", out] + srcs + ["-lm"]
    return subprocess.run(cmd, capture_output=True, text=True)


def lms_compile(name, opt, out, extra=()):
    srcs, cxx = sources(name)
    env_flags = os.environ.get("LMS_TEST_FLAGS", "").split()
    cmd = (([GXX] + CXXFLAGS if cxx else [GCC]) + ["-O" + opt, "-Wall"] + env_flags + list(extra)
           + ["-o", out] + srcs)
    return subprocess.run(cmd, capture_output=True, text=True)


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
    names = a.tests or test_names()
    tmp = tempfile.mkdtemp(prefix="lmstest")
    failed = 0
    total = 0
    for name in names:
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
            r = host_compile(name, host)
            if r.returncode:
                print("HOST BUILD FAILED %s\n%s" % (name, r.stderr))
                failed += 1
                continue
            r = sh([host])
            expected = (r.stdout, r.returncode)
        for o in opts:
            total += 1
            img = os.path.join(tmp, "%s.O%s.rbf" % (name, o))
            r = lms_compile(name, o, img)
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
