// A native version of the music decoder's resampler (recomp/hle.txt, a "try" entry).
//
// The music is decoded on a guest thread of its own, every frame whatever is on screen,
// and its linear resampler was a tenth of that thread on the Switch: for each output
// sample, out = a + frac * (b - a) between two neighbouring source samples, with the
// 16.16 position kept in memory -- the integer part at *r6, the fraction at *r7 --
// and read back, advanced and stored at every sample. Recompiled, every one of those
// loads and stores tests its address.
//
// It leaves the machine as the guest's code would: the output stored sample by sample, and
// the index, fraction and stack frame's words as the guest's loop leaves them (it reloads
// and stores them at every sample, but nothing else runs or reads them before it returns,
// so only their last values can be seen), the registers it sets (r0, r8-r12, f0 and
// f10-f13 with their paired-single halves, cr0) and the interrupt polls of its loop
// counted. It declines -- returns 0 and the guest's own code runs -- unless every address
// it touches is in main RAM, neither the output nor the source samples overlap the index,
// the fraction or the frame, and the loop's back-edges would not reach an interrupt poll.
//
// On the Switch it took the music thread from 4.35 to 4.29 ms a frame in the Trick Point
// contest. A first version that stored every word through out-of-line helpers was slower
// than the guest's code (4.58).

#include "runtime.h"

#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <cstring>

namespace {

bool in_ram(uint32_t a, uint32_t n) { return a >= 0x80000000u && a - 0x80000000u <= RAM_SIZE - n; }

#define HLE_INLINE inline __attribute__((always_inline))

// Guest memory through a base taken once per call (g_mem is a plain global here, and
// every store through a byte pointer would otherwise have the compiler load it again).
struct Mem {
    uint8_t* base;
    HLE_INLINE uint8_t* at(uint32_t a) const { return base + (a & 0x3FFFFFFFu); }
    HLE_INLINE uint32_t rd32(uint32_t a) const { uint32_t v; memcpy(&v, at(a), 4); return __builtin_bswap32(v); }
    HLE_INLINE uint16_t rd16(uint32_t a) const { uint16_t v; memcpy(&v, at(a), 2); return __builtin_bswap16(v); }
    HLE_INLINE void wr32(uint32_t a, uint32_t v) const { v = __builtin_bswap32(v); memcpy(at(a), &v, 4); }
    HLE_INLINE float f32(uint32_t a) const { const uint32_t v = rd32(a); float f; memcpy(&f, &v, 4); return f; }
    HLE_INLINE uint64_t u64(uint32_t a) const { return (uint64_t)rd32(a) << 32 | rd32(a + 4); }
};
bool overlaps(uint32_t a, uint32_t an, uint32_t b, uint32_t bn) { return a < b + bn && b < a + an; }

// SSXOT_NO_MUSIC_HLE=1: the guest's own code throughout, to compare runs against.
// SSXOT_MUSIC_HLE_STATS=1: how many calls it took and declined, every 4096 calls.
// Read at the first call: a frontend may set the environment after static initialisers
// run (the Switch's --env).
enum : int { kOff = 1, kStats = 2 };
int mode() {
    static const int m = (getenv("SSXOT_NO_MUSIC_HLE") ? kOff : 0) | (getenv("SSXOT_MUSIC_HLE_STATS") ? kStats : 0);
    return m;
}
uint64_t g_taken, g_declined, g_samples;
int count(int r, int32_t n) {
    if (r) { g_taken++; g_samples += (uint32_t)n; } else g_declined++;
    if (((g_taken + g_declined) & 4095) == 0)
        fprintf(stderr, "[music-hle] taken %llu declined %llu, %llu samples\n", (unsigned long long)g_taken,
                (unsigned long long)g_declined, (unsigned long long)g_samples);
    return r;
}

// The constants its loop loads: 2^52 (to turn the fraction's bits into a double) and
// 1/65536, as the guest's own code reads them, at every call.
constexpr uint32_t kBias = 0x803B3ED8u, kScale = 0x803B3EE0u;

}  // namespace

// fn_802A9DDC: r3 samples into r5 (floats), from r4 (floats) at the position *r6 (index)
// + *r7 (fraction, its upper half on entry), advancing by r8:r9 (16.16, r8's low half the
// integer part, r9's upper half the fraction).
static int resample(CPU* c);
extern "C" int hle_try_MusicResample(CPU* c) {
    const int m = mode();
    if (m & kOff) return 0;
    const int r = resample(c);
    return (m & kStats) ? count(r, (int32_t)c->r[12]) : r;
}

static int resample(CPU* c) {
    const Mem m{g_mem};
    const int32_t n = (int32_t)c->r[3];
    if (n <= 0) return 0;  // nothing to save; the guest's own code does the rest
    const uint32_t edges = (uint32_t)n - 1;
    if (g_vcount + edges >= g_vlimit) return 0;
    const uint32_t src = c->r[4], dst = c->r[5], pidx = c->r[6], pfrac = c->r[7];
    const uint32_t sp = c->r[1], frame = sp - 32;
    const uint32_t step = (c->r[8] << 16) | (c->r[9] >> 16);
    if (!in_ram(pidx, 4) || !in_ram(pfrac, 4) || !in_ram(frame, 32) || !in_ram(kBias, 12)) return 0;
    if ((uint64_t)dst + 4ull * (uint32_t)n > 0x100000000ull || !in_ram(dst, 4u * (uint32_t)n)) return 0;
    if (overlaps(dst, 4u * (uint32_t)n, pidx, 4) || overlaps(dst, 4u * (uint32_t)n, pfrac, 4) ||
        overlaps(dst, 4u * (uint32_t)n, frame, 32) || overlaps(frame, 32, pidx, 4) || overlaps(frame, 32, pfrac, 4) ||
        overlaps(pidx, 4, pfrac, 4))
        return 0;
    // The source samples it will read, from the index and fraction as they will go: in
    // RAM, and clear of the index, the fraction and the frame, so that nothing but the
    // output it writes can change what it reads. (The output may overlap them: it is read
    // from memory each time, after the samples before it are stored, as the guest does.)
    const uint32_t idx0 = m.rd32(pidx), frac0 = m.rd16(pfrac);
    {
        uint32_t idx = idx0, frac = frac0;
        for (int32_t i = 0; i < n; i++) {
            const uint32_t a = src + (idx << 2);
            if (!in_ram(a, 4) || !in_ram(a + 4, 4)) return 0;
            if (overlaps(a, 8, pidx, 4) || overlaps(a, 8, pfrac, 4) || overlaps(a, 8, frame, 32)) return 0;
            const uint32_t t = frac + step;
            idx += t >> 16;
            frac = t & 0xFFFFu;
        }
    }

    // The guest keeps the index and fraction in memory and reloads them at every sample;
    // with nothing else running and nothing else reading them in between (no interrupt
    // poll falls inside, checked above), only their last values can be seen, so they are
    // kept here and stored once, as the guest leaves them.
    const uint64_t bias_bits = m.u64(kBias);
    double bias;
    memcpy(&bias, &bias_bits, 8);
    const float scalef = m.f32(kScale);
    double f0 = 0, f12 = 0, f13 = 0;
    uint32_t idx = idx0, frac = frac0, last_frac = 0;
    for (int32_t i = 0; i < n; i++) {
        last_frac = frac;
        const uint32_t off = idx << 2;
        f12 = (double)m.f32(src + off);
        const uint64_t bits = (uint64_t)0x43300000u << 32 | frac;
        double x;
        memcpy(&x, &bits, 8);
        f13 = (double)m.f32(src + off + 4);
        x = x - bias;
        x = (double)(float)x;
        x = (double)(float)((float)x * scalef);
        f13 = (double)(float)((float)f13 - (float)f12);
        f0 = (double)(float)(fma(x, f13, f12));
        const float out = (float)f0;
        uint32_t ob;
        memcpy(&ob, &out, 4);
        m.wr32(dst + 4u * (uint32_t)i, ob);
        const uint32_t pos = frac + step;
        idx += pos >> 16;
        frac = pos & 0xFFFFu;
    }
    // What the guest leaves: its frame (back chain, r31, and the last fraction beside the
    // double's upper word), the index, and the fraction back in the upper half.
    const uint32_t r0 = frac << 16, r9 = frac;
    m.wr32(frame, sp);
    m.wr32(frame + 16, 0x43300000u);
    m.wr32(frame + 20, last_frac);
    m.wr32(frame + 28, c->r[31]);
    m.wr32(pidx, idx);
    m.wr32(pfrac, r0);

    c->r[0] = r0;
    c->r[8] = step;
    c->r[9] = r9;
    c->r[10] = ((uint32_t)n - 1) << 2;
    c->r[11] = 0x803B0000u;
    c->r[12] = (uint32_t)n;
    c->f[0].d = f0;
    c->ps1[0] = f0;
    c->f[10].d = (double)scalef;
    c->ps1[10] = (double)scalef;
    c->f[11].u = bias_bits;
    c->f[12].d = f12;
    c->ps1[12] = f12;
    c->f[13].d = f13;
    c->ps1[13] = f13;
    c->cr[0] = (uint8_t)(2 | c->xer_so);
    g_vcount += edges;
    return 1;
}
