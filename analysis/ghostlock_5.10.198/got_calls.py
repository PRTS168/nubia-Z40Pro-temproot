# Find call sites through the GOT for imported functions (full RELRO layout).
from elftools.elf.elffile import ELFFile
import sys
from capstone import Cs, CS_ARCH_ARM64, CS_MODE_ARM

SO = r'./lspriv/liblsprivilege.so'
elf = ELFFile(open(SO, 'rb'))
rela = elf.get_section_by_name('.rela.plt')
dynsym = elf.get_section_by_name('.dynsym')
got = {}
for r in rela.iter_relocations():
    name = dynsym.get_symbol(r['r_info_sym']).name
    got.setdefault(name, r['r_offset'])

want = sys.argv[1:] or ['fork', 'getuid', 'geteuid', 'read', 'write', 'poll', 'execve', 'prctl']

data = open(SO, 'rb').read()
md = Cs(CS_ARCH_ARM64, CS_MODE_ARM)
segs = [(0x0, 0x13e54, 0x0), (0x13e60, 0x249d0, 0x17e60), (0x38840, 0x3b0a0 - 0x38840, 0x40840)]
insns = []
for off, size, va in segs:
    insns.extend(list(md.disasm(data[off:off + size], va)))

for name in want:
    if name not in got:
        print(name, 'not imported')
        continue
    va = got[name]
    page = va & ~0xfff
    low = va & 0xfff
    hits = []
    for i in range(len(insns) - 3):
        ins = insns[i]
        if ins.mnemonic == 'adrp' and ins.op_str.startswith('x'):
            try:
                reg, imm = ins.op_str.split(', ')
                if int(imm.strip('#')) != page:
                    continue
            except Exception:
                continue
            reg = reg.strip()
            for j in range(i + 1, min(i + 4, len(insns))):
                nx = insns[j]
                if nx.mnemonic == 'ldr' and nx.op_str.startswith(reg + ', [' + reg):
                    try:
                        off2 = int(nx.op_str.split('#')[1].rstrip(']'), 0)
                    except Exception:
                        continue
                    if off2 == low:
                        blr = insns[j + 1] if j + 1 < len(insns) else None
                        hits.append((hex(ins.address), nx.op_str, blr.mnemonic + ' ' + blr.op_str if blr else ''))
    print('== %s (got 0x%x) hits=%d' % (name, va, len(hits)))
    for h in hits[:12]:
        print('   ', h)