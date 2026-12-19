# Map PLT stubs to imported symbol names for liblsprivilege.so
from elftools.elf.elffile import ELFFile
import struct

SO = r'./lspriv/liblsprivilege.so'
f = open(SO, 'rb')
elf = ELFFile(f)
rela = elf.get_section_by_name('.rela.plt')
dynsym = elf.get_section_by_name('.dynsym')
entries = []
for r in rela.iter_relocations():
    sym = dynsym.get_symbol(r['r_info_sym'])
    entries.append((r['r_offset'], sym.name))
print('rela.plt entries', len(entries))

data = open(SO, 'rb').read()
# find PLT: pattern adrp x16, page ; ldr x17, [x16, #imm] ; add x16, x16, #imm2 ; br x17
import capstone
md = capstone.Cs(capstone.CS_ARCH_ARM64, capstone.CS_MODE_ARM)
seg = data[0:0x13e54]
insns = list(md.disasm(seg, 0))
plts = []
for i in range(len(insns) - 3):
    a, b, c, d = insns[i:i+4]
    if (a.mnemonic == 'adrp' and a.op_str.startswith('x16') and
        b.mnemonic == 'ldr' and b.op_str.startswith('x17, [x16') and
        c.mnemonic == 'add' and c.op_str.startswith('x16, x16') and
        d.mnemonic == 'br' and d.op_str == 'x17'):
        plts.append(a.address)
print('stubs found', len(plts))

# map in order (first stub is resolver in some layouts; align by count)
off = len(plts) - len(entries)
mapping = {}
for idx, addr in enumerate(plts):
    j = idx - off
    if 0 <= j < len(entries):
        mapping[entries[j][1]] = addr
for name in ('fork', 'getuid', 'geteuid', 'read', 'write', 'poll', 'execve', 'popen',
             'system', 'clock_gettime', 'mmap', 'prctl', 'kill', 'waitpid', 'pipe'):
    print('%-16s %s' % (name, hex(mapping[name]) if name in mapping else '-'))