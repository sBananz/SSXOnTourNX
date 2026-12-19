cmake_minimum_required(VERSION 3.20)
project(ssxot C CXX)
if(NOT CMAKE_BUILD_TYPE)
  set(CMAKE_BUILD_TYPE RelWithDebInfo)
endif()

# The recompiler, GameCube runtime, renderer and frontends live in gcn-recomp (MIT,
# github.com/ethannicholas/gcn-recomp). This project supplies SSX On Tour's function layout
# (analysis/symbols.txt, from decomp-toolkit) and its steering tables (recomp/).
add_subdirectory(gcn-recomp)
gcn_enable_languages()

# Every thread's stack and the small-data bases are in main RAM: their accesses skip the
# RAM test (checked per function instead, see gcn-recomp/recomp/recomp.py).
set(GCN_RECOMP_BASES_IN_RAM ON)
# Single-precision arithmetic on float operands in float (same results; replays verified).
set(GCN_RECOMP_FLOAT_NARROW ON)

gcn_add_game(
  NAME ssxot
  TITLE "SSX On Tour"
  LABEL "SSXOT Recomp"
  DISC_ID GXOE69
  DOL_SHA1 6b621e67f43e4c65d5598a2686bc0b3bd3cd7eea
  SYMBOLS ${CMAKE_SOURCE_DIR}/analysis/symbols.txt
  TABLES ${CMAKE_SOURCE_DIR}/recomp
  FPS 30
  # It steps a fixed amount per frame, so a clock that jumps to catch up only makes a
  # late frame miss a whole retrace (22 fps in a race on the Switch, against 28 without).
  NO_CATCHUP
  # Its token interrupt handler waited for the front end at every token (~3 ms a frame on
  # the Switch); delivered 8 ms after the write, the front end has nearly always passed it.
  TOKEN_DELAY_US 8000
  # Its frame's draws arrive late and its token read waited for the front end to decode
  # them all; decoded on a thread of their own, a race on the Switch 27.6 -> 28.4 fps (no
  # decode at all: 30.9).
  DECODE_THREAD
  # The Switch's GPU set the race's pace at internal scale 2 (31.0 fps, a quarter of its
  # seconds under 30); at 1.5 (960x792, about the handheld screen's 720 lines) 32.9 fps,
  # 5% under 30.
  SWITCH_SCALE 1.5
  # Extras > Options > Game Settings > Display: 2 when Widescreen (an anamorphic 16:9
  # picture: the race's projection is 4:3 wider), 0 when Normal.
  WIDESCREEN_WORD 0x804D222C 2
  FIFO_BP_RELEASE
  AUDIO_STRETCH
  # Nintendo's labels, not the GameCube's positions: the Switch's A is the pad's A. The
  # four grabs are on the shoulders: ZL is the pad's Z, ZR presses L and R together (the
  # game's fourth grab); the riding layout itself is in tools/disc_files.py.
  PAD_MAP "east=A,south=B,north=X,west=Y,lb=L,rb=R,lt=Z,rt=L+R,back=X"
  # The audio banks carry native code the game loads at run time: tools/abk_modules.py
  # appends each distinct bank's code at canonical addresses (gcn-recomp docs/modules.md).
  DOL_FIXUP ${CMAKE_SOURCE_DIR}/tools/abk_modules.py
  # A native version of the movie decoder's residual add (recomp/hle.txt).
  # And the music decoder's resampler (src/hle_music.cpp).
  # And a find-or-add over a render table (src/hle_table.cpp).
  SOURCES ${CMAKE_SOURCE_DIR}/src/hle_movie.cpp ${CMAKE_SOURCE_DIR}/src/hle_music.cpp
          ${CMAKE_SOURCE_DIR}/src/hle_table.cpp ${CMAKE_SOURCE_DIR}/src/hle_defaults.cpp)

# Nintendo Switch: the same executable, packaged as a homebrew .nro (build_switch.sh).
if(NINTENDO_SWITCH)
  nx_generate_nacp(ssxot.nacp NAME "SSX On Tour" AUTHOR "SSXOT Recomp" VERSION "0.1.0")
  nx_create_nro(ssxot NACP ssxot.nacp)
endif()
