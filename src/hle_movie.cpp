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

#include <cmath>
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

inline __attribute__((always_inline)) uint8_t* ram(uint32_t a) { return g_mem + (a & 0x3FFFFFFFu); }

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

// fn_80355FFC: for 8 rows, dst[i] = clamp(a[i] + b[i]); r3 a and r4 b (s16, 16 bytes a
// row), r5 dst (u8, advancing by r6). Reached through a function pointer; 8% of the
// Switch's main thread in the intro.
extern "C" int hle_try_MovieAddResidualS16(CPU* c) {
    if (g_off) return 0;
    if (!gqr_load_is(c->gqr[5], 7) || !gqr_store_is(c->gqr[2], 4)) return 0;
    if (g_vcount + kEdges >= g_vlimit) return 0;
    uint32_t pa = c->r[3], pb = c->r[4], dst = c->r[5];
    const uint32_t stride = c->r[6];
    for (uint32_t row = 0; row < kRows; row++)
        if (!in_ram(pa + row * 16, 16) || !in_ram(pb + row * 16, 16) || !in_ram(dst + row * stride, 8)) return 0;

    int sum[8] = {}, b[8] = {};
    for (uint32_t row = 0; row < kRows; row++) {
        const uint8_t* x = ram(pa);
        const uint8_t* y = ram(pb);
        for (int i = 0; i < 8; i++) {
            b[i] = s16_at(y, i);
            sum[i] = s16_at(x, i) + b[i];
        }
        uint8_t* d = ram(dst);
        for (int i = 0; i < 8; i++) d[i] = clamp_u8(sum[i]);
        pa += 16;
        pb += 16;
        dst += stride;
    }
    set_regs(c, sum, b);
    c->r[0] = kRows;
    c->ctr = 0;
    c->r[3] = pa;
    c->r[4] = pb;
    c->r[5] = dst;
    g_vcount += kEdges;
    return 1;
}

// ---------------------------------------------------------------------------------------
// The motion compensation filters: two-tap filters (ps_madds0 twice) over 8x8 blocks,
// with whatever formats the GQRs hold -- each load and store below does what the
// recompiled psq_l/psq_st does for the GQR's format (GCN_PSQ_DEQ, GCN_PSQ_Q, or a plain
// single for the float ones), at the guest's own offsets, and each multiply-add is the
// recompiled ps_madds0's (fma in double, rounded to single).

namespace {

struct Fmt { uint32_t t; float s; };  // type (0-3 float, 4 u8, 5 u16, 6 s8, 7 s16), scale

Fmt load_fmt(const CPU* c, int q) {
    const uint32_t g = c->gqr[q];
    return {(g >> 16) & 7, gcn_psq_scale(-(int)(((int32_t)(g << 2)) >> 26))};
}
Fmt store_fmt(const CPU* c, int q) {
    const uint32_t g = c->gqr[q];
    return {g & 7, gcn_psq_scale(((int32_t)(g << 18)) >> 26)};
}

// Element i (0 or 1) of a pair at a.
double deq(const Fmt& f, uint32_t a, int i) {
    if (f.t < 4) {
        const uint8_t* p = ram(a + 4 * i);
        const uint32_t v = (uint32_t)p[0] << 24 | (uint32_t)p[1] << 16 | (uint32_t)p[2] << 8 | p[3];
        float x;
        memcpy(&x, &v, 4);
        return (double)x;
    }
    float x;
    if (f.t & 1) {
        const uint8_t* p = ram(a + 2 * i);
        const uint16_t h = (uint16_t)(p[0] << 8 | p[1]);
        x = (f.t & 2) ? (float)(int16_t)h : (float)h;
    } else {
        const uint8_t b = *ram(a + i);
        x = (f.t & 2) ? (float)(int8_t)b : (float)b;
    }
    return (double)(x * f.s);
}

void quant(const Fmt& f, uint32_t a, int i, double v) {
    if (f.t < 4) {
        const float x = (float)v;
        uint32_t u;
        memcpy(&u, &x, 4);
        uint8_t* p = ram(a + 4 * i);
        p[0] = (uint8_t)(u >> 24); p[1] = (uint8_t)(u >> 16); p[2] = (uint8_t)(u >> 8); p[3] = (uint8_t)u;
        return;
    }
    const float q = (float)(v) * f.s;
    if (f.t & 1) {
        const uint16_t h = (f.t & 2) ? (uint16_t)(int16_t)(int)gcn_psq_clamp(q, -32768.0f, 32767.0f)
                                     : (uint16_t)(int)gcn_psq_clamp(q, 0.0f, 65535.0f);
        uint8_t* p = ram(a + 2 * i);
        p[0] = (uint8_t)(h >> 8); p[1] = (uint8_t)h;
    } else {
        *ram(a + i) = (f.t & 2) ? (uint8_t)(int8_t)(int)gcn_psq_clamp(q, -128.0f, 127.0f)
                                : (uint8_t)(int)gcn_psq_clamp(q, 0.0f, 255.0f);
    }
}

inline __attribute__((always_inline)) double madd(double a, double b, double c) { return (double)(float)std::fma(a, b, c); }

// The registers a filter pass leaves: f0-f3 its results, f4-f7 the second taps' inputs.
struct Regs { double f[8], p[8]; };

// The row below for the formats the movies use -- unscaled u8 (LT 4) or u16 (LT 5) in,
// u16 out at any scale -- with the format tests and address arithmetic out of the way.
// Each value as deq/quant give it: (float)n * 1.0f is (float)n.
template <int LT>
inline __attribute__((always_inline)) void filter_row_fast(Regs& r, uint32_t a, uint32_t b, uint32_t step, float ss,
                                                           uint32_t d, double w0, double w1, double k0, double k1) {
    const uint8_t* pa = ram(a);
    const uint8_t* pb = ram(b);
    auto ld = [](const uint8_t* p, uint32_t off) -> double {
        if (LT == 4) return (double)(float)p[off];
        return (double)(float)(uint16_t)(p[off] << 8 | p[off + 1]);
    };
    constexpr uint32_t es = LT == 4 ? 1 : 2;
    double a0[4], a1[4];
    for (uint32_t i = 0; i < 4; i++) { a0[i] = ld(pa, step * i); a1[i] = ld(pa, step * i + es); }
    for (uint32_t i = 0; i < 4; i++) { r.f[4 + i] = ld(pb, step * i); r.p[4 + i] = ld(pb, step * i + es); }
    for (int i = 0; i < 4; i++) { r.f[i] = madd(a0[i], w0, k0); r.p[i] = madd(a1[i], w0, k1); }
    for (int i = 0; i < 4; i++) { r.f[i] = madd(r.f[4 + i], w1, r.f[i]); r.p[i] = madd(r.p[4 + i], w1, r.p[i]); }
    uint8_t* pd = ram(d);
    auto st = [&](uint32_t off, double v) {
        const float q = (float)(v) * ss;
        const uint16_t h = (uint16_t)(int)gcn_psq_clamp(q, 0.0f, 65535.0f);
        pd[off] = (uint8_t)(h >> 8);
        pd[off + 1] = (uint8_t)h;
    };
    for (uint32_t i = 0; i < 4; i++) { st(4 * i, r.f[i]); st(4 * i + 2, r.p[i]); }
}

// One row: four pairs from a (offsets step) and b (same), f = a*w0 + k, then b*w1 + f;
// stored as four pairs at d (offsets 0, 4, 8, 12).
inline __attribute__((always_inline)) void filter_row(Regs& r, const Fmt& lf, uint32_t a, uint32_t b, uint32_t step,
                                                      const Fmt& sf, uint32_t d, double w0, double w1, double k0,
                                                      double k1) {
    if (sf.t == 5 && lf.s == 1.0f) {
        if (lf.t == 4) return filter_row_fast<4>(r, a, b, step, sf.s, d, w0, w1, k0, k1);
        if (lf.t == 5) return filter_row_fast<5>(r, a, b, step, sf.s, d, w0, w1, k0, k1);
    }
    double a0[4], a1[4];
    for (int i = 0; i < 4; i++) { a0[i] = deq(lf, a + step * i, 0); a1[i] = deq(lf, a + step * i, 1); }
    for (int i = 0; i < 4; i++) { r.f[4 + i] = deq(lf, b + step * i, 0); r.p[4 + i] = deq(lf, b + step * i, 1); }
    for (int i = 0; i < 4; i++) { r.f[i] = madd(a0[i], w0, k0); r.p[i] = madd(a1[i], w0, k1); }
    for (int i = 0; i < 4; i++) { r.f[i] = madd(r.f[4 + i], w1, r.f[i]); r.p[i] = madd(r.p[4 + i], w1, r.p[i]); }
    for (int i = 0; i < 4; i++) { quant(sf, d + 4 * i, 0, r.f[i]); quant(sf, d + 4 * i, 1, r.p[i]); }
}

void put_regs(CPU* c, const Regs& r, double w0, double w1, double k) {
    for (int i = 0; i < 8; i++) { c->f[i].d = r.f[i]; c->ps1[i] = r.p[i]; }
    c->f[8].d = w0; c->ps1[8] = 1.0;
    c->f[9].d = w1; c->ps1[9] = 1.0;
    c->f[10].d = k; c->ps1[10] = k;
}

// Every byte a row's loads (four pairs, `step` apart) or stores could touch.
bool row_ok(uint32_t a, uint32_t step) { return in_ram(a, 3 * step + 8); }

}  // namespace

// fn_8035679C: 8 rows filtered between two sources, a and a + r6 (u8 through GQR2, rows
// r5 apart), weights the bytes at r7+3 and r7+7 (GQR2), the constant at r13-30492
// (GQR0) added; out through GQR6 to r4, 16 bytes a row.
extern "C" int hle_try_MovieFilterBlock(CPU* c) {
    if (g_off) return 0;
    if (g_vcount + 7 >= g_vlimit) return 0;
    const Fmt q0 = load_fmt(c, 0), q2 = load_fmt(c, 2), s6 = store_fmt(c, 6);
    const uint32_t r9 = c->r[13] - 30492, r7 = c->r[7], r5 = c->r[5];
    uint32_t r3 = c->r[3], r6 = c->r[3] + c->r[6], r4 = c->r[4];
    if (!in_ram(r7, 16) || !in_ram(r9, 8)) return 0;
    for (uint32_t row = 0; row < 8; row++)
        if (!row_ok(r3 + row * r5, 2) || !row_ok(r6 + row * r5, 2) || !row_ok(r4 + row * 16, 4)) return 0;

    const double w0 = deq(q2, r7 + 3, 0), w1 = deq(q2, r7 + 7, 0), k = deq(q0, r9, 0);
    Regs r;
    for (uint32_t row = 0; row < 8; row++) {
        filter_row(r, q2, r3, r6, 2, s6, r4, w0, w1, k, k);
        r3 += r5;
        r6 += r5;
        r4 += 16;
    }
    put_regs(c, r, w0, w1, k);
    c->r[0] = 8;
    c->r[3] = r3;
    c->r[4] = r4;
    c->r[6] = r6;
    c->r[9] = r9;
    c->ctr = 0;
    g_vcount += 7;
    return 1;
}

// fn_80356820: the same in two passes. Nine rows across (a and a + 1, weights at r6+3 and
// r6+7) into a buffer at 804CFB14 through GQR6, then eight down that buffer (rows 16 bytes
// apart, through GQR3; weights at r7+3 and r7+7) through GQR6 to r4.
extern "C" int hle_try_MovieFilterBlock2D(CPU* c) {
    if (g_off) return 0;
    if (g_vcount + 15 >= g_vlimit) return 0;
    const Fmt q0 = load_fmt(c, 0), q2 = load_fmt(c, 2), q3 = load_fmt(c, 3), s6 = store_fmt(c, 6);
    const uint32_t r11 = c->r[13] - 30492, r5 = c->r[5], h = c->r[6], v = c->r[7], buf = 0x804CFB14u;
    uint32_t r3 = c->r[3], r4 = c->r[4];
    if (!in_ram(h, 16) || !in_ram(v, 16) || !in_ram(r11, 8)) return 0;
    for (uint32_t row = 0; row < 9; row++)
        if (!row_ok(r3 + row * r5, 2) || !row_ok(r3 + 1 + row * r5, 2) || !row_ok(buf + row * 16, 4)) return 0;
    for (uint32_t row = 0; row < 8; row++)
        if (!row_ok(r4 + row * 16, 4)) return 0;

    const double k = deq(q0, r11, 0);
    double w0 = deq(q2, h + 3, 0), w1 = deq(q2, h + 7, 0);
    Regs r;
    uint32_t r6 = r3 + 1, r9 = buf;
    for (uint32_t row = 0; row < 9; row++) {
        filter_row(r, q2, r3, r6, 2, s6, r9, w0, w1, k, k);
        r3 += r5;
        r6 += r5;
        r9 += 16;
    }
    w0 = deq(q2, v + 3, 0);
    w1 = deq(q2, v + 7, 0);
    r3 = r9 - 144;
    r6 = r3 + 16;
    for (uint32_t row = 0; row < 8; row++) {
        filter_row(r, q3, r3, r6, 4, s6, r4, w0, w1, k, k);
        r3 += 16;
        r6 += 16;
        r4 += 16;
    }
    put_regs(c, r, w0, w1, k);
    c->r[0] = 8;
    c->r[3] = r3;
    c->r[4] = r4;
    c->r[6] = r6;
    c->r[9] = r9;
    c->r[11] = r11;
    c->ctr = 0;
    g_vcount += 15;
    return 1;
}
