"""Minimal 'ar' for LMS object archives (GNU/System V format)."""

import os
import sys
import time


def write_archive(path, members):
    longnames = b""
    entries = []
    for name, body in members:
        n = name.encode("latin-1")
        if len(n) > 15:
            off = len(longnames)
            longnames += n + b"/\n"
            entries.append(("/%d" % off, body))
        else:
            entries.append((name + "/", body))
    out = bytearray(b"!<arch>\n")

    def member(name, body):
        hdr = "%-16s%-12d%-6d%-6d%-8s%-10d`\n" % (name, int(time.time()), 0, 0, "100644", len(body))
        out.extend(hdr.encode("latin-1"))
        out.extend(body)
        if len(body) & 1:
            out.extend(b"\n")

    if longnames:
        member("//", longnames)
    for name, body in entries:
        member(name, body)
    with open(path, "wb") as f:
        f.write(out)


def main(argv=None):
    from .link import read_archive
    argv = list(sys.argv[1:] if argv is None else argv)
    if argv and argv[0] in ("--version", "-V"):
        print("lms-ar (LMSVM-GCC) 0.1")
        return 0
    if len(argv) < 2:
        sys.stderr.write("usage: lms-ar {r|t|x|d}[cs] archive [files...]\n")
        return 1
    ops, archive, files = argv[0].lstrip("-"), argv[1], argv[2:]
    members = read_archive(archive) if os.path.exists(archive) else []
    if "r" in ops or "q" in ops:
        names = [m[0] for m in members]
        for f in files:
            body = open(f, "rb").read()
            base = os.path.basename(f)
            if base in names and "q" not in ops:
                members[names.index(base)] = (base, body)
            else:
                members.append((base, body))
                names.append(base)
        write_archive(archive, members)
    elif "d" in ops:
        members = [m for m in members if m[0] not in set(os.path.basename(f) for f in files)]
        write_archive(archive, members)
    elif "t" in ops:
        for name, _ in members:
            print(name)
    elif "x" in ops:
        for name, body in members:
            if not files or name in files:
                with open(name, "wb") as f:
                    f.write(body)
    elif "s" in ops:
        write_archive(archive, members)
    else:
        sys.stderr.write("lms-ar: unsupported operation %s\n" % ops)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
