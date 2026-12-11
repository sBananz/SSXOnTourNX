"""Inspect a GameCube GCM/ISO: header, DOL sections, FST summary. Optional: extract main.dol."""
import struct, sys, os
iso = sys.argv[1]; out = sys.argv[2] if len(sys.argv) > 2 else None
f = open(iso, 'rb')
def rd(off, n): f.seek(off); return f.read(n)
u32 = lambda off: struct.unpack('>I', rd(off, 4))[0]
print('ID', rd(0,6).decode(), 'name', rd(0x20,64).split(b'\0')[0].decode())
dol_off, fst_off, fst_sz = u32(0x420), u32(0x424), u32(0x428)
print(f'DOL @0x{dol_off:x}  FST @0x{fst_off:x} size 0x{fst_sz:x}')
h = rd(dol_off, 0x100)
offs = struct.unpack('>18I', h[0:72]); addrs = struct.unpack('>18I', h[72:144]); sizes = struct.unpack('>18I', h[144:216])
bss_a, bss_s, entry = struct.unpack('>3I', h[216:228])
end = 0
for i in range(18):
    if sizes[i]:
        kind = 'TEXT' if i < 7 else 'DATA'
        print(f'  {kind}{i if i<7 else i-7}: file 0x{offs[i]:06x} addr 0x{addrs[i]:08x} size 0x{sizes[i]:x}')
        end = max(end, offs[i] + sizes[i])
print(f'  BSS 0x{bss_a:08x} size 0x{bss_s:x}  entry 0x{entry:08x}  dol size 0x{end:x}')
if out:
    open(out, 'wb').write(rd(dol_off, end)); print('wrote', out)
fst = rd(fst_off, fst_sz)
n = struct.unpack('>I', fst[8:12])[0]
strtab = fst[n*12:]
exts = {}; total = 0; files = []
for i in range(1, n):
    w0, a, b = struct.unpack('>III', fst[i*12:i*12+12])
    name = strtab[w0 & 0xffffff:].split(b'\0')[0].decode('latin1')
    if not (w0 >> 24):
        e = os.path.splitext(name)[1].lower(); exts[e] = exts.get(e, 0) + 1; total += b; files.append((b, name))
print(f'FST entries {n}, files {sum(exts.values())}, bytes {total/1e6:.1f} MB')
print('ext counts:', dict(sorted(exts.items(), key=lambda x: -x[1])[:20]))
print('largest:', [(n_, s) for s, n_ in sorted(files, reverse=True)[:12]])
print('rel/so modules:', [n_ for s, n_ in files if n_.lower().endswith(('.rel', '.dol', '.elf', '.map', '.sym'))])
