// A native version of a find-or-add over a table of 44-byte records (recomp/hle.txt, a
// "try" entry), the second busiest function of the main thread at the end of a race.
//
// fn_80223268(r3 = table, r4 = key): the table holds a count at +0x5800 and records of 11
// words from +0. It looks for the first record whose first two words equal the key's and
// returns its index; failing that, it copies the key's 11 words to the end as a new record,
// counts it and returns its index. A linear search, a few hundred records long when a race
// is busy, each record two loads, a compare and an interrupt poll per loop turn when
// recompiled; natively it is two raw compares (equal words are equal byte-swapped or not).
//
// On the Switch it took the main thread from 30.40 to 29.85 ms a frame at the busy end of a
// race (session 20261218-135721, frames 4971-5750): 25.1 to 25.5 fps there.
//
// It leaves the machine as the guest's code would: the registers it sets (r0, r3-r11 as
// each path leaves them, cr0, and XER[CA] on the add path) and the record and count it
// stores, word by word in the guest's order, with the interrupt polls of its loops'
// back-edges counted. It declines -- returns 0 and the guest's own code runs -- for an
// empty or negative count, an address outside main RAM, or a search whose back-edges would
// reach an interrupt poll.

#include "runtime.h"

#include <cstdio>
#include <cstdlib>
#include <cstring>

namespace {

#define HLE_INLINE inline __attribute__((always_inline))

bool in_ram(uint32_t a, uint32_t n) { return a >= 0x80000000u && a - 0x80000000u <= RAM_SIZE - n; }

struct Mem {
    uint8_t* base;
    HLE_INLINE uint8_t* at(uint32_t a) const { return base + (a & 0x3FFFFFFFu); }
    HLE_INLINE uint32_t raw32(uint32_t a) const { uint32_t v; memcpy(&v, at(a), 4); return v; }
    HLE_INLINE uint32_t rd32(uint32_t a) const { return __builtin_bswap32(raw32(a)); }
    HLE_INLINE void wr32(uint32_t a, uint32_t v) const { v = __builtin_bswap32(v); memcpy(at(a), &v, 4); }
};

// SSXOT_NO_TABLE_HLE=1: the guest's own code throughout, to compare runs against.
// SSXOT_TABLE_HLE_STATS=1: calls taken and declined and records searched, every 65536 calls.
// Read at the first call (the Switch's --env is set after static initialisers run).
enum : int { kOff = 1, kStats = 2 };
int mode() {
    static const int m = (getenv("SSXOT_NO_TABLE_HLE") ? kOff : 0) | (getenv("SSXOT_TABLE_HLE_STATS") ? kStats : 0);
    return m;
}
uint64_t g_taken, g_declined, g_records, g_added;
int count(int r, uint32_t searched, bool added) {
    if (r) { g_taken++; g_records += searched; g_added += added; } else g_declined++;
    if (((g_taken + g_declined) & 65535) == 0)
        fprintf(stderr, "[table-hle] taken %llu declined %llu, %llu records searched, %llu added\n",
                (unsigned long long)g_taken, (unsigned long long)g_declined, (unsigned long long)g_records,
                (unsigned long long)g_added);
    return r;
}

constexpr uint32_t kCount = 0x5800, kRecord = 44, kWords = 11;

// cr0 as a signed compare against zero leaves it, with XER[SO] in its low bit.
HLE_INLINE uint8_t cmps(int32_t a, int32_t b, uint8_t so) { return (uint8_t)((a < b ? 8 : a > b ? 4 : 2) | so); }

}  // namespace

static int find_or_add(CPU* c, uint32_t* searched, bool* added);
extern "C" int hle_try_TableFindOrAdd(CPU* c) {
    const int m = mode();
    if (m & kOff) return 0;
    uint32_t searched = 0;
    bool added = false;
    const int r = find_or_add(c, &searched, &added);
    return (m & kStats) ? count(r, searched, added) : r;
}

static int find_or_add(CPU* c, uint32_t* searched, bool* added) {
    const Mem m{g_mem};
    const uint32_t t = c->r[3], key = c->r[4];
    if (!in_ram(t + kCount, 4) || !in_ram(key, kWords * 4)) return 0;
    const int32_t n = (int32_t)m.rd32(t + kCount);
    if (n <= 0) return 0;  // the first record: rare, and the guest's own code does it
    if ((uint64_t)t + (uint64_t)kRecord * ((uint32_t)n + 1) > 0x100000000ull || !in_ram(t, kRecord * ((uint32_t)n + 1)))
        return 0;

    // The search, read only. Per record: a first word that differs costs one back-edge
    // (to the "no" path); a first word that matches costs one more (the inner loop's turn);
    // both matching ends it there. Every record but the last adds the outer loop's turn.
    const uint32_t k0 = m.raw32(key), k1 = m.raw32(key + 4);
    uint64_t edges = 0;
    int32_t found = -1;
    for (int32_t i = 0; i < n; i++) {
        const uint32_t r = t + (uint32_t)i * kRecord;
        if (m.raw32(r) != k0) {
            edges += 1;
        } else if (m.raw32(r + 4) != k1) {
            edges += 2;
        } else {
            edges += 1;
            found = i;
            break;
        }
        if (i + 1 < n) edges += 1;
    }
    if (g_vcount + edges >= g_vlimit) return 0;
    g_vcount += edges;
    const uint8_t so = c->xer_so;
    if (found >= 0) {
        const uint32_t r = t + (uint32_t)found * kRecord;
        *searched = (uint32_t)found + 1;
        c->r[0] = 1;
        c->r[3] = (uint32_t)found;
        c->r[5] = (uint32_t)n;
        c->r[6] = (uint32_t)found;
        c->r[7] = r;
        c->r[8] = r;
        c->r[9] = m.rd32(r + 4);
        c->r[10] = 2;
        c->r[11] = 8;
        c->cr[0] = cmps(1, 0, so);
        return 1;
    }
    // Not there: the key's words to the end, in the guest's order (the first six in its
    // copy loop's one turn, then the other five), then the count.
    *searched = (uint32_t)n;
    *added = true;
    const uint32_t dst = t + (uint32_t)n * kRecord;
    uint32_t w = 0;
    for (uint32_t k = 0; k < kWords; k++) {
        w = m.rd32(key + 4 * k);
        m.wr32(dst + 4 * k, w);
    }
    m.wr32(t + kCount, (uint32_t)n + 1);
    c->r[0] = w;
    c->r[3] = (uint32_t)n;
    c->r[4] = key + 24;
    c->r[5] = (uint32_t)n;
    c->r[6] = (uint32_t)n;
    c->r[7] = dst;
    c->r[8] = t + kCount;
    c->r[9] = dst + 24;
    c->r[10] = 0;
    c->r[11] = (uint32_t)n + 1;
    c->cr[0] = cmps(0, 0, so);
    c->xer_ca = 1;
    return 1;
}
