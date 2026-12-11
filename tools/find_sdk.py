"""Locate Dolphin SDK functions gcn-recomp needs, by code pattern and string xrefs.
Usage: find_sdk.py main.dol symbols.txt"""
import re, struct, sys
d = open(sys.argv[1], 'rb').read()
offs = struct.unpack('>18I', d[0:72]); addrs = struct.unpack('>18I', d[72:144]); sizes = struct.unpack('>18I', d[144:216])
secs = [(a, s, o, i < 7) for i, (o, a, s) in enumerate(zip(offs, addrs, sizes)) if s]
def r32(va):
    for a, s, o, _ in secs:
        if a <= va < a + s: return struct.unpack_from('>I', d, o + va - a)[0]
fns = []
for l in open(sys.argv[2]):
    m = re.match(r'^(\S+) = \.\w+:0x([0-9A-F]+); // type:function size:0x([0-9A-F]+)', l)
    if m: fns.append((int(m[2], 16), int(m[3], 16), m[1]))
fns.sort()
def words(f): return [r32(f[0] + 4 * k) for k in range(f[1] // 4)]
def find_str(s):
    b = s.encode(); out = []
    for a, sz, o, txt in secs:
        if txt: continue
        i = d.find(b, o, o + sz)
        while i >= 0: out.append(a + i - o); i = d.find(b, i + 1, o + sz)
    return out
def xrefs(target):
    """functions materialising target via lis/addi (or ori)"""
    hi, lo = (target + 0x8000) >> 16 & 0xFFFF, target & 0xFFFF
    res = set()
    for f in fns:
        w = words(f); regs = {}
        for i in w:
            op = i >> 26; dd = (i >> 21) & 31; aa = (i >> 16) & 31
            if op == 15 and aa == 0: regs[dd] = i & 0xFFFF
            elif op == 14 and regs.get(aa) == hi and (i & 0xFFFF) == lo: res.add(f)
            elif op == 24 and regs.get(dd if False else aa) == target >> 16 and (i & 0xFFFF) == lo: res.add(f)
    return sorted(res)
def has(f, pred): return any(pred(i) for i in words(f))
out = {}
for f in fns:
    w = words(f)
    if 0xBDA30034 in w[:3]: out.setdefault('OSSaveContext?', []).append(f)          # stmw r13,0x34(r3) at entry
    if 0xB9A30034 in w and 0x4C000064 in w: out.setdefault('OSLoadContext?', []).append(f)  # lmw r13 + rfi
for k, v in out.items(): print(k, [('%08X' % a, hex(s)) for a, s, _ in v])
for s in [' in "%s" on line %d.', 'OSResetSystem', 'Idle', '__OSThreadInit']:
    for a in find_str(s):
        print(repr(s), '@%08X' % a, '<-', [('%08X' % f[0], hex(f[1])) for f in xrefs(a & ~0) ] or 'no direct xref')

# OSEnableInterrupts: mfmsr r3; ori r4,r3,0x8000; mtmsr r4
oei = [f for f in fns if words(f)[:3] == [0x7C6000A6, 0x60648000, 0x7C800124]]
print('OSEnableInterrupts?', ['%08X' % f[0] for f in oei])
# idle spin: bl OSEnableInterrupts; L: lwz rX,off(r13); cmpwi rX,0; beq L
for f in fns:
    w = words(f)
    for k in range(len(w) - 3):
        i = w[k]
        if i >> 26 == 18 and i & 1:
            t = f[0] + 4 * k + (((i & 0x3FFFFFC) ^ 0x2000000) - 0x2000000)
            if any(t == e[0] for e in oei):
                l, c, b = w[k + 1:k + 4]
                if l >> 26 == 32 and (l >> 16) & 31 == 13 and c >> 26 == 11 and b >> 26 == 16:
                    print('idle spin in fn_%08X: lwz@%08X beq@%08X -> %s' % (f[0], f[0] + 4*(k+1), f[0] + 4*(k+3), hex(b)))
