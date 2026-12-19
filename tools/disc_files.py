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

# Messages about the GameCube's memory card, its slots and power button, reworded as a
# Switch game words them: the save data is in the console's system memory. Keyed by the
# disc's text (a no-break space there written as a space); every one must be found. The
# %n the game fills in keep their numbers -- a message dropping one simply doesn't show it.
# Any change of wording changes how long the game's text code runs, so a session recorded
# with other text no longer replays exactly: replay one with the disc files it was made with.
SAVE_TEXT = {
    # data/locale/feamer.loc
    "An autosave feature is available that will automatically save your progress through the "
    "game, and any settings changes you make. Autosave will overwrite without confirmation. "
    "When the following icon is displayed, do not touch the Memory Card or POWER Button.":
        "An autosave feature is available that will automatically save your progress through the "
        "game, and any settings changes you make. Autosave will overwrite without confirmation. "
        "When the following icon is displayed, do not turn off the console.",
    "Memory Card removed. Autosave disabled.": "Save data unavailable. Autosave disabled.",
    "Memory Card Message": "Save Data",
    "Saving Options. Please don't turn off your Xbox console.":
        "Saving Options. Please don't turn off the console.",
    "An error has occurred.\\nTurn the power off and refer\\nto the Nintendo GameCube\\n"
    "Instruction Booklet for\\nfurther instructions.":
        "An error has occurred.\\nPlease close the software\\nand start it again.",
    "Please reconnect the Controller to\\nController Socket %d and press\\nSTART to continue.":
        "Please reconnect the controller\\nand press + to continue.",
    # data/memcard/mcamer.loc
    "Manage Memory Card": "Manage Save Data",
    "Format": "Erase All",
    "No Memory Card found in Slot %1.": "No save data storage found.",
    "Wrong device in Slot %1. Please insert a Memory Card.": "Save data storage is unavailable.",
    "The Memory Card in Slot %1 is corrupt and needs to be formatted. You will not be able to "
    "save game data if you continue.":
        "The save data is corrupt and needs to be erased. You will not be able to save game "
        "data if you continue.",
    "The Memory Card in Slot %1 is damaged and cannot be used. You will not be able to save "
    "game data if you continue.":
        "The save data cannot be used. You will not be able to save game data if you continue.",
    '"There is not enough free space on the Memory Card in Slot %1 to save. %2 requires %3 '
    "file(s) and %4 block(s) to save. Existing files may be loaded and overwritten. To manage "
    'the contents of your Memory Card, use the Memory Card Screen."':
        "There is not enough free space in system memory to save. %2 requires %3 file(s) and "
        "%4 block(s) to save. Existing files may be loaded and overwritten.",
    "The Memory Card in Slot %1 does not have sufficient space to save all types of new %2 "
    "save files.":
        "There is not enough space in system memory to save all types of new %2 save files.",
    '"Existing files may be loaded and overwritten. To manage the contents of your Memory '
    'Card, use the Memory Card Screen."':
        "Existing files may be loaded and overwritten.",
    "There is not enough free space on the Memory Card in Slot %1 to save. %2 requires %3 "
    "file(s) and %4 block(s) to save. Existing files may be loaded and overwritten.":
        "There is not enough free space in system memory to save. %2 requires %3 file(s) and "
        "%4 block(s) to save. Existing files may be loaded and overwritten.",
    "There is not enough free space on the Memory Card in Slot %1 to save new files. %2 "
    "requires %3 file(s) and %4 free block(s) to save a new %5 file and an additional %6 "
    "file(s) and %7 block(s) to overwrite. ":
        "There is not enough free space in system memory to save new files. %2 requires %3 "
        "file(s) and %4 free block(s) to save a new %5 file and an additional %6 file(s) and "
        "%7 block(s) to overwrite. ",
    "Overwrite the existing %1 %2 %3 on the Memory Card in Slot %4? Previously saved data "
    "will be lost.":
        "Overwrite the existing %1 %2 %3? Previously saved data will be lost.",
    "Ready to save. Do not touch the Memory Card in Slot %1 or the POWER Button.":
        "Ready to save. Do not turn off the console.",
    "Saving. Do not touch the Memory Card in Slot %1 or the POWER Button.":
        "Saving. Do not turn off the console.",
    "An error has occurred while saving to the Memory Card in Slot %1.":
        "An error has occurred while saving.",
    "The %1 %2 file on the Memory Card in Slot %3 is corrupt. This file must be deleted.":
        "The %1 %2 file is corrupt. This file must be deleted.",
    "Ready to Load. Do not touch the Memory Card in Slot %1 or the POWER Button.":
        "Ready to load. Do not turn off the console.",
    "Loading. Do not touch the Memory Card in Slot %1 or the POWER Button.":
        "Loading. Do not turn off the console.",
    "An error has occurred while loading from the Memory Card in Slot %1.":
        "An error has occurred while loading.",
    "Formatting will erase all previously saved data.":
        "This will erase all previously saved data.",
    "Formatting. Do not touch the Memory Card in Slot %1 or the POWER Button.":
        "Erasing. Do not turn off the console.",
    "Format failed. An error occurred while formatting the Memory Card in Slot %1.":
        "Erase failed. An error occurred while erasing the save data.",
    "Deleting. Do not touch the Memory Card in Slot %1 or the POWER Button.":
        "Deleting. Do not turn off the console.",
    "Delete failed. An error occurred while deleting game data from the Memory Card in Slot %1.":
        "Delete failed. An error occurred while deleting game data.",
    "Memory Card Slot %1": "System Memory",
}
_save_found = set()


def save_text(t):
    new = SAVE_TEXT.get(t.replace("\xa0", " "))
    if new is None:
        return t
    _save_found.add(t.replace("\xa0", " "))
    return new


def rewrite_loc(name, data, change):
    """A .loc string table: a LOCH header (0x14 bytes), then chunks of tag, size: LOCL holds a
    string count, their offsets from the chunk's start and the UTF-16 strings, each ended
    by two null characters (an empty one by one). Each string is passed through change(); the chunk is laid out
    again at its old size, padded, so the chunks after it (LOCT, the strings' names) stay
    put. Laid out unchanged, the file is the disc's."""
    if data[:4] != b"LOCH":
        raise SystemExit("%s: not the expected string table" % name)
    loc = struct.unpack("<I", data[4:8])[0]
    while data[loc:loc + 4] != b"LOCL":
        step = struct.unpack("<I", data[loc + 4:loc + 8])[0]
        if loc + 8 > len(data) or step == 0:
            raise SystemExit("%s: no LOCL chunk" % name)
        loc += step
    size, _, count = struct.unpack("<III", data[loc + 4:loc + 16])
    offs = struct.unpack("<%dI" % count, data[loc + 16:loc + 16 + 4 * count])
    strings = {}
    for o in sorted(set(offs)):
        a = loc + o
        e = a
        while data[e:e + 2] != b"\0\0":
            e += 2
        strings[o] = change(data[a:e].decode("utf-16-le"))
    body = bytearray()
    moved = {}
    first = 16 + 4 * count
    for o in sorted(strings):
        moved[o] = first + len(body)
        body += strings[o].encode("utf-16-le") + bytes(4 if strings[o] else 2)
    if first + len(body) > size:
        raise SystemExit("%s: the reworded strings do not fit" % name)
    chunk = struct.pack("<4sIII", b"LOCL", size, 0, count)
    chunk += struct.pack("<%dI" % count, *[moved[o] for o in offs]) + body
    chunk += bytes(size - len(chunk))
    return data[:loc] + chunk + data[loc + size:]


def text(data):
    """data/locale/feamer.loc: the riding hints and the save messages."""
    hints = 0

    def change(t):
        nonlocal hints
        new = BUTTON.sub(lambda m: BUTTON_NAMES[m.group(1)] + m.group(2) + "Button", t)
        new = STICK.sub(lambda m: "Left" + m.group(1) + "Stick", new)
        hints += BUTTON.search(t) is not None
        return save_text(new)
    out = rewrite_loc("feamer.loc", data, change)
    if hints != HINTS:
        raise SystemExit("feamer.loc: %d riding hints name a button, expected %d" % (hints, HINTS))
    return out


def save_messages(data):
    """data/memcard/mcamer.loc: the memory card screens' messages."""
    out = rewrite_loc("mcamer.loc", data, save_text)
    missing = set(SAVE_TEXT) - _save_found
    if missing:
        raise SystemExit("save messages not found: %r" % sorted(missing))
    return out


EDITS = {
    "data/config/input.cfg": controls,
    "data/config/input2.cfg": controls,
    "data/locale/feamer.loc": text,
    "data/memcard/mcamer.loc": save_messages,  # after feamer.loc: checks both were reworded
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
