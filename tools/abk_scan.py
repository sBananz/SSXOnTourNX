"""Survey the native code carried in audio.big's .abk banks: size and instruction mix.
Usage: abk_scan.py <iso>"""
import struct, sys, collections, capstone
f = open(sys.argv[1], 'rb')
def rd(o, n): f.seek(o); return f.read(n)
fo, fs = struct.unpack('>II', rd(0x424, 8)); fst = rd(fo, fs)
n = struct.unpack('>I', fst[8:12])[0]; st = fst[n * 12:]
bigs = []
for i in range(1, n):
    w0, a, b = struct.unpack('>III', fst[i * 12:i * 12 + 12])
    name = st[w0 & 0xffffff:].split(b'\0')[0].decode()
    if not (w0 >> 24) and name.lower().endswith('.big'): bigs.append((a, b, name))
md = capstone.Cs(capstone.CS_ARCH_PPC, capstone.CS_MODE_32 | capstone.CS_MODE_BIG_ENDIAN | capstone.CS_MODE_PS)
mn = collections.Counter(); banks = 0; total = 0; sizes = []; hdrs = collections.Counter()
for base, size, bname in bigs:
    h = rd(base, 16)
    if h[:4] not in (b'BIGF', b'BIG4'): continue
    count, hdr = struct.unpack('>II', h[8:16]); d = rd(base + 16, hdr); p = 0
    for _ in range(count):
        off, sz = struct.unpack('>II', d[p:p + 8]); p += 8; e = d.index(b'\0', p); name = d[p:e].decode('latin1'); p = e + 1
        m = rd(base + off, 4)
        if m != b'ABKC': continue
        a = rd(base + off, sz); banks += 1
        cs, ce = struct.unpack('>II', a[0x84:0x8C])
        hdrs[a[0x7C:0x84].hex()] += 1
        code = a[cs:ce]; total += len(code); sizes.append((len(code), bname, name))
        for ins in md.disasm(code, cs):
            mn[ins.mnemonic] += 1
print('banks', banks, 'code bytes', hex(total), 'largest', sorted(sizes)[-3:])
print('hdr variants', hdrs.most_common(5))
print(sorted(mn.items(), key=lambda x: -x[1]))
