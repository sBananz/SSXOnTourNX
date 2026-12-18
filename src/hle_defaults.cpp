// The settings a fresh install starts with (recomp/hle.txt, a "try" entry on the game's
// options-defaults function: it runs the game's own, then changes one).
//
// fn_80077B94 clears the options block and stores each setting's default -- Display (the
// word at 804D222C) as 0, Normal (4:3) -- when there is no save to load them from, and
// for Extras > Options > Reset Changes. Display is then made Widescreen (2), the value the
// menu stores for it: an anamorphic 16:9 picture that the frontend shows full width
// (WIDESCREEN_WORD in CMakeLists.txt), so a console's 16:9 screen is filled from the first
// race. A save loads over it, so a player who chose Normal or Letterbox keeps that.
// SSXOT_DISPLAY_DEFAULT=normal: the game's own default, as on the disc.

#include "runtime.h"

#include <cstdlib>
#include <cstring>

namespace {
constexpr uint32_t kDisplay = 0x804D222Cu;  // Extras > Options > Game Settings > Display
constexpr uint32_t kWidescreen = 2;         // 0 Normal, 1 Letterbox, 2 Widescreen
}  // namespace

extern "C" void orig_OptionsDefaults(CPU* c);
extern "C" int hle_try_OptionsDefaults(CPU* c) {
    const char* e = getenv("SSXOT_DISPLAY_DEFAULT");
    if (e && !strcmp(e, "normal")) return 0;
    orig_OptionsDefaults(c);
    mem_w32(kDisplay, kWidescreen);
    return 1;
}
