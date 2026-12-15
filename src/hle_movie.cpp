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

// ---------------------------------------------------------------------------------------
// fn_80356058: the decoder's 8x8 inverse DCT, r3 the coefficients and r4 the dequantisation
// table (both s16, read in zigzag order), r5 the output block (64 s16). Four passes of two
// rows each: dequantise (ps_mul), the butterfly (fn_803561D8), stored transposed; then four
// of two columns each, the butterfly again with the DC bias f0 added; then every value
// shifted right by 4. All of it with paired singles through GQR5 (s16) and constants from a
// table (GQR0, floats). 12% of the Switch's main thread in the intro, and every one of its
// hundred-odd quantised loads and stores tested the GQR's format.
//
// Done here lane by lane with the guest's own operations in the guest's order -- every
// product, sum and fused multiply-add rounded to single as the recompiled ps_ ones are --
// so the registers it leaves are the guest's: its stack frame written (f14-f31 saved),
// f0-f7 the constants, f8-f15 and the second halves of f16-f26 the last butterfly's,
// r5-r11, CTR and XER[CA] as the loops leave them. 18 back-edges.

namespace {

constexpr uint32_t kIdctConsts = 0x803EC5C4u;
constexpr uint32_t kIdctEdges = 3 + 15;

// Byte offsets into the coefficients (and the table) of each row pass's four groups:
// group g gives f(8+2g) = (x[o0], x[o2]) and f(9+2g) = (x[o1], x[o3]).
constexpr uint8_t kIdctZig[4][4][4] = {
    {{0, 2, 4, 8}, {10, 12, 14, 26}, {28, 30, 32, 52}, {54, 56, 58, 84}},
    {{6, 16, 18, 22}, {24, 34, 36, 48}, {50, 60, 62, 80}, {82, 86, 88, 106}},
    {{20, 38, 40, 44}, {46, 64, 66, 76}, {78, 90, 92, 102}, {104, 108, 110, 120}},
    {{42, 68, 70, 72}, {74, 94, 96, 98}, {100, 112, 114, 116}, {118, 122, 124, 126}},
};

inline __attribute__((always_inline)) double rs(double x) { return (double)(float)x; }

inline __attribute__((always_inline)) double ld_s16(uint32_t a) {
    const uint8_t* p = ram(a);
    return (double)(float)(int16_t)(uint16_t)(p[0] << 8 | p[1]);
}

inline __attribute__((always_inline)) void st_s16(uint32_t a, double v) {
    const float q = (float)v * 1.0f;
    const uint16_t h = (uint16_t)(int16_t)(int)gcn_psq_clamp(q, -32768.0f, 32767.0f);
    uint8_t* p = ram(a);
    p[0] = (uint8_t)(h >> 8);
    p[1] = (uint8_t)h;
}

// fn_803561D8 on one lane of f (f1-f7 the constants, f8-f15 in and out, f16-f26 scratch).
inline __attribute__((always_inline)) void idct_butterfly(double* f) {
    f[16] = rs(f[1] * f[9]);
    f[17] = rs(f[3] * f[11]);
    f[18] = rs(f[7] * f[9]);
    f[19] = rs(f[3] * f[13]);
    f[16] = rs(std::fma(f[7], f[15], f[16]));
    f[17] = rs(std::fma(f[5], f[13], f[17]));
    f[18] = rs(-std::fma(f[1], f[15], -f[18]));
    f[19] = rs(-std::fma(f[5], f[11], -f[19]));
    f[20] = rs(f[16] - f[17]);
    f[17] = rs(f[16] + f[17]);
    f[21] = rs(f[18] - f[19]);
    f[19] = rs(f[19] + f[19]);
    f[16] = rs(f[4] * f[20]);
    f[18] = rs(f[4] * f[21]);
    f[20] = rs(f[8] + f[12]);
    f[21] = rs(f[2] * f[10]);
    f[22] = rs(f[8] - f[12]);
    f[23] = rs(f[6] * f[10]);
    f[20] = rs(f[4] * f[20]);
    f[21] = rs(std::fma(f[6], f[14], f[21]));
    f[22] = rs(f[4] * f[22]);
    f[23] = rs(-std::fma(f[2], f[14], -f[23]));
    f[24] = rs(f[20] - f[21]);
    f[21] = rs(f[20] + f[21]);
    f[25] = rs(f[22] + f[16]);
    f[26] = rs(f[18] - f[23]);
    f[22] = rs(f[22] - f[16]);
    f[23] = rs(f[18] + f[23]);
    f[8] = rs(f[21] + f[17]);
    f[15] = rs(f[21] - f[17]);
    f[9] = rs(f[25] + f[23]);
    f[10] = rs(f[25] - f[23]);
    f[11] = rs(f[24] + f[19]);
    f[12] = rs(f[24] - f[19]);
    f[13] = rs(f[22] + f[26]);
    f[14] = rs(f[22] - f[26]);
}

}  // namespace

extern "C" int hle_try_MovieIdct(CPU* c) {
    if (g_off) return 0;
    if (((c->gqr[0] >> 16) & 7) >= 4 || !gqr_load_is(c->gqr[5], 7) || !gqr_store_is(c->gqr[5], 7)) return 0;
    if (g_vcount + kIdctEdges >= g_vlimit) return 0;
    const uint32_t x = c->r[3], q = c->r[4], out = c->r[5], sp = c->r[1] - 152;
    if (!in_ram(x, 128) || !in_ram(q, 128) || !in_ram(out, 128) || !in_ram(sp, 152) || !in_ram(kIdctConsts, 32))
        return 0;

    // The frame: the back chain, then f14-f31 (their first halves) saved.
    {
        uint8_t* p = ram(sp);
        const uint32_t r1 = c->r[1];
        p[0] = (uint8_t)(r1 >> 24); p[1] = (uint8_t)(r1 >> 16); p[2] = (uint8_t)(r1 >> 8); p[3] = (uint8_t)r1;
        for (int i = 14; i < 32; i++) {
            const uint64_t u = c->f[i].u;
            uint8_t* d = p + 8 + 8 * (i - 14);
            for (int b = 0; b < 8; b++) d[b] = (uint8_t)(u >> (56 - 8 * b));
        }
    }
    double L[2][32];  // the two lanes: ps0, ps1
    for (int i = 0; i < 32; i++) { L[0][i] = c->f[i].d; L[1][i] = c->ps1[i]; }
    for (int i = 0; i < 8; i++) {
        const uint8_t* p = ram(kIdctConsts + 4 * i);
        const uint32_t v = (uint32_t)p[0] << 24 | (uint32_t)p[1] << 16 | (uint32_t)p[2] << 8 | p[3];
        float f;
        memcpy(&f, &v, 4);
        L[0][i] = L[1][i] = (double)f;
    }

    // Rows: two a pass, each lane one row; stored transposed, 16 values a pass.
    for (int pass = 0; pass < 4; pass++) {
        for (int g = 0; g < 4; g++) {
            const uint8_t* o = kIdctZig[pass][g];
            double a[4];
            for (int k = 0; k < 4; k++) a[k] = rs(ld_s16(x + o[k]) * ld_s16(q + o[k]));
            L[0][8 + 2 * g] = a[0]; L[1][8 + 2 * g] = a[2];
            L[0][9 + 2 * g] = a[1]; L[1][9 + 2 * g] = a[3];
        }
        idct_butterfly(L[0]);
        idct_butterfly(L[1]);
        const uint32_t d = out + 32 * pass;
        for (int lane = 0; lane < 2; lane++)
            for (int i = 0; i < 8; i++) st_s16(d + 16 * lane + 2 * i, L[lane][8 + i]);
        // ps_merge into f16-f23 for those stores: (f8,f9) (f10,f11) .. ps0s, then ps1s.
        for (int k = 0; k < 4; k++) {
            const double a0 = L[0][8 + 2 * k], a1 = L[0][9 + 2 * k], b0 = L[1][8 + 2 * k], b1 = L[1][9 + 2 * k];
            L[0][16 + k] = a0; L[1][16 + k] = a1;
            L[0][20 + k] = b0; L[1][20 + k] = b1;
        }
    }
    // Columns: two an iteration, a pair of neighbours down the block, f0 added.
    for (int j = 0; j < 4; j++) {
        const uint32_t col = out + 4 * j;
        for (int i = 0; i < 8; i++) { L[0][8 + i] = ld_s16(col + 16 * i); L[1][8 + i] = ld_s16(col + 16 * i + 2); }
        idct_butterfly(L[0]);
        idct_butterfly(L[1]);
        for (int lane = 0; lane < 2; lane++)
            for (int i = 0; i < 8; i++) L[lane][8 + i] = rs(L[lane][8 + i] + L[lane][0]);
        for (int i = 0; i < 8; i++) { st_s16(col + 16 * i, L[0][8 + i]); st_s16(col + 16 * i + 2, L[1][8 + i]); }
    }
    // Every value >> 4 (srawi), four at a time.
    int32_t last[4] = {};
    for (int i = 0; i < 64; i++) {
        uint8_t* p = ram(out + 2 * i);
        const int32_t v = (int16_t)(uint16_t)(p[0] << 8 | p[1]);
        last[i & 3] = v;
        const uint16_t h = (uint16_t)(v >> 4);
        p[0] = (uint8_t)(h >> 8);
        p[1] = (uint8_t)h;
    }

    for (int i = 0; i < 32; i++) {
        if (i >= 14) {  // restored from the frame: the first halves as they were
            c->ps1[i] = L[1][i];
            continue;
        }
        c->f[i].d = L[0][i];
        c->ps1[i] = L[1][i];
    }
    c->r[0] = 16;
    c->r[5] = out + 128;
    c->r[6] = c->lr;
    for (int k = 0; k < 4; k++) c->r[7 + k] = (uint32_t)(last[k] >> 4);
    c->xer_ca = last[3] < 0 && (last[3] & 0xF) != 0;
    c->r[11] = kIdctConsts;
    c->ctr = 0;
    g_vcount += kIdctEdges;
    return 1;
}
