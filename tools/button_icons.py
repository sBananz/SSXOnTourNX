#!/usr/bin/env python3
"""Switch button prompts: draws a Switch button over each of the game's GameCube button
icons, as replacement textures (the runtime's GCN_TEXTURES, default textures/ beside the
game). Drawn here from shapes and a system font; nothing is taken from the game.

  python tools/button_icons.py <out dir>

PATCHES does the same for pictures in a sheet of them, replacing only their rectangle.
ICONS names each icon texture by its hash (GCN_TEXDUMP's tex_<id>_<hash>.png, GCN_TEXLOG)
and the Switch button that now presses that pad button (CMakeLists.txt, PAD_MAP): the
pad's A, B, X, Y are the Switch's A, B, X, Y, Z is ZL, L and R are L and R, Start is +.
The style follows the Switch's own prompts: dark round face buttons with white letters,
rounded rectangles for the shoulders. Drawn SCALE times the icon's size, for sharpness.
"""
import os
import sys

# tools/dis.py would shadow the standard library's dis, which PIL imports.
sys.path = [p for p in sys.path if os.path.abspath(p or ".") != os.path.dirname(os.path.abspath(__file__))]
from PIL import Image, ImageDraw, ImageFont  # noqa: E402

SCALE = 4

# hash -> (Switch button, icon size)
ICONS = {
    0x7640cf547ee42b1b: ("A", (32, 32)),  # the green A
    0x81dc0d646bd44b0b: ("B", (32, 32)),  # the red B
    0xf7100d75849db439: ("X", (32, 32)),  # the grey X
    0xa5f1be6676a168de: ("Y", (32, 32)),  # the grey Y
    0x34be14b817d2269c: ("R", (32, 32)),  # the grey R shoulder (the map's Past Events)
    # The rest of the menus' icon set (screens.viv, cafe/artAssets/NGC/icons/*.big), not yet
    # seen on screen but replaced all the same: Z, Start and the two sticks.
    0xbf44a2616ada2de2: ("ZL", (64, 32)),  # the purple Z (l2 and r2 are the same picture)
    0x9ad8e1445cb71c54: ("+", (16, 16)),  # the grey Start
    0x5d5ca150471fff12: ("LS", (64, 64)),  # the Control Stick
    0x8d3019907748347d: ("RS", (64, 64)),  # the yellow C stick
}

# Pictures inside a sheet of them, replaced as a patch (<hash>@x,y,w,h.rgba): only that
# rectangle of the texture changes, the rest of the sheet staying the game's own.
# hash -> [(button, (x, y, w, h))], in the texture's own texels.
PATCHES = {
    # The race HUD's sheet (256x256): the recover prompt's red B -- recovering is the
    # pad's Y now (data/config/input.cfg via tools/disc_files.py) -- and the C stick of
    # the monster-trick prompt, which the Switch's right stick works.
    0x57dd34af389687ed: [("Y", (42, 34, 30, 30)), ("RS", (114, 34, 42, 42))],
    # The menus' L shoulder: the button in the top left of a 64x64 texture, the rest of it
    # all but clear.
    0x4b6d1ede15d46bdf: [("L", (0, 0, 32, 32))],
}

FONTS = ["arialbd.ttf", "C:/Windows/Fonts/arialbd.ttf", "DejaVuSans-Bold.ttf",
         "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"]


def font(px):
    for f in FONTS:
        try:
            return ImageFont.truetype(f, px)
        except OSError:
            pass
    return ImageFont.load_default(px)


def centred_text(d, box, text, px, fill):
    f = font(px)
    l, t, r, b = d.textbbox((0, 0), text, font=f)
    x = (box[0] + box[2]) / 2 - (l + r) / 2
    y = (box[1] + box[3]) / 2 - (t + b) / 2
    d.text((x, y), text, font=f, fill=fill)


def draw(button, w, h):
    W, H = w * SCALE, h * SCALE
    # Drawn at twice the size again and reduced, for smooth edges.
    S = 2
    im = Image.new("RGBA", (W * S, H * S), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    dark, rim, white = (40, 40, 44, 255), (235, 235, 235, 255), (255, 255, 255, 255)
    m = int(min(W, H) * S * 0.06)
    if button in ("LS", "RS"):  # a stick seen from above: a ridged cap with L or R on it
        side = min(W, H) * S - 2 * m
        x0, y0 = (W * S - side) // 2, (H * S - side) // 2
        box = (x0, y0, x0 + side, y0 + side)
        d.ellipse(box, fill=rim)
        inset = max(2, side // 14)
        d.ellipse((box[0] + inset, box[1] + inset, box[2] - inset, box[3] - inset), fill=dark)
        ring = side * 0.2
        d.ellipse((box[0] + ring, box[1] + ring, box[2] - ring, box[3] - ring), outline=(120, 120, 126, 255),
                  width=max(2, side // 22))
        centred_text(d, box, button[0], int(side * 0.4), white)
        return im.resize((W, H), Image.LANCZOS)
    if button in ("A", "B", "X", "Y", "+", "-"):
        side = min(W, H) * S - 2 * m
        x0, y0 = (W * S - side) // 2, (H * S - side) // 2
        box = (x0, y0, x0 + side, y0 + side)
        d.ellipse(box, fill=rim)
        inset = max(2, side // 14)
        d.ellipse((box[0] + inset, box[1] + inset, box[2] - inset, box[3] - inset), fill=dark)
        if button in ("+", "-"):
            c, arm, th = (box[0] + box[2]) / 2, side * 0.26, side * 0.09
            d.rectangle((c - arm, (box[1] + box[3]) / 2 - th, c + arm, (box[1] + box[3]) / 2 + th), fill=white)
            if button == "+":
                cy = (box[1] + box[3]) / 2
                d.rectangle((c - th, cy - arm, c + th, cy + arm), fill=white)
        else:
            centred_text(d, box, button, int(side * 0.62), white)
    else:  # L R ZL ZR: a rounded rectangle, as wide as the icon allows
        bw = W * S - 2 * m
        bh = min(H * S - 2 * m, int(bw * 0.62))
        x0, y0 = m, (H * S - bh) // 2
        box = (x0, y0, x0 + bw, y0 + bh)
        r = bh // 3
        d.rounded_rectangle(box, r, fill=rim)
        inset = max(2, bh // 14)
        d.rounded_rectangle((box[0] + inset, box[1] + inset, box[2] - inset, box[3] - inset), r - inset, fill=dark)
        centred_text(d, box, button, int(bh * (0.62 if len(button) == 1 else 0.5)), white)
    return im.resize((W, H), Image.LANCZOS)


def main():
    if len(sys.argv) != 2:
        raise SystemExit(__doc__)
    out = sys.argv[1]
    os.makedirs(out, exist_ok=True)
    for h, (button, (w, hgt)) in ICONS.items():
        im = draw(button, w, hgt)
        with open(os.path.join(out, "%016x.rgba" % h), "wb") as f:
            f.write(im.tobytes())
        im.save(os.path.join(out, "%016x.png" % h))  # to look at; the runtime reads .rgba
    n = len(ICONS)
    for h, patches in PATCHES.items():
        for button, (x, y, w, hgt) in patches:
            im = draw(button, w, hgt)
            name = "%016x@%d,%d,%d,%d" % (h, x, y, w, hgt)
            with open(os.path.join(out, name + ".rgba"), "wb") as f:
                f.write(im.tobytes())
            im.save(os.path.join(out, name + ".png"))
            n += 1
    print("wrote %d icons to %s" % (n, out))


if __name__ == "__main__":
    main()
