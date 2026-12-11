# SSXOT port plan (SSX On Tour, GameCube GXOE69 -> PC -> Switch)

The GameCube disc is the source, not the Xbox one: only it has the Nintendo guest riders.
The pipeline is gcn-recomp (static PowerPC -> C recompiler + GameCube runtime), not
xboxrecomp; the Switch shell, builder and installer workflow follow SSX3NX.

## Status
- [x] Step 1: function layout. dtk 1.9.1 `analysis/symbols.txt` (13,146 functions, ~100%
      of .text), SDK functions named by pattern (`tools/find_sdk.py`, `recomp/names.txt`).
- [x] Step 2: PC build. Boots, menus, races (Elise, Alpine Assault) play through; a long
      session ran clean after the module-binding fix.
- [~] Step 3: Switch build. `build_switch.sh` makes dist/switch/ssxot/ssxot.nro (devkitPro in
      Docker, GL ES 3.2 on Mesa); not yet run on hardware.
- [ ] Step 4: stock-clock performance, saves, 16:9, audio check, installer/release.

## Game-specific mechanisms
- Virtual memory: the game pages a 24 MB window (0x7E000000-0x7F7FFFFF) through ARAM
  with the SDK VM library: DSI handler at 0x80330AF8 (copied to 0x300) -> 0x80330BEC.
  Needed the runtime's fault_bind and congruence-class tlbie (patches/).
- Audio banks (.abk, ABKC) carry straight-line native code that calls the audio API via
  an import table at 0x803CEFA0. `tools/abk_modules.py` (DOL_FIXUP) patches and appends
  the 120 distinct bank modules at 0x81800000; the runtime binds loaded copies by content.
- Built with GCC/SN ProDG (no `_rom_copy_info`, GCC-style `.ctors`).

## Reproducing
1. `tools/setup.sh` (gcn-recomp + patch), put `SSX On Tour.iso` (GXOE69) in the root.
2. `build.ps1` (clang, CMake, Ninja; SDL2 is fetched on first configure).
3. `tools/run.sh <seconds> [args]` boots with logs; `--replay=<saves/inputs/...>` replays.
