"""Upload (and optionally start) an .rbf image on an EV3 brick running the
stock LEGO firmware.

Uses the firmware's system commands (BEGIN_DOWNLOAD / CONTINUE_DOWNLOAD) and
a direct command (opFILE LOAD_IMAGE + opPROGRAM_START) as documented in
c_com.h of the firmware sources.  Transports:

    --usb            USB HID (needs the 'hid' Python module: pip install hidapi)
    --bt DEVICE      Bluetooth serial port, e.g. /dev/tty.EV3-SerialPort
    --wifi [IP]      WiFi dongle (waits for the brick's UDP beacon)

NOTE: written from the protocol description; not yet verified on hardware.
"""

import argparse
import os
import socket
import struct
import sys
import time

SYSTEM_COMMAND_REPLY = 0x01
DIRECT_COMMAND_REPLY = 0x00
BEGIN_DOWNLOAD = 0x92
CONTINUE_DOWNLOAD = 0x93
CREATE_DIR = 0x9B
SYSTEM_REPLY = 0x03
DIRECT_REPLY = 0x02
SUCCESS = 0x00
FILE_EXISTS = 0x07
END_OF_FILE = 0x08
CHUNK = 1000


class UploadError(Exception):
    pass


class Transport:
    def send(self, packet):
        raise NotImplementedError

    def recv(self):
        raise NotImplementedError


class HidTransport(Transport):
    VENDOR, PRODUCT = 0x0694, 0x0005

    def __init__(self):
        try:
            import hid
        except ImportError:
            raise UploadError("USB needs the 'hid' module (pip install hidapi)")
        self.dev = hid.device()
        try:
            self.dev.open(self.VENDOR, self.PRODUCT)
        except OSError:
            raise UploadError("no EV3 brick found on USB")

    def send(self, packet):
        self.dev.write(b"\x00" + packet + bytes(1024 - len(packet)))

    def recv(self):
        data = bytes(self.dev.read(1024, 5000))
        if len(data) < 2:
            raise UploadError("timeout waiting for the brick")
        n = struct.unpack_from("<H", data)[0]
        return data[:n + 2]


class StreamTransport(Transport):
    """Length prefixed packets over a byte stream (Bluetooth serial, TCP)."""

    def read_exact(self, n):
        raise NotImplementedError

    def recv(self):
        n = struct.unpack("<H", self.read_exact(2))[0]
        return struct.pack("<H", n) + self.read_exact(n)


class SerialTransport(StreamTransport):
    def __init__(self, path):
        import termios
        import tty
        self.fd = os.open(path, os.O_RDWR | os.O_NOCTTY)
        tty.setraw(self.fd)
        attrs = termios.tcgetattr(self.fd)
        attrs[6][termios.VMIN] = 1
        attrs[6][termios.VTIME] = 0
        termios.tcsetattr(self.fd, termios.TCSANOW, attrs)

    def send(self, packet):
        os.write(self.fd, packet)

    def read_exact(self, n):
        out = b""
        deadline = time.time() + 10
        while len(out) < n:
            if time.time() > deadline:
                raise UploadError("timeout waiting for the brick")
            out += os.read(self.fd, n - len(out))
        return out


class WifiTransport(StreamTransport):
    def __init__(self, ip=None, timeout=15):
        serial, port = None, 5555
        udp = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        udp.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        udp.bind(("", 3015))
        udp.settimeout(timeout)
        try:
            while True:
                data, addr = udp.recvfrom(1024)
                if ip and addr[0] != ip:
                    continue
                fields = dict(l.split(": ", 1) for l in data.decode("latin-1").split("\r\n")
                              if ": " in l)
                serial = fields.get("Serial-Number")
                port = int(fields.get("Port", 5555))
                ip = addr[0]
                udp.sendto(b"\x00", (ip, addr[1]))
                break
        except socket.timeout:
            raise UploadError("no EV3 WiFi beacon received")
        finally:
            udp.close()
        self.sock = socket.create_connection((ip, port), timeout=10)
        self.sock.sendall(("GET /target?sn=%s VMTP1.0\r\nProtocol: EV3\r\n\r\n" % serial).encode())
        reply = self.sock.recv(128)
        if b"Accept" not in reply:
            raise UploadError("brick refused the connection: %r" % reply)

    def send(self, packet):
        self.sock.sendall(packet)

    def read_exact(self, n):
        out = b""
        while len(out) < n:
            chunk = self.sock.recv(n - len(out))
            if not chunk:
                raise UploadError("connection closed by the brick")
            out += chunk
        return out


class Brick:
    def __init__(self, transport, verbose=False):
        self.t = transport
        self.counter = 0
        self.verbose = verbose

    def command(self, ctype, body):
        self.counter = (self.counter + 1) & 0xFFFF
        payload = struct.pack("<HB", self.counter, ctype) + body
        packet = struct.pack("<H", len(payload)) + payload
        if self.verbose:
            sys.stderr.write("> %s\n" % packet.hex())
        self.t.send(packet)
        reply = self.t.recv()
        if self.verbose:
            sys.stderr.write("< %s\n" % reply.hex())
        return reply

    def system(self, cmd, body, ok=(SUCCESS,)):
        r = self.command(SYSTEM_COMMAND_REPLY, bytes([cmd]) + body)
        if len(r) < 7 or r[5] != cmd:
            raise UploadError("unexpected reply %s" % r.hex())
        if r[6] not in ok:
            raise UploadError("system command 0x%02x failed with status 0x%02x" % (cmd, r[6]))
        return r

    def mkdir(self, path):
        self.system(CREATE_DIR, path.encode() + b"\0", ok=(SUCCESS, FILE_EXISTS))

    def download(self, path, data):
        r = self.system(BEGIN_DOWNLOAD, struct.pack("<I", len(data)) + path.encode() + b"\0")
        handle = r[7]
        for off in range(0, len(data), CHUNK):
            self.system(CONTINUE_DOWNLOAD, bytes([handle]) + data[off:off + CHUNK],
                        ok=(SUCCESS, END_OF_FILE))

    def run(self, path):
        stop = bytes([0x02, 0x01])                         # PROGRAM_STOP 1
        load = (bytes([0xC0, 0x08, 0x01, 0x84]) + path.encode() + b"\0"
                + bytes([0x60, 0x64]))                     # FILE LOAD_IMAGE 1, path, @0, @4
        start = bytes([0x03, 0x01, 0x60, 0x64, 0x00])      # PROGRAM_START 1, @0, @4, 0
        header = struct.pack("<H", 8)                      # 8 global bytes, 0 locals
        r = self.command(DIRECT_COMMAND_REPLY, header + stop + load + start)
        if len(r) < 5 or r[4] != DIRECT_REPLY:
            raise UploadError("starting the program failed (%s)" % r.hex())


def main(argv=None):
    ap = argparse.ArgumentParser(prog="lms-upload", description=__doc__.split("\n\n")[0])
    ap.add_argument("image", help=".rbf file")
    ap.add_argument("--name", help="project name on the brick (default: file name)")
    g = ap.add_mutually_exclusive_group()
    g.add_argument("--usb", action="store_true", help="USB (default)")
    g.add_argument("--bt", metavar="DEVICE", help="Bluetooth serial device")
    g.add_argument("--wifi", nargs="?", const="", metavar="IP", help="WiFi")
    ap.add_argument("--run", action="store_true", help="start the program after uploading")
    ap.add_argument("-v", "--verbose", action="store_true")
    a = ap.parse_args(argv)
    data = open(a.image, "rb").read()
    if data[:4] != b"LEGO":
        sys.stderr.write("lms-upload: %s is not an .rbf image\n" % a.image)
        return 1
    name = a.name or os.path.splitext(os.path.basename(a.image))[0]
    folder = "../prjs/%s" % name
    path = "%s/%s.rbf" % (folder, name)
    try:
        if a.bt:
            t = SerialTransport(a.bt)
        elif a.wifi is not None:
            t = WifiTransport(a.wifi or None)
        else:
            t = HidTransport()
        brick = Brick(t, a.verbose)
        brick.download(path, data)
        print("uploaded %s (%d bytes) to %s" % (a.image, len(data), path))
        if a.run:
            brick.run(path)
            print("started")
    except (UploadError, OSError) as e:
        sys.stderr.write("lms-upload: %s\n" % e)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
