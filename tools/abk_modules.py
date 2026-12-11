#!/usr/bin/env python3
"""DOL fixup for gcn-recomp (gcn_add_game DOL_FIXUP): the native code in the audio banks.

Usage: abk_modules.py <main.dol> <out.dol> <disc image>

EA's audio banks (.abk, magic ABKC, inside the disc's .big archives) each carry a little
PowerPC code: straight-line setup functions that build the bank's event tables by calling
the audio API in the DOL. The game loads a bank wherever its allocator puts it and patches
each call site, `lis r12,0 / ori r12,r12,N / mtctr r12 / bctrl`, with entry N of the API's
import table in the DOL. Everything else in the code is position-independent.

This script reads every bank on the disc, patches its code the way the loader does, keeps
one copy of each distinct result, and appends them to the DOL as one text section at
canonical addresses (gcn-recomp docs/modules.md). Beside out.dol it writes:
  out.dol.modules  `canon size entry name` per module (hex; entry is an offset in the
                   module), for the recompiler/runtime
  out.dol.syms     the modules' functions in dtk's symbols.txt format
"""
import hashlib
import struct
import sys

IMPORT_TABLE = 0x803CEFA0   # the audio API's import table in the DOL
IMPORT_COUNT = 40
CANON_BASE = 0x81800000     # above RAM; nothing in the game uses it
BANK_CODE_RANGE = 0x84      # header words: code start, code end (bank-relative)


class Dol:
    def __init__(self, data):
        self.data = bytearray(data)
        self.offs = list(struct.unpack('>18I', data[0:72]))
        self.addrs = list(struct.unpack('>18I', data[72:144]))
        self.sizes = list(struct.unpack('>18I', data[144:216]))

    def read32(self, va):
        for o, a, s in zip(self.offs, self.addrs, self.sizes):
            if s and a <= va < a + s:
                return struct.unpack_from('>I', self.data, o + va - a)[0]
        raise KeyError(f'{va:08X} not in the DOL')

    def add_text(self, addr, blob):
        slot = next(i for i in range(7) if not self.sizes[i])
        end = max(o + s for o, s in zip(self.offs, self.sizes) if s)
        off = (end + 31) & ~31
        self.data[len(self.data):] = bytes(off - len(self.data)) + blob
        self.offs[slot], self.addrs[slot], self.sizes[slot] = off, addr, len(blob)
        self.data[0:216] = struct.pack('>54I', *self.offs, *self.addrs, *self.sizes)


def disc_files(img):
    def rd(o, n):
        img.seek(o)
        return img.read(n)
    fst_off, fst_size = struct.unpack('>II', rd(0x424, 8))
    fst = rd(fst_off, fst_size)
    n = struct.unpack('>I', fst[8:12])[0]
    strtab = fst[n * 12:]
    for i in range(1, n):
        w0, a, b = struct.unpack('>III', fst[i * 12:i * 12 + 12])
        if not (w0 >> 24):
            yield strtab[w0 & 0xFFFFFF:].split(b'\0')[0].decode('latin1'), a, b


def banks(img):
    """(name, bank bytes) for every ABKC bank in every BIGF archive on the disc."""
    for fname, base, _ in disc_files(img):
        if not fname.lower().endswith('.big'):
            continue
        img.seek(base)
        h = img.read(16)
        if h[:4] != b'BIGF':
            continue
        count, hdr = struct.unpack('>II', h[8:16])
        d = img.read(hdr)
        p = 0
        for _ in range(count):
            off, size = struct.unpack('>II', d[p:p + 8])
            p += 8
            e = d.index(b'\0', p)
            name = d[p:e].decode('latin1')
            p = e + 1
            img.seek(base + off)
            b = img.read(size)
            if b[:4] == b'ABKC':
                yield f'{fname}:{name}', b


def patch_code(code, imports):
    """Apply the loader's call-site patches; returns the patched code."""
    code = bytearray(code)
    for k in range(0, len(code) - 8, 4):
        lis, ori = struct.unpack_from('>II', code, k)
        if lis == 0x3D800000 and ori >> 16 == 0x618C:   # lis r12,0 / ori r12,r12,N
            n = ori & 0xFFFF
            if n >= len(imports):
                sys.exit(f'error: import {n} past the table')
            t = imports[n]
            struct.pack_into('>II', code, k, 0x3D800000 | (t >> 16), 0x618C0000 | (t & 0xFFFF))
    return bytes(code)


def functions(code):
    """(offset, size) of each function: stwu r1 prologue to its blr."""
    out, start = [], None
    for k in range(0, len(code), 4):
        w = struct.unpack_from('>I', code, k)[0]
        if w >> 16 == 0x9421 and start is None:
            start = k
        elif w == 0x4E800020 and start is not None:
            out.append((start, k + 4 - start))
            start = None
    return out


def main():
    dol_path, out_path, image = sys.argv[1:4]
    dol = Dol(open(dol_path, 'rb').read())
    imports = [dol.read32(IMPORT_TABLE + 4 * i) for i in range(IMPORT_COUNT)]
    seen = {}
    modules = []   # (canon, code, fns, name)
    addr = CANON_BASE
    with open(image, 'rb') as img:
        for name, b in banks(img):
            cs, ce = struct.unpack_from('>II', b, BANK_CODE_RANGE)
            code = patch_code(b[cs:ce], imports)
            fns = functions(code)
            if not fns:
                continue
            h = hashlib.sha1(code).digest()
            if h in seen:
                continue
            seen[h] = addr
            modules.append((addr, code, fns, name))
            addr = (addr + len(code) + 31) & ~31
    blob = bytearray()
    for canon, code, _, _ in modules:
        blob += bytes(canon - CANON_BASE - len(blob)) + code
    dol.add_text(CANON_BASE, bytes(blob))
    open(out_path, 'wb').write(dol.data)
    with open(out_path + '.modules', 'w') as f:
        for canon, code, fns, name in modules:
            short = name.rsplit('\\', 1)[-1].replace(' ', '_')
            f.write(f'{canon:08X} {len(code):X} {fns[0][0]:X} {short}\n')   # entry: offset in the module
    with open(out_path + '.syms', 'w') as f:
        for canon, code, fns, name in modules:
            for off, size in fns:
                f.write(f'fn_{canon + off:08X} = .text:0x{canon + off:08X}; // type:function size:0x{size:X}\n')
    print(f'abk_modules: {len(modules)} distinct bank modules, {sum(len(m[2]) for m in modules)} functions, '
          f'{len(blob):#x} bytes at {CANON_BASE:08X}')


if __name__ == '__main__':
    main()
