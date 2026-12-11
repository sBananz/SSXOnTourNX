#!/usr/bin/env python3
"""Write the disc files the port replaces (the runtime reads them in place of the disc's:
GCN_DISC_FILES, default disc_files/ beside the game) from your own disc image.

  python tools/disc_files.py <image.iso> <out dir>

data/config/input.cfg and input2.cfg are the game's control script, one per control scheme
of its options screen: what each rider action is, in terms of the pad's buttons. The pad
itself is Nintendo-labelled (CMakeLists.txt, PAD_MAP), so menus take A to confirm and B to
go back as the game already does, and riding is laid out as the other SSX ports on Switch:

  B jump   Y boost (tweak; tap to recover)   A handplant   X or - reset
  R L ZL ZR the four grabs (the pad's R, L, Z, and L+R, the game's fourth grab)

Only the edits are here; the scripts themselves come from the image. A replacement may not
be longer than the disc's file, so the result is padded with spaces to its length.
"""
import os
import re
import struct
import sys


def fst_files(f):
    f.seek(0x424)
    fst_off, fst_size = struct.unpack(">II", f.read(8))
    f.seek(fst_off)
    fst = f.read(fst_size)
    n = struct.unpack(">I", fst[8:12])[0]
    names = fst[n * 12:]
    dirs = []
    out = {}
    for i in range(1, n):
        while dirs and i >= dirs[-1][0]:
            dirs.pop()
        kind = fst[i * 12]
        name_off = struct.unpack(">I", b"\0" + fst[i * 12 + 1:i * 12 + 4])[0]
        a, b = struct.unpack(">II", fst[i * 12 + 4:i * 12 + 12])
        name = names[name_off:names.index(b"\0", name_off)].decode()
        path = "/".join([d[1] for d in dirs] + [name])
        if kind == 1:
            dirs.append((b, path.split("/")[-1]))
        else:
            out[path] = (a, b)
    return out


def assign(text, name, expr):
    """Replace the one-line definition `name = ...;`."""
    new, n = re.subn(r"(?m)^(%s\s*=\s*)[^;\r\n]*;" % re.escape(name), lambda m: m.group(1) + expr + ";", text)
    if n != 1:
        raise SystemExit("input script: %d definitions of %s" % (n, name))
    return new


def sub_lines(text, prefix, old, new):
    """In every line starting with `prefix`, replace `old` with `new`."""
    def fix(m):
        return m.group(0).replace(old, new)
    text, n = re.subn(r"(?m)^%s[^\r\n]*" % re.escape(prefix), fix, text)
    if not n:
        raise SystemExit("input script: no lines starting %s" % prefix)
    return text


def controls(text):
    t = text
    t = assign(t, "WipeoutRecover", "Y.pressed")
    t = assign(t, "JumpPressed", "B.pressed")
    t = assign(t, "JumpHeld", "B")
    t = assign(t, "BoostPressed", "Y.pressed")
    t = assign(t, "BoostHeld", "Y")
    t = assign(t, "Handplant", "A")
    if re.search(r"(?m)^Tweak\s*=\s*B;", t):  # scheme 1: tweak on boost (scheme 2: shoulders)
        t = assign(t, "Tweak", "Y")
    t = assign(t, "ResetPath", "X.pressed")
    # The third grab was the pad's Y, now boost: it is Z (ZL). The handplant button was X.
    t = sub_lines(t, "Trick", "Y.held", "Z.held")
    t = sub_lines(t, "UberGrind", "Y.held", "Z.held")
    t = sub_lines(t, "UberGrind", "X.held", "A.held")
    # Z was reset and the camera; now a grab, it must not also switch camera or (with A,
    # the handplant) toggle frame stepping, and the grabs together not the free camera.
    t = assign(t, "CameraInGameNext", "0")
    t = assign(t, "FrameAdvanceToggle", "0")
    t = assign(t, "CameraActivate", "0")
    # Menus drawn by the game's own code (not its Flash-style screens, which already take
    # B as back): back was Y.
    t, n = re.subn(r"Y\.pressed(\s*\?\s*MenuKeyBack)", r"B.pressed\1", t)
    if n != 1:
        raise SystemExit("input script: MenuKeyBack not found")
    return t


EDITS = {
    "data/config/input.cfg": controls,
    "data/config/input2.cfg": controls,
}


def main():
    if len(sys.argv) != 3:
        raise SystemExit(__doc__)
    iso, out = sys.argv[1], sys.argv[2]
    with open(iso, "rb") as f:
        files = fst_files(f)
        for path, edit in EDITS.items():
            off, size = files[path]
            f.seek(off)
            data = f.read(size)
            new = edit(data.decode("latin-1")).encode("latin-1")
            if len(new) > size:
                raise SystemExit("%s: %d bytes, longer than the disc's %d" % (path, len(new), size))
            new += b" " * (size - len(new))
            dst = os.path.join(out, *path.split("/"))
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            with open(dst, "wb") as o:
                o.write(new)
            print("wrote", dst)


if __name__ == "__main__":
    main()
