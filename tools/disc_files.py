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


# The riding hints of the tutorial lessons and loading screens name the GameCube's buttons:
# each is renamed to the Switch button that now does that job (the layout above). Only
# strings naming one of these buttons are touched, and there must be HINTS of them.
BUTTON_NAMES = {"A": "B", "B": "Y", "X": "A", "Y": "ZL"}
HINTS = 8
BUTTON = re.compile(r"\b([ABXY])([\xa0 ])Button")
STICK = re.compile(r"Control([\xa0 ])Stick")


def text(data):
    """data/locale/feamer.loc: a LOCH header, then a LOCL chunk of string offsets (from the
    chunk's start) and the UTF-16 strings they point at."""
    loch = struct.unpack("<I", data[4:8])[0]
    if data[:4] != b"LOCH" or data[loch:loch + 4] != b"LOCL":
        raise SystemExit("feamer.loc: not the expected string table")
    size, _, count = struct.unpack("<III", data[loch + 4:loch + 16])
    offs = struct.unpack("<%dI" % count, data[loch + 16:loch + 16 + 4 * count])
    strings = {}
    for o in sorted(set(offs)):
        a = loch + o
        e = a
        while data[e:e + 2] != b"\0\0":
            e += 2
        strings[o] = data[a:e].decode("utf-16-le")
    hints = 0
    for o, t in strings.items():
        new = BUTTON.sub(lambda m: BUTTON_NAMES[m.group(1)] + m.group(2) + "Button", t)
        new = STICK.sub(lambda m: "Left" + m.group(1) + "Stick", new)
        if new != t:
            strings[o] = new
            hints += BUTTON.search(t) is not None
    if hints != HINTS:
        raise SystemExit("feamer.loc: %d riding hints name a button, expected %d" % (hints, HINTS))
    # Laid out again in the same order, the offsets following.
    body = bytearray()
    moved = {}
    first = 16 + 4 * count
    for o in sorted(strings):
        moved[o] = first + len(body)
        body += strings[o].encode("utf-16-le") + b"\0\0"
    # The chunk keeps its size, padded, so the one after it (LOCT, the strings' names) stays put.
    if first + len(body) > size:
        raise SystemExit("feamer.loc: the renamed strings do not fit")
    chunk = struct.pack("<4sIII", b"LOCL", size, 0, count)
    chunk += struct.pack("<%dI" % count, *[moved[o] for o in offs]) + body
    chunk += bytes(size - len(chunk))
    return data[:loch] + chunk + data[loch + size:]


EDITS = {
    "data/config/input.cfg": controls,
    "data/config/input2.cfg": controls,
    "data/locale/feamer.loc": text,
}
TEXT_EDITS = {"data/config/input.cfg", "data/config/input2.cfg"}  # edited as Latin-1 text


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
            if path in TEXT_EDITS:
                new = edit(data.decode("latin-1")).encode("latin-1")
                pad = b" "
            else:
                new = edit(data)
                pad = b"\0"
            if len(new) > size:
                raise SystemExit("%s: %d bytes, longer than the disc's %d" % (path, len(new), size))
            new += pad * (size - len(new))
            dst = os.path.join(out, *path.split("/"))
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            with open(dst, "wb") as o:
                o.write(new)
            print("wrote", dst)


if __name__ == "__main__":
    main()
