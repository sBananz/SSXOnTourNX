"""Disassemble main.dol at a VA range: dis.py main.dol START [COUNT]"""
import struct, sys, capstone
d = open(sys.argv[1], 'rb').read()
offs = struct.unpack('>18I', d[0:72]); addrs = struct.unpack('>18I', d[72:144]); sizes = struct.unpack('>18I', d[144:216])
def v2o(va):
    for o, a, s in zip(offs, addrs, sizes):
        if s and a <= va < a + s: return o + va - a
start = int(sys.argv[2], 16); n = int(sys.argv[3]) if len(sys.argv) > 3 else 40
md = capstone.Cs(capstone.CS_ARCH_PPC, capstone.CS_MODE_32 | capstone.CS_MODE_BIG_ENDIAN | capstone.CS_MODE_PS)
o = v2o(start)
for i in range(n):
    w = d[o+4*i:o+4*i+4]; va = start + 4*i
    ins = list(md.disasm(w, va))
    print(f'{va:08X}  {w.hex()}  ' + (f'{ins[0].mnemonic} {ins[0].op_str}' if ins else '.word'))
