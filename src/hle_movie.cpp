// A native version of the movie decoder's residual add (recomp/hle.txt, a "try" entry).
//
// The movies' decoder adds a residual block to its prediction a row at a time with
// paired-single quantised loads and stores: bytes in through GQR2, 16-bit residuals
// through GQR5, bytes out through GQR2, which clamps them to 0-255. Recompiled, every
// one of those loads and stores tests the GQR's format and the address, and the kernel
// was 14% of the Switch's main thread in the intro movie.
//
// It leaves the machine as the guest's code would: memory written row by row in the
// same order (all of a row read before any of it is written, so a block added in place
// comes out the same), the pointers advanced, CTR run down, r0 = 8, and f0-f7 (both
// halves) holding the last row's values. It declines -- returns 0 and the guest's own
// code runs -- unless the GQRs hold the integer formats it assumes with no scaling,
// every row is in main RAM, and the loop's seven back-edges would not reach an interrupt
// poll (the virtual clock must see the same polls at the same counts; see hle_try_sqrtf
// in gcn-recomp for the pattern).

#include "runtime.h"

#include <cstdlib>
#include <cstring>

namespace {

constexpr uint32_t kRows = 8;
constexpr uint32_t kEdges = kRows - 1;  // bdnz taken seven times

// GQR fields: load type 16-18, load scale 24-29, store type 0-2, store scale 8-13.
// Types: 4 u8, 7 s16.
bool gqr_load_is(uint32_t g, uint32_t type) { return ((g >> 16) & 7) == type && ((g >> 24) & 0x3F) == 0; }
bool gqr_store_is(uint32_t g, uint32_t type) { return (g & 7) == type && ((g >> 8) & 0x3F) == 0; }

bool in_ram(uint32_t a, uint32_t n) { return a >= 0x80000000u && a - 0x80000000u <= RAM_SIZE - n; }

uint8_t* ram(uint32_t a) { return g_mem + (a & 0x3FFFFFFFu); }

int16_t s16_at(const uint8_t* p, int i) { return (int16_t)(uint16_t)((p[2 * i] << 8) | p[2 * i + 1]); }

uint8_t clamp_u8(int v) { return (uint8_t)(v < 0 ? 0 : v > 255 ? 255 : v); }

// The last row in f0-f7: f0-f3 the sums (unclamped), f4-f7 the second operand.
void set_regs(CPU* c, const int (&sum)[8], const int (&b)[8]) {
    for (int k = 0; k < 4; k++) {
        c->f[k].d = (double)sum[2 * k];
        c->ps1[k] = (double)sum[2 * k + 1];
        c->f[4 + k].d = (double)b[2 * k];
        c->ps1[4 + k] = (double)b[2 * k + 1];
    }
}

// SSXOT_NO_MOVIE_HLE=1: the guest's own code throughout, to compare runs against
// (GCN_RAMHASH: logo and intro, every hash the same either way).
const bool g_off = getenv("SSXOT_NO_MOVIE_HLE") != nullptr;

}  // namespace

// fn_80355FA0: for 8 rows, dst[i] = clamp(pred[i] + res[i]); r4 dst, r5 pred (u8, both
// advancing by r7), r6 residual (s16, 16 bytes a row).
extern "C" int hle_try_MovieAddResidualU8(CPU* c) {
    if (g_off) return 0;
    if (!gqr_load_is(c->gqr[2], 4) || !gqr_store_is(c->gqr[2], 4) || !gqr_load_is(c->gqr[5], 7)) return 0;
    if (g_vcount + kEdges >= g_vlimit) return 0;
    uint32_t dst = c->r[4], src = c->r[5], res = c->r[6];
    const uint32_t stride = c->r[7];
    for (uint32_t row = 0; row < kRows; row++)
        if (!in_ram(dst + row * stride, 8) || !in_ram(src + row * stride, 8) || !in_ram(res + row * 16, 16)) return 0;

    int sum[8] = {}, b[8] = {};
    for (uint32_t row = 0; row < kRows; row++) {
        const uint8_t* s = ram(src);
        const uint8_t* r = ram(res);
        for (int i = 0; i < 8; i++) {
            b[i] = s16_at(r, i);
            sum[i] = s[i] + b[i];
        }
        uint8_t* d = ram(dst);
        for (int i = 0; i < 8; i++) d[i] = clamp_u8(sum[i]);
        src += stride;
        res += 16;
        dst += stride;
    }
    set_regs(c, sum, b);
    c->r[0] = kRows;
    c->ctr = 0;
    c->r[4] = dst;
    c->r[5] = src;
    c->r[6] = res;
    g_vcount += kEdges;
    return 1;
}
