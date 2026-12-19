<h1 align="center">SSXOnTourNX</h1>

<p align="center">
  <b>SSX On Tour running natively on the Nintendo Switch.</b><br>
  The GameCube version, statically recompiled: widescreen, Switch controls and button prompts, on the console's normal clocks.
</p>

<p align="center">
  <img alt="Status: preview" src="https://img.shields.io/badge/status-preview%20(0.9)-yellow">
  <img alt="Platform: Nintendo Switch homebrew" src="https://img.shields.io/badge/platform-Nintendo%20Switch%20(homebrew)-e60012">
  <a href="LICENSE"><img alt="License: MIT" src="https://img.shields.io/badge/license-MIT-green"></a>
</p>

> [!IMPORTANT]
> **You need your own copy of SSX On Tour for the GameCube (USA version, GXOE69).** No disc image or game data is
> included: the installer reads your copy in your browser and puts it in the package for you. Keep the package to
> yourself.

## Playing

**👉 [Open the SSXOnTourNX installer](https://sbananz.github.io/SSXOnTourNX-installer/)**. It runs in Chrome, Edge or
Firefox on any computer. Nothing to install, and no build.

**You need:**
- Your own **SSX On Tour for GameCube, USA version**, as a plain disc image (`.iso`, 1.4 GB). A compressed image
  (`.rvz`, `.ciso`, `.nkit`) has to be converted to `.iso` first, for example with Dolphin.
- A **Switch with custom firmware** and the Homebrew Menu, with about 1.5 GB free on the SD card.

**Then:**
1. **Choose your disc image** on the installer page. It checks that it is the USA release.
2. **Create SSXOnTourNX.zip** (about 1.4 GB). It downloads straight to your computer.
3. **Extract the zip to the root of your SD card.** You get `sdmc:/switch/ssxot/`.
4. Open the **Homebrew Menu by holding R while starting any game** (not from the Album, which doesn't give homebrew
   enough memory) and start **SSX On Tour**.

Your disc image is read on your own computer and is **never uploaded**. The page only downloads the program and checks
its fingerprint.

To update, make the **update package** on the same page (the program, README and licences only) and extract it the
same way. Your saves (`sdmc:/switch/ssxot/saves/`) stay as they are.

### Controls

Riding is laid out as in the other SSX ports on Switch: **B** jump, **Y** boost (tap to recover), **A** handplant,
**R L ZL ZR** the four grabs, **X** or **−** reset, **left stick** steer and spin, **right stick** monster tricks,
**+** pause. In menus **A** selects and **B** goes back. The lessons and the Controls screen show the Switch's buttons.

### Known issues (0.9)

- The busiest seconds of some races drop below 30 FPS (to about 23 at worst). What was tried is in
  [PORTING_PLAN.md](PORTING_PLAN.md#speed-switch).

## How it works

The game's PowerPC code is translated to C ahead of time with
[gcn-recomp](https://github.com/ethannicholas/gcn-recomp) by Ethan Nicholas, which also provides the GameCube runtime
(graphics, audio, memory card, controllers). Function boundaries come from
[decomp-toolkit](https://github.com/encounter/decomp-toolkit). This repository holds what is specific to SSX On Tour:

| Path | |
|---|---|
| `analysis/` | the function layout (dtk symbols and splits) |
| `recomp/` | the recompiler's tables: native replacements, idle loops, names, patches |
| `src/` | native replacements for hot game functions, and the game's defaults (widescreen) |
| `patches/gcn-recomp-ssxot.patch` | changes to gcn-recomp, on top of upstream `9e93f1b` |
| `tools/disc_files.py` | the Switch control layout, button names and save messages, made from your disc |
| `tools/button_icons.py`, `tools/pad_pictures.py`, `art/` | the Switch button prompts and controller pictures |
| `PORTING_PLAN.md` | status, the game's mechanisms, and the Switch speed work |

This repository contains no game code or data.

## Building

You need your own disc image, `SSX On Tour.iso`, in the repository root.

- **PC** (Windows, clang + CMake + Ninja): `tools/setup.sh` (fetches gcn-recomp and applies the patch), then
  `build.ps1`.
- **Switch**: `./build_switch.sh` (devkitPro in Docker) makes `dist/switch/ssxot/`, with the program, the changed disc
  files and the pictures. Copy it to `sdmc:/switch/` and put your disc image in `sdmc:/switch/ssxot/rom/`.

A build contains code translated from your copy of the game.

## Credits

- [gcn-recomp](https://github.com/ethannicholas/gcn-recomp) by Ethan Nicholas: the recompiler and GameCube runtime.
- [decomp-toolkit](https://github.com/encounter/decomp-toolkit) by encounter: function analysis.
- [libnx](https://github.com/switchbrew/libnx), [devkitPro](https://devkitpro.org), [SDL](https://www.libsdl.org)
  and [Mesa](https://www.mesa3d.org).
- The installer is adapted from [SSX3NX-installer](https://github.com/sBananz/SSX3NX-installer), from
  [defjam-sw-installer](https://github.com/R-drg/defjam-sw-installer) by R-drg and
  [nfsmw-nx-installer](https://github.com/StevensND/nfsmw-nx-installer) by StevensND.

## Licence

MIT (`LICENSE`). gcn-recomp is MIT too; the licences of everything in the Switch program are in the installer's
`release/LICENSES.txt`.

<sub>SSX and SSX On Tour are trademarks of Electronic Arts; SSX On Tour © 2005 Electronic Arts Inc. This is an
unofficial fan project, not affiliated with, endorsed or sponsored by Electronic Arts or Nintendo.</sub>
