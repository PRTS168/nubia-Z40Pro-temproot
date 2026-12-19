import sys, struct
p = sys.argv[1]
d = open(p, 'rb').read()
print('size', len(d))
e_type, e_machine = struct.unpack_from('<HH', d, 16)
e_entry = struct.unpack_from('<Q', d, 24)[0]
e_phoff = struct.unpack_from('<Q', d, 32)[0]
e_shoff = struct.unpack_from('<Q', d, 40)[0]
e_phentsize, e_phnum = struct.unpack_from('<HH', d, 54)
e_shentsize, e_shnum, e_shstrndx = struct.unpack_from('<HHH', d, 58)
print('e_type', e_type, 'machine', e_machine, 'entry', hex(e_entry),
      'phnum', e_phnum, 'shnum', e_shnum)

secs = []
for i in range(e_shnum):
    off = e_shoff + i * e_shentsize
    name, typ, flags, addr, offset, size, link, info, align, entsize = struct.unpack_from('<IIQQQQIIQQ', d, off)
    secs.append((name, typ, addr, offset, size, link, entsize))

hs = d[secs[e_shstrndx][3]:secs[e_shstrndx][3] + secs[e_shstrndx][4]]
def sname(n):
    return hs[n:hs.index(b'\0', n)].decode()

for i, s in enumerate(secs):
    n = sname(s[0])
    if n in ('.dynsym', '.dynstr', '.symtab', '.strtab', '.interp', '.init_array', '.text'):
        print('sec', i, n, 'addr', hex(s[2]), 'off', s[3], 'size', s[4], 'entsize', s[6])

print('program headers:')
for i in range(e_phnum):
    off = e_phoff + i * e_phentsize
    p_type, p_flags, p_offset, p_vaddr, p_paddr, p_filesz, p_memsz, p_align = struct.unpack_from('<IIQQQQQQ', d, off)
    print('  type', p_type, 'flags', p_flags, 'vaddr', hex(p_vaddr), 'filesz', p_filesz)

for i, s in enumerate(secs):
    n = sname(s[0])
    if n == '.dynsym':
        strtab = secs[s[5]]
        ents = s[6] or 24
        cnt = s[4] // ents
        st = d[strtab[3]:strtab[3] + strtab[4]]
        print('dynsym entries', cnt)
        for k in range(cnt):
            o = s[3] + k * ents
            nm, info, other, shndx, val, sz = struct.unpack_from('<IBBHQQ', d, o)
            nmb = st[nm:st.index(b'\0', nm)].decode(errors='replace')
            if not nmb:
                continue
            if 'main' in nmb.lower() or nmb.startswith('Java_') or nmb in ('_start', '__libc_init'):
                print('  ', nmb, hex(val), sz, shndx)