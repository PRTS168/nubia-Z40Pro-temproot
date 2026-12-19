import struct, sys
from capstone import Cs, CS_ARCH_ARM64, CS_MODE_ARM

so = r'./lspriv/liblsprivilege.so'
d = open(so, 'rb').read()

# ELF64 little endian
assert d[:4] == b'\x7fELF'
e_phoff = struct.unpack_from('<Q', d, 0x20)[0]
e_phentsize = struct.unpack_from('<H', d, 0x36)[0]
e_phnum = struct.unpack_from('<H', d, 0x38)[0]
loads = []
for i in range(e_phnum):
    off = e_phoff + i * e_phentsize
    p_type, p_flags = struct.unpack_from('<II', d, off)
    p_offset, p_vaddr = struct.unpack_from('<QQ', d, off + 8)
    p_filesz = struct.unpack_from('<Q', d, off + 32)[0]
    if p_type == 1:
        loads.append((p_vaddr, p_offset, p_filesz))
print('PT_LOAD:', [(hex(v), hex(o), hex(s)) for v, o, s in loads])

def va2off(va):
    for v, o, s in loads:
        if v <= va < v + s:
            return o + (va - v)
    return None

def off2va(of):
    for v, o, s in loads:
        if o <= of < o + s:
            return v + (of - o)
    return None

def find_str(needle):
    i = d.find(needle)
    if i < 0: return None
    return off2va(i)

s_va = find_str(b'W2: cred')
print('string "W2: cred" va =', hex(s_va) if s_va else None)

if s_va:
    page = s_va & ~0xFFF
    imm = s_va & 0xFFF
    md = Cs(CS_ARCH_ARM64, CS_MODE_ARM)
    hits = []
    for v, o, s in loads:
        if not (o <= 0 and False):
            pass
    # scan every load segment's executable-ish bytes for adrp+add
    for v, o, s in loads:
        blob = d[o:o + s]
        for i in range(0, len(blob) - 8, 4):
            w1 = struct.unpack_from('<I', blob, i)[0]
            w2 = struct.unpack_from('<I', blob, i + 4)[0]
            if (w1 & 0x9F000000) != 0x90000000:
                continue
            rd = w1 & 0x1F
            immlo = (w1 >> 29) & 3
            immhi = (w1 >> 5) & 0x7FFFF
            val = (immhi << 2) | immlo
            if val & (1 << 20):
                val -= 1 << 21
            target = (v + i) & ~0xFFF
            target += val << 12
            if target != page:
                continue
            if (w2 & 0x7F800000) != 0x11000000:
                continue
            rn = (w2 >> 5) & 0x1F
            if rn != rd:
                continue
            imm12 = (w2 >> 10) & 0xFFF
            shift = (w2 >> 22) & 3
            if shift: imm12 <<= 12
            if target + imm12 == s_va:
                hits.append(v + i)
    print('xrefs:', [hex(h) for h in hits])
    for h in hits[:3]:
        print('\n--- around', hex(h))
        off = va2off(h) - 0x80
        base = off2va(off)
        for ins in md.disasm(d[off:off + 0x200], base):
            mark = ' <<<' if ins.address == h else ''
            print('%x: %-8s %s%s' % (ins.address, ins.mnemonic, ins.op_str, mark))