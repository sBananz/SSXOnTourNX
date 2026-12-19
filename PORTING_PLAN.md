# SSXOT port plan (SSX On Tour, GameCube GXOE69 -> PC -> Switch)

The GameCube disc is the source, not the Xbox one: only it has the Nintendo guest riders.
The pipeline is gcn-recomp (static PowerPC -> C recompiler + GameCube runtime), not
xboxrecomp; the Switch shell, builder and installer workflow follow SSX3NX.

## Status
- [x] Step 1: function layout. dtk 1.9.1 `analysis/symbols.txt` (13,146 functions, ~100%
      of .text), SDK functions named by pattern (`tools/find_sdk.py`, `recomp/names.txt`).
- [x] Step 2: PC build. Boots, menus, races (Elise, Alpine Assault) play through; a long
      session ran clean after the module-binding fix.
- [x] Step 3: Switch build. `build_switch.sh` makes dist/switch/ssxot/ssxot.nro (devkitPro in
      Docker, GL ES 3.2 on Mesa). Runs on hardware: menus, races, Switch controls and prompts.
- [~] Step 4: release. v0.9.0 published 2026-12-19 (github.com/sBananz/SSXOnTourNX, web installer
      sBananz/SSXOnTourNX-installer, which repeats `tools/disc_files.py` and `pad_pictures.py` in
      JavaScript, byte for byte). Done: 16:9 (the game's own widescreen, default on), saves,
      audio (native output, time stretch). Left for 1.0: the heaviest race seconds drop to ~23
      fps (see Speed); USA disc only. (Closing the game closes the launcher too, as for any
      title-override homebrew: HOME > Close ends the title before the program can act.)

## Game-specific mechanisms
- Virtual memory: the game pages a 24 MB window (0x7E000000-0x7F7FFFFF) through ARAM
  with the SDK VM library: DSI handler at 0x80330AF8 (copied to 0x300) -> 0x80330BEC.
  Needed the runtime's fault_bind and congruence-class tlbie (patches/).
- Audio banks (.abk, ABKC) carry straight-line native code that calls the audio API via
  an import table at 0x803CEFA0. `tools/abk_modules.py` (DOL_FIXUP) patches and appends
  the 120 distinct bank modules at 0x81800000; the runtime binds loaded copies by content.
- Built with GCC/SN ProDG (no `_rom_copy_info`, GCC-style `.ctors`).

## Controls and button prompts
- The pad is Nintendo-labelled (CMakeLists.txt `PAD_MAP`): Switch A/B/X/Y press the pad's
  A/B/X/Y, L and R the pad's L and R, ZL the pad's Z, ZR the pad's L+R together, - is X.
- The game's riding controls are a text script on the disc, `data/config/input.cfg` and
  `input2.cfg` (control schemes 1 and 2). `tools/disc_files.py` writes edited copies from
  the user's image into `disc_files/`, which the runtime reads in place of the disc's:
  B jump, Y boost/tweak (tap to recover), A handplant, X reset, grabs R L ZL ZR (the
  game's Trick1-4: R, L, Z, R+L). Z no longer changes camera or toggles frame stepping.
  Menus were already A select / B back (the Flash-style screens' AptNext/AptPrevious);
  the code-drawn menus' back moved from Y to B.
- Button prompts are 32x32 textures (green A, red B, grey X and Y). `tools/button_icons.py`
  draws Switch buttons at 4x into `textures/<hash>.rgba`, which the runtime swaps in.
  Hashes come from `GCN_TEXDUMP` (tex_<id>_<hash>.png). The map's grey R (Past Events) is
  drawn as the Switch's R. The whole icon set is `screens.viv` > `cafe/artAssets/NGC/icons/`
  (one CI8 texture per .big; the runtime's hash of each computed offline matched the five in
  use): its L, Z, Start and two sticks are replaced too, though no recorded session has shown
  them (three long replays dumped ~2000 textures: only A, B, X, Y among the small ones).
- The GameCube controller pictures are the user's Pro Controller art (`art/pro_controller.png`,
  from the SSX 3 port), placed by `tools/pad_pictures.py`. The lessons' pad is three tiles
  (found with `GCN_DRAWLOG`); their pointer (an 8x2 texture stretched from the label to the
  GameCube button) is hidden, since the Switch's face buttons are not where the GameCube's
  were, and the lesson texts name the Switch buttons instead (`feamer.loc`, rewritten by
  `tools/disc_files.py`: the LOCL string chunk keeps its size so LOCT after it stays put).
  The Controls screen draws its callout lines with an 8x2 texture too: made clear, and the
  lines drawn again from each label to the Switch button doing that job, on the screen's
  paper backing (read from the disc: `controlsetup.gsh`, RefPack in `screens.viv`) and on
  the pad where they cross it. Where the textures land on screen was measured by replacing
  them with marker grids (`PAD_TO_PAPER`); `GCN_TEXDUMP_ALPHA=1` dumps with the alpha.
- The memory card messages (`mcamer.loc`, and the autosave ones in `feamer.loc`) are
  reworded as a Switch game words them (`SAVE_TEXT` in `tools/disc_files.py`): system
  memory, "do not turn off the console". A .loc's strings each end in two null characters
  (an empty one in one), which the rewriter keeps: an unchanged table comes out as the disc's.
- Text changes change the back-edge count of the game's text code, i.e. virtual time: a
  session replays exactly only with the disc files it was recorded with. Recordings before
  2026-12-19 used the control scripts alone (kept in `build-switch/disc_files_2026-12-19`).
- The race HUD's prompts are cells of one 256x256 sheet (57dd34af389687ed): the recover
  prompt's red B (now drawn as Y, recovering being Y) and the monster-trick C stick (now the
  right stick). They are patched as rectangles (`<hash>@x,y,w,h.rgba`, PATCHES in the tool),
  the rest of the sheet staying the game's. Found with `GCN_DRAWLOG=<frame>` on a replay of
  a session showing the prompt: the HUD draws are the last, orthographic ones.

## Speed (Switch)
- Benchmark: an unpaced replay (`--fast`) of a recorded race, the race's frames over host
  seconds from the `[clock] virtual` lines (GCN_CLOCKLOG). A paced replay cannot run faster
  than the session it was recorded in, so it hides gains. `tools/switch_run.sh` with
  `GCN_EXIT_AFTER_REPLAY` runs it unattended; `GCN_PROFILE=-` streams a profile in the log.
- 2026-12-11, race of saves/inputs/20261211-185732 (frames 2570-3630): 12.6 fps; 13.1 with
  the inline RAM fast path for guest loads and stores.
- Where the time goes: the guest's own code, about 70% of the main thread plus about 20% on
  the audio thread (one runs at a time). The GPU side (front end, transform, render) is
  idle most of the time. The profile is flat across thousands of guest functions: the cost
  is the translation's per-instruction overhead, not a hot spot. A `restrict` CPU pointer
  in the generated functions (so guest registers can stay in host registers) changed
  nothing measurable (13.2). Next: what the generated code does per instruction (CR and
  XER updates, the clock count at back edges, float conversions).
- 2026-12-19, race of saves/inputs/20261214-100441 (frames 5600-7380): 29.3 fps unpaced,
  slowest tenth of seconds 23 fps, 45% of seconds under 30. The slow seconds are the ones
  with the most guest work (above ~195k back-edges a frame), not hitches; the guest CPU is
  busy the whole race. Tried for those drops, none usable:
  - Draw detail: the visual-effects debug menu's toggles are live words from `0x803CCC0C`
    (built by `fn_8018DE5C`). Turning everything off saves only ~22% in the heavy seconds;
    meshes alone 12%, terrain patches 5% (and the slope's snow surface disappears),
    emitters 2%, the rest ~0. Its "Far Plane" is the fog's; no draw distance found.
  - "AI Frames per Render Frame" (`0x803CCC0C`): no effect.
  - Clock catch-up (`GCN_CATCHUP=1`): the main loop (`fn_801FF008`) steps in 60 Hz ticks and
    can take several per frame, but on the Switch heavy moments got fewer frames (17-20)
    and still some slow motion.
  - The music decoder on another core (worker copies of its call graph, validated and
    committed at an interrupt): guest work per frame dropped ~15%, but the worker is slower
    than the guest's own code would be, so the game waits for it; waking it later freezes
    the race start (the music buffer never fills).
  - Every remaining hot function is ~1-2% of the main thread (the top one, a per-vertex
    lighting loop in `fn_8023083C`).

## Reproducing
1. `tools/setup.sh` (gcn-recomp + patch), put `SSX On Tour.iso` (GXOE69) in the root.
2. `build.ps1` (clang, CMake, Ninja; SDL2 is fetched on first configure).
3. `tools/run.sh <seconds> [args]` boots with logs; `--replay=<saves/inputs/...>` replays.
