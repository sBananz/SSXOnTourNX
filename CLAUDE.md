# Working notes: SSXOT (SSX On Tour GameCube recomp)

- Read `PORTING_PLAN.md` first: status, the game's VM and audio-bank code mechanisms.
- `gcn-recomp/` is a local checkout (branch `ssxot`) = upstream 9e93f1b + our fixes. After
  changing it, commit there and refresh the patch:
  `git -C gcn-recomp format-patch 9e93f1b..ssxot --stdout > patches/gcn-recomp-ssxot.patch`.
  Keep gcn-recomp changes generic (its CLAUDE.md: no game names/addresses there).
- Build on Windows from PowerShell (`build.ps1`) or `ninja -C build`; bash's `cmake` on PATH
  is devkitPro's, use `C:\Program Files\CMake\bin\cmake.exe`.
- Debug: replays are exact (`--replay=build/saves/inputs/<ts> --fast --hidden`);
  `GCN_GUARD=<addr>` watches a word; `build-watch/` (-DGCN_WATCH) with
  `GCN_WATCH_ADDR=<addr>` names the storing instruction; `--sample` shows thread stacks.
- Never commit the ISO, extracted files, generated C or disassembly.
- Never overclock or force clocks on Switch; fix slowdowns in the translation.
