#!/usr/bin/env python3
"""Switch Pro Controller pictures: replaces the game's GameCube controller pictures (the
tutorial lessons' pad and the Controls screen's) with art/pro_controller.png, as replacement
textures (the runtime's GCN_TEXTURES, default textures/ beside the game).

  python tools/pad_pictures.py <out dir> [<image.iso>]
  python tools/pad_pictures.py --installer <out dir>

--installer writes what the web installer (SSXOnTourNX-installer) ships: every picture that
needs nothing from the disc, and the Controls screen's new lines as a mask (paper_lines.mask,
one byte a texel at SCALE times the paper's size). The installer reads the paper from the
player's image and finishes it as read_paper, upscale and blend do here, in the same integer
steps, so the two make the same bytes.

The art is placed by matching its buttons to the GameCube pad's in the game's texture. The
lessons' pointers are hidden (LESSON_POINTER).

The Controls screen labels each button with a line the game draws to the GameCube button.
Those cannot all land on the Switch buttons that do those jobs (tools/disc_files.py: B jump,
Y boost, A handplant, X reset, ZL and ZR grabs, + pause), so with the image given the game's
lines are hidden (their 8x8 texture made clear) and drawn again, from where each left its
label to the Switch button, into the screen's paper backing: that texture is read from the
image (controlsetup.gsh in data/fe/screens/screens.viv), the lines drawn on it, and the
result used in its place. Nothing taken from the game is kept in this repository.

Replacements are drawn at SCALE times the texture's size, for sharpness.
"""
import hashlib
import importlib.util
import os
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
# tools/dis.py would shadow the standard library's dis, which PIL imports.
sys.path = [p for p in sys.path if os.path.abspath(p or ".") != HERE]
import numpy as np  # noqa: E402
from PIL import Image, ImageChops, ImageDraw  # noqa: E402

ART = os.path.join(HERE, "..", "art", "pro_controller.png")
SCALE = 4

# The art's buttons (pro_controller.png, 880x656), and how far from its centre a line to it
# stops (art pixels): at the button's edge, as the game's lines do.
PRO = {
    "LS": (235, 222), "DP": (323, 316), "+": (508, 157), "-": (370, 157),
    "A": (668, 222), "B": (617, 266), "X": (617, 177), "Y": (565, 222), "RS": (513, 316),
    "L": (255, 93), "R": (625, 93), "ZL": (255, 42), "ZR": (625, 42),
}
EDGE = {"LS": 60, "RS": 60, "DP": 56, "+": 18, "-": 18, "A": 26, "B": 26, "X": 26, "Y": 26,
        "L": 14, "R": 14, "ZL": 12, "ZR": 12}


def fit(targets):
    """Uniform scale and offset taking the art's named buttons nearest to `targets`."""
    keys = list(targets)
    P = np.array([PRO[k] for k in keys], float)
    G = np.array([targets[k] for k in keys], float)
    Pc, Gc = P - P.mean(0), G - G.mean(0)
    s = (Pc * Gc).sum() / (Pc * Pc).sum()
    return s, G.mean(0) - s * P.mean(0)


def place(canvas_w, canvas_h, s, t, scale=SCALE):
    """The art at scale s, offset t (canvas texels), on a clear canvas `scale` times the size."""
    art = Image.open(ART).convert("RGBA")
    big = art.resize((round(art.width * s * scale), round(art.height * s * scale)), Image.LANCZOS)
    out = Image.new("RGBA", (canvas_w * scale, canvas_h * scale), (0, 0, 0, 0))
    out.alpha_composite(big, (round(t[0] * scale), round(t[1] * scale)))
    return out


def write(out_dir, name, im):
    with open(os.path.join(out_dir, name + ".rgba"), "wb") as f:
        f.write(im.tobytes())
    im.save(os.path.join(out_dir, name + ".png"))  # to look at; the runtime reads .rgba


# ---- The lessons' pad: three textures side by side, at these places in a 192x136 area ----
LESSON_SIZE = (192, 136)
LESSON_TILES = {
    0x76a246143b5e68f0: (0, 0, 128, 128),
    0x768eaf73e7280517: (128, 2, 64, 128),
    0xbd1a55a1db2328e6: (9, 128, 32, 8),
}
# A lesson's pointer (this 8x2 texture, stretched) runs from its label to the GameCube button
# the lesson is about. The Switch's buttons are not where the GameCube's were -- B, which
# jumps, is below the others where the GameCube's A was among them -- so no one placing of
# the art puts every lesson's pointer on the right one: it is hidden, the lesson's text
# naming the Switch button (tools/disc_files.py).
LESSON_POINTER = 0xedd9426483c9ef3b
LESSON_TARGETS = {  # the GameCube pad's buttons in that area -> the Switch's that do their job
    "LS": (43, 49), "DP": (66, 84), "+": (88, 46), "B": (133, 41), "Y": (121, 57),
    "A": (150, 35), "RS": (115, 80),
}

# ---- The Controls screen ----
CONTROLS = 0x5278da47df2f0675  # the pad, 256x256
CONTROLS_TARGETS = {  # the GameCube pad's buttons, in its texels
    "LS": (65, 110), "DP": (93, 162), "+": (130, 108), "B": (195, 111), "Y": (173, 128),
    "A": (218, 102), "RS": (165, 163),
}
LINES = 0x5265530314432984  # the 8x8 texture the game draws its callout lines with
PAPER = 0xa2171dfce047bfb6  # the paper behind pad and labels, 256x128, CI8 (RGB5A3 palette)
PAPER_SIZE = (256, 128)
PAPER_AT = ("data/fe/screens/screens.viv", "data/fe/screens/ssx/fe/options/controlsetup.big", "controlsetup.gsh", 168352,
            "abf14cc5")  # the archive, the screen's archive in it, the texture pack, texels at, sha1
# Where on the screen a point of the pad's texture is, in the paper's texels (measured: the
# pad's quad is tilted, the paper's rotated).
PAD_TO_PAPER = np.array([[0.515991, 0.004994, 62.307218],
                         [-0.002357, 0.439869, 14.239382],
                         [0.000014, 0.0, 1.0]])
# Where each of the game's lines left its label (paper texels), the Switch button now doing
# that label's job, and any bends on the way (art pixels).
CALLOUTS = [
    ((65.34, 38.97), "L"),    # Punch/Grab
    ((153.14, 31.39), "R"),   # Punch/Grab
    ((106.52, 27.47), "+"),   # Pause
    ((196.51, 24.21), "X"),   # Reset
    ((193.30, 41.86), "ZR"),  # Grab (the third and fourth grabs are ZL and ZR)
    ((190.07, 54.06), "A"),   # Handplant
    ((191.84, 69.47), "B"),   # Jump
    ((191.57, 90.65), "Y", [(585, 300)]),  # Boost/Tweak/Wipeout Recovery: bent under B, not through it
    ((73.09, 62.91), "LS"),   # Turn/Tuck
    ((69.47, 88.73), "DP"),   # Spin/Flip
    ((137.29, 96.79), "RS"),  # Trick Stick
]
LINE_RGB = (248, 200, 51)
LINE_WIDTH = 1.4  # paper texels, about the game's 6 pixels


# ---- Reading the paper from the image ----
def fst_files(f):
    spec = importlib.util.spec_from_file_location("disc_files", os.path.join(HERE, "disc_files.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod.fst_files(f)


def big_entries(b):
    n = struct.unpack(">I", b[8:12])[0]
    p, out = 16, {}
    for _ in range(n):
        o, s = struct.unpack(">II", b[p:p + 8])
        e = b.index(b"\0", p + 8)
        out[b[p + 8:e].decode()] = (o, s)
        p = e + 1
    return out


def refpack(d):
    """EA's RefPack (the 10 FB header): LZ77 with literal runs."""
    b0, p = d[0], 2
    if b0 & 0x01:
        p += 4 if b0 & 0x80 else 3
    n = 4 if b0 & 0x80 else 3
    size = int.from_bytes(d[p:p + n], "big")
    p += n
    out = bytearray()
    while p < len(d):
        c = d[p]
        if c < 0x80:
            plain, ln, off = c & 3, ((c & 0x1C) >> 2) + 3, ((c & 0x60) << 3) + d[p + 1] + 1
            p += 2
        elif c < 0xC0:
            plain, ln, off = (d[p + 1] >> 6) & 3, (c & 0x3F) + 4, ((d[p + 1] & 0x3F) << 8) + d[p + 2] + 1
            p += 3
        elif c < 0xE0:
            plain, ln = c & 3, ((c & 0x0C) << 6) + d[p + 3] + 5
            off = ((c & 0x10) << 12) + (d[p + 1] << 8) + d[p + 2] + 1
            p += 4
        elif c < 0xFC:
            plain, ln, off = ((c & 0x1F) << 2) + 4, 0, 0
            p += 1
        else:
            out += d[p + 1:p + 1 + (c & 3)]
            break
        out += d[p:p + plain]
        p += plain
        for _ in range(ln):
            out.append(out[-off])
    if len(out) != size:
        raise SystemExit("refpack: %d bytes, expected %d" % (len(out), size))
    return bytes(out)


def rgb5a3(v):
    if v & 0x8000:
        return ((v >> 10) & 31) * 255 // 31, ((v >> 5) & 31) * 255 // 31, (v & 31) * 255 // 31, 255
    return ((v >> 8) & 15) * 17, ((v >> 4) & 15) * 17, (v & 15) * 17, ((v >> 12) & 7) * 255 // 7


def read_paper(iso):
    archive, inner, pack, at, sha = PAPER_AT
    with open(iso, "rb") as f:
        off, size = fst_files(f)[archive]
        f.seek(off)
        viv = f.read(size)
    o, s = big_entries(viv)[inner]
    screen = viv[o:o + s]
    o, s = big_entries(screen)[pack]
    gsh = refpack(screen[o:o + s])
    w, h = PAPER_SIZE
    texels = gsh[at:at + w * h]
    if hashlib.sha1(texels).hexdigest()[:8] != sha:
        raise SystemExit("pad_pictures: the Controls screen's paper is not where expected (another disc?)")
    pal = struct.unpack(">256H", gsh[at + w * h + 32:at + w * h + 32 + 512])
    lut = np.array([rgb5a3(v) for v in pal], np.uint8)
    idx = np.frombuffer(texels, np.uint8)
    img = np.zeros((h, w), np.uint8)
    k = 0
    for ty in range(0, h, 4):  # CI8: 8x4 tiles
        for tx in range(0, w, 8):
            img[ty:ty + 4, tx:tx + 8] = idx[k:k + 32].reshape(4, 8)
            k += 32
    return Image.fromarray(lut[img], "RGBA")


def upscale(img):
    """The paper SCALE (4) times larger, in integers the installer repeats exactly: colours
    weighted by alpha, each output texel the bilinear mix of the four nearest (weights in
    eighths, edges clamped), the weighting then removed."""
    a = np.asarray(img, np.int64)
    h, w = a.shape[:2]
    pre = a.copy()
    pre[..., :3] = (a[..., :3] * a[..., 3:4] + 127) // 255
    # Output texel 4i+j samples at i + (2j-3)/8: the texels i-1/i or i/i+1, weights in eighths.

    def axis(n):
        i = np.arange(n * 4) // 4
        j = np.arange(n * 4) % 4
        first = np.where(j < 2, i - 1, i)
        frac = np.array([5, 7, 1, 3])[j]  # eighths of the second texel
        return np.clip(first, 0, n - 1), np.clip(first + 1, 0, n - 1), frac
    x0, x1, fx = axis(w)
    y0, y1, fy = axis(h)
    fx, fy = fx[None, :, None], fy[:, None, None]
    p00, p01 = pre[y0][:, x0], pre[y0][:, x1]
    p10, p11 = pre[y1][:, x0], pre[y1][:, x1]
    v = ((8 - fy) * ((8 - fx) * p00 + fx * p01) + fy * ((8 - fx) * p10 + fx * p11) + 32) // 64
    al = v[..., 3:4]
    rgb = np.where(al > 0, np.minimum(255, (v[..., :3] * 255 + al // 2) // np.maximum(al, 1)), 0)
    return np.concatenate([rgb, al], axis=2).astype(np.uint8)


def blend(rgba, mask):
    """The line colour laid over `rgba` through `mask` (0-255), in integers."""
    a = rgba.astype(np.int64)
    m = mask.astype(np.int64)[..., None]
    src = np.array(LINE_RGB + (255,), np.int64)
    return ((a * (255 - m) + src * m + 127) // 255).astype(np.uint8)


def callouts(s, t):
    """The new lines, in the paper's texels: from where each of the game's left its label to
    the edge of the Switch button doing that job."""
    def to_paper(art_xy):
        u, v = s * np.array(art_xy, float) + t
        x, y, z = PAD_TO_PAPER @ [u, v, 1.0]
        return np.array([x / z, y / z])

    out = []
    for start, button, *bends in CALLOUTS:
        pts = [np.array(start, float)] + [to_paper(b) for b in (bends[0] if bends else [])]
        centre = to_paper(PRO[button])
        edge = np.linalg.norm(to_paper(np.array(PRO[button]) + [EDGE[button], 0]) - centre)
        v = centre - pts[-1]
        pts.append(pts[-1] + v * max(0.0, 1 - edge / np.linalg.norm(v)))
        out.append((pts, button))
    return out


# The shoulder buttons' outlines in the art, which a line to another button passes behind
# (the round buttons by their EDGE).
SHOULDERS = {"L": (172, 72, 338, 112), "R": (542, 72, 708, 112), "ZL": (188, 22, 322, 62), "ZR": (558, 22, 692, 62)}
# Lines drawn over the other buttons instead: R's label is above ZR, so its line crosses ZR,
# and broken there it reads as going behind the picture.
OVER = {"R"}


def line_mask(size, lines, width, to_texels=None, art_at=None):
    """The lines' coverage (an L image of `size`, SCALE times its texture's size)."""
    return _lines(Image.new("RGBA", size), lines, width, to_texels, art_at, mask_only=True)


def draw_lines(im, lines, width, to_texels=None, art_at=None):
    return _lines(im, lines, width, to_texels, art_at)


def _lines(im, lines, width, to_texels=None, art_at=None, mask_only=False):
    """Draw `lines` (paper texels, `width` wide) onto `im` (SCALE times its texture's size),
    mapped into its texture's texels by `to_texels`; drawn four times larger again and
    reduced, for smooth edges. With `art_at` (the art's scale and offset in those texels),
    each line passes behind the buttons other than its own."""
    k = 4
    layer = Image.new("L", (im.width * k, im.height * k), 0)
    f = SCALE * k
    for pts, button in lines:
        one = Image.new("L", layer.size, 0)
        d = ImageDraw.Draw(one)
        w = width * f
        if to_texels:
            # The width too: a paper texel across the line, in this texture's texels.
            a, b = pts[0], pts[1]
            n = np.array([b[1] - a[1], a[0] - b[0]]) / np.linalg.norm(b - a)
            w *= np.linalg.norm(to_texels(a + n) - to_texels(a))
            pts = [to_texels(p) for p in pts]
        for a, b in zip(pts, pts[1:]):
            d.line([tuple(a * f), tuple(b * f)], fill=255, width=round(w))
        for p in pts:  # round ends and joins
            d.ellipse((p[0] * f - w / 2, p[1] * f - w / 2, p[0] * f + w / 2, p[1] * f + w / 2), fill=255)
        if art_at and button not in OVER:
            s, t = art_at
            for other, (x, y) in PRO.items():
                if other == button:
                    continue
                if other in SHOULDERS:
                    x0, y0, x1, y1 = SHOULDERS[other]
                    (u0, v0), (u1, v1) = (s * np.array([x0, y0]) + t) * f, (s * np.array([x1, y1]) + t) * f
                    d.rounded_rectangle((u0, v0, u1, v1), (v1 - v0) / 3, fill=0)
                else:
                    (u, v), r = (s * np.array([x, y], float) + t) * f, s * EDGE[other] * f
                    d.ellipse((u - r, v - r, u + r, v + r), fill=0)
        layer = ImageChops.lighter(layer, one)
    mask = layer.resize(im.size, Image.LANCZOS)
    if mask_only:
        return mask
    im.paste(Image.new("RGBA", im.size, LINE_RGB + (255,)), (0, 0), mask)
    return im


def paper_picture(paper, mask):
    """The Controls screen's paper with the new lines: read_paper's image, upscaled, lined."""
    return Image.fromarray(blend(upscale(paper), np.asarray(mask)), "RGBA")


def main():
    installer = len(sys.argv) == 3 and sys.argv[1] == "--installer"
    if installer:
        del sys.argv[1]
    if len(sys.argv) not in (2, 3):
        raise SystemExit(__doc__)
    out = sys.argv[1]
    iso = sys.argv[2] if len(sys.argv) == 3 else None
    os.makedirs(out, exist_ok=True)
    n = 0
    s, t = fit(LESSON_TARGETS)
    area = place(*LESSON_SIZE, s, t)
    for h, (x, y, w, hgt) in LESSON_TILES.items():
        write(out, "%016x" % h, area.crop((x * SCALE, y * SCALE, (x + w) * SCALE, (y + hgt) * SCALE)))
        n += 1
    write(out, "%016x" % LESSON_POINTER, Image.new("RGBA", (8, 2), (0, 0, 0, 0)))
    n += 1
    s, t = fit(CONTROLS_TARGETS)
    pad = place(256, 256, s, t)
    if iso or installer:
        # The lines go on the paper, and on the pad as well where they cross it: it is drawn
        # over the paper.
        lines = callouts(s, t)
        mask = line_mask((PAPER_SIZE[0] * SCALE, PAPER_SIZE[1] * SCALE), lines, LINE_WIDTH)
        if installer:
            with open(os.path.join(out, "paper_lines.mask"), "wb") as f:
                f.write(mask.tobytes())
        else:
            write(out, "%016x" % PAPER, paper_picture(read_paper(iso), mask))
        back = np.linalg.inv(PAD_TO_PAPER)

        def to_pad(p):
            x, y, z = back @ [p[0], p[1], 1.0]
            return np.array([x / z, y / z])

        draw_lines(pad, lines, LINE_WIDTH, to_pad, (s, t))
        write(out, "%016x" % LINES, Image.new("RGBA", (8, 8), (0, 0, 0, 0)))
        n += 2
    write(out, "%016x" % CONTROLS, pad)
    n += 1
    if not iso and not installer:
        print("pad_pictures: no disc image given, so the Controls screen keeps the game's callout lines")
    print("wrote %d pictures to %s" % (n, out))


if __name__ == "__main__":
    main()
