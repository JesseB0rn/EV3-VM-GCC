#!/usr/bin/env python3
"""Tests for EV3 Impactor: protocol encoding, the brick emulator, the
simulator and brick debuggers, and the project template."""

import io
import os
import struct
import subprocess
import sys
import tempfile
import time
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, "tools"))

from lmstools import isa                                   # noqa: E402
from lmstools.vm import decode_instruction                 # noqa: E402
from lmstools.impactor import ev3com                        # noqa: E402
from lmstools.impactor.ev3com import DirectCommand, GV      # noqa: E402
from lmstools.impactor.fakebrick import EmulatorTransport   # noqa: E402
from lmstools.impactor.debugger import Debugger, DebugInfo, SimTarget, BrickTarget  # noqa: E402

GCC = os.path.join(ROOT, "install", "bin", "lms-elf-gcc")
IMPACTOR = os.path.join(ROOT, "bin", "impactor")
HERE = os.path.dirname(os.path.abspath(__file__))
TMP = tempfile.mkdtemp(prefix="impactor-test")


def decode_all(code):
    out, i = [], 0
    while i < len(code):
        i, name, params, sub = decode_instruction(code, i)
        out.append((name, sub, [p["value"] for t, p in params]))
    return out


def build(debug=True, opt="-O1"):
    img = os.path.join(TMP, "dbgprog%s%s.rbf" % ("-dbg" if debug else "", opt))
    flags = [opt, "-g"] + (["-finstrument-functions", "-u", "__lms_debug"] if debug else [])
    subprocess.check_call([GCC] + flags + [os.path.join(HERE, "dbgprog.c"), "-o", img])
    return img


class ProtocolTest(unittest.TestCase):
    """Direct commands must mean the same as the PDF's examples (the
    builder chooses shorter constant encodings, so compare decoded)."""

    def test_start_program_example(self):
        doc = bytes.fromhex("C008820100842E2E2F70726A732F42726B50726F675F534156452F"
                            "44656D6F2E72706600" "60640301606400")
        dc = DirectCommand(globals=8)
        dc.op("FILE", "LOAD_IMAGE", 1, "../prjs/BrkProg_SAVE/Demo.rpf", GV(0), GV(4))
        dc.op("PROGRAM_START", 1, GV(0), GV(4), 0)
        self.assertEqual(decode_all(dc.code), decode_all(doc))
        self.assertEqual(dc.payload()[:2], bytes.fromhex("0800"))

    def test_motor_and_sound_examples(self):
        doc = bytes.fromhex("AE000681320082840382B40001")
        dc = DirectCommand().op("OUTPUT_STEP_SPEED", 0, 6, 50, 0, 900, 180, 1)
        self.assertEqual(decode_all(dc.code), decode_all(doc))
        doc = bytes.fromhex("9401810282E80382E803")
        dc = DirectCommand().op("SOUND", "TONE", 2, 1000, 1000)
        self.assertEqual(decode_all(dc.code), decode_all(doc))

    def test_sensor_example_header(self):
        doc = bytes.fromhex("0400991D000200000160")
        dc = DirectCommand(globals=4).op("INPUT_DEVICE", "READY_SI", 0, 2, 0, 0, 1, GV(0))
        self.assertEqual(dc.payload(), doc)

    def test_system_packet(self):
        class Capture(ev3com.Transport):
            def send(self, p):
                self.p = p

            def recv(self):
                return struct.pack("<HHBBBB", 6, 1, 3, 0x92, 0, 0)

        t = Capture()
        ev3com.Brick(t).system(ev3com.BEGIN_DOWNLOAD,
                               struct.pack("<I", 0x1234) + b"../apps/tst/tst.rbf\0")
        self.assertEqual(t.p.hex().upper(), "1C0001000192" + "34120000"
                         + b"../apps/tst/tst.rbf\0".hex().upper())


class EmulatorTest(unittest.TestCase):
    def setUp(self):
        self.t = EmulatorTransport()
        self.brick = ev3com.Brick(self.t)

    def test_files(self):
        data = bytes(range(256)) * 9
        self.brick.mkdir("../prjs/demo")
        self.brick.download("../prjs/demo/demo.rbf", data)
        folders, files = self.brick.list_files("../prjs/demo")
        self.assertEqual(files[0][:2], ("demo.rbf", len(data)))
        self.assertIn("demo", self.brick.list_files("../prjs")[0])
        self.assertEqual(self.brick.upload("../prjs/demo/demo.rbf"), data)
        self.brick.delete("../prjs/demo/demo.rbf")
        self.assertEqual(self.brick.list_files("../prjs/demo")[1], [])

    def test_info(self):
        info = self.brick.info()
        self.assertEqual(info["name"], "EV3-emulator")
        self.assertEqual(info["battery_level"], 87)
        self.assertAlmostEqual(info["battery_voltage"], 7.95, places=2)

    def test_run_and_memory(self):
        img = build(debug=False)
        info = DebugInfo(img + ".dbg")
        self.brick.download("../prjs/p/p.rbf", open(img, "rb").read())
        self.assertEqual(self.brick.program_status(), "stopped")
        self.brick.start_program("../prjs/p/p.rbf")
        time.sleep(0.3)                     # let the startup code initialise data
        self.assertEqual(self.brick.program_status(), "running")
        addr = info.lookup("ratio")["addr"]
        self.assertEqual(struct.unpack("<f", self.brick.memory_read(0, addr, 4))[0], 1.5)
        msg = info.lookup("message")["addr"]
        self.brick.memory_write(0, msg, b"patched\0")
        self.assertEqual(self.brick.memory_read(0, msg, 8), b"patched\0")
        # int with the INT_MIN special case
        self.brick.memory_write(0, addr, struct.pack("<i", -2147483648))
        self.assertEqual(self.brick.memory_read(0, addr, 4), struct.pack("<i", -2147483648))
        for _ in range(100):
            if self.brick.program_status() == "stopped":
                break
            time.sleep(0.05)
        self.assertEqual(self.brick.program_status(), "stopped")
        self.assertIn("final=", self.t.brick.output())


class SimDebuggerTest(unittest.TestCase):
    def run_script(self, img, script):
        out = io.StringIO()
        image = open(img, "rb").read()
        d = Debugger(SimTarget(image, out=out), image, DebugInfo(img + ".dbg"), out=out)
        d.attach()
        d.loop(io.StringIO(script))
        return out.getvalue()

    def test_breakpoints_and_stepping(self):
        img = build(debug=False, opt="-O0")
        out = self.run_script(img, "\n".join([
            "break accumulate", "run", "bt", "next", "next", "regs",
            "break dbgprog.c:12", "c", "finish", "info b", "delete",
            "p counter", "p/f ratio", "p/s message", "set counter = 42", "p counter",
            "c", "c", ""]))
        self.assertIn("breakpoint at", out)
        self.assertIn("<accumulate+", out)
        self.assertIn("#1  ", out)
        self.assertIn("at dbgprog.c:12", out)
        self.assertIn("finished at", out)
        self.assertEqual(out.count("start\n"), 1)
        self.assertIn("ratio = 1.5", out)
        self.assertIn("message = 'hello'", out)
        self.assertIn("counter = 42", out)
        self.assertIn("[program exited with status", out)

    def test_stub_break_in_simulator(self):
        img = build(debug=True)
        out = self.run_script(img, "c\np counter\nregs\nc\n")
        self.assertIn("dbg_break(7)", out)
        self.assertIn("counter = 14", out)
        self.assertIn("start", out)
        self.assertIn("final=19", out)


class CxxDebuggerTest(unittest.TestCase):
    def test_demangled_breakpoint(self):
        img = os.path.join(TMP, "cxx.rbf")
        srcs = [os.path.join(ROOT, "tests", "c", "cxx_multi", f) for f in ("a.cpp", "b.cpp")]
        subprocess.check_call([GCC.replace("gcc", "g++"), "-O0", "-g"] + srcs + ["-o", img])
        out = io.StringIO()
        image = open(img, "rb").read()
        d = Debugger(SimTarget(image, out=out), image, DebugInfo(img + ".dbg"), out=out)
        d.loop(io.StringIO("break Square::area\nrun\nbt\ndelete\nc\n"))
        text = out.getvalue()
        self.assertIn("<Square::area() const+0>", text)
        self.assertIn("<from_a()+", text)
        self.assertIn("[program exited with status 0]", text)


class BrickDebuggerTest(unittest.TestCase):
    def test_debug_over_protocol(self):
        img = build(debug=True)
        t = EmulatorTransport()
        brick = ev3com.Brick(t)
        brick.download("../prjs/d/d.rbf", open(img, "rb").read())
        out = io.StringIO()
        image = open(img, "rb").read()
        d = Debugger(BrickTarget(brick), image, DebugInfo(img + ".dbg"), out=out)
        brick.start_program("../prjs/d/d.rbf")
        d.attach()
        d.onecmd("break square")
        d.onecmd("c")                # function breakpoint on square
        d.onecmd("bt")
        d.onecmd("delete")
        d.onecmd("c")                # dbg_break(7)
        d.onecmd("p counter")
        d.onecmd("set counter = 100")
        d.onecmd("c")                # runs to the end
        text = out.getvalue()
        self.assertIn("breakpoint: entering", text)
        self.assertIn("<square", text)
        self.assertIn("dbg_break(7)", text)
        self.assertIn("counter = 14", text)
        self.assertIn("start", text)          # console output via the ring buffer
        self.assertIn("final=105", text)
        self.assertTrue("[program exiting]" in text or "[program stopped]" in text)


class CliTest(unittest.TestCase):
    def test_template_and_cli(self):
        proj = os.path.join(TMP, "robot")
        subprocess.check_call([IMPACTOR, "new", proj], stdout=subprocess.DEVNULL)
        subprocess.check_call(["make", "-s", "-C", proj], stdout=subprocess.DEVNULL)
        r = subprocess.run(["make", "-s", "-C", proj, "sim"], capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("done after 5 rounds", r.stdout)
        subprocess.check_call(["make", "-s", "-C", proj, "DEBUG=1"], stdout=subprocess.DEVNULL)
        dbg = os.path.join(proj, "build", "debug", "robot.rbf")
        script = os.path.join(TMP, "cmds")
        open(script, "w").write("c\np counter\nc\n")
        r = subprocess.run([IMPACTOR, "--emulator", "debug", dbg, "--script", script],
                           capture_output=True, text=True, timeout=120)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("dbg_break(2)", r.stdout)
        self.assertIn("counter = 2", r.stdout)
        r = subprocess.run([IMPACTOR, "--emulator", "info"], capture_output=True, text=True)
        self.assertIn("V1.10E-emu", r.stdout)

    def test_cpp_template(self):
        proj = os.path.join(TMP, "cxxbot")
        subprocess.check_call([IMPACTOR, "new", "--cpp", proj], stdout=subprocess.DEVNULL)
        subprocess.check_call(["make", "-s", "-C", proj], stdout=subprocess.DEVNULL)
        r = subprocess.run(["make", "-s", "-C", proj, "sim"], capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("done after 5 rounds", r.stdout)
        img = os.path.join(proj, "build", "release", "cxxbot.rbf")
        from lmstools.vm import VM
        vm = VM(open(img, "rb").read(), stdout=io.StringIO())
        vm.run()
        leds = [e for e in vm.log if e[:2] == ("UI_WRITE", "LED")]
        self.assertTrue(leds)               # constructor and destructor ran


if __name__ == "__main__":
    unittest.main()
