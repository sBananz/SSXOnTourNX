// The game's settings as a fresh install starts with them (recomp/hle.txt, a "try" entry
// on main that sets them and lets main run).
//
// With no save the game never writes its Display setting: it is the zero its static data
// was cleared to, Normal (4:3). Started at Widescreen instead -- the value the menu stores
// for it, an anamorphic 16:9 picture the frontend shows full width (WIDESCREEN_WORD in
// CMakeLists.txt) -- a console's 16:9 screen is filled from the first race. A save loads
// over it, so a player who chose Normal or Letterbox keeps that.
// SSXOT_DISPLAY_DEFAULT=normal: the game's own default, as on the disc.

#include "runtime.h"

#include <cstdlib>
#include <cstring>

namespace {
constexpr uint32_t kDisplay = 0x804D222Cu;  // Extras > Options > Game Settings > Display
constexpr uint32_t kWidescreen = 2;         // 0 Normal, 1 Letterbox, 2 Widescreen
}  // namespace

extern "C" int hle_try_GameMain(CPU*) {
    const char* e = getenv("SSXOT_DISPLAY_DEFAULT");
    if (!(e && !strcmp(e, "normal")) && mem_r32(kDisplay) == 0) mem_w32(kDisplay, kWidescreen);
    return 0;  // main itself runs on
}
