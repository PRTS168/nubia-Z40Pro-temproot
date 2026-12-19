# Build stub(VA) <-> import name mapping and list call sites of chosen imports.
import sys
from elftools.elf.elffile import ELFFile

SO = r'./lspriv/liblsprivilege.so'
elf = ELFFile(open(SO, 'rb'))
rela = elf.get_section_by_name('.rela.plt')
dynsym = elf.get_section_by_name('.dynsym')
got = []
for r in rela.iter_relocations():
    got.append((r['r_offset'], dynsym.get_symbol(r['r_info_sym']).name))
got.sort()
BASE_GOT = 0x42c88
STUB0 = 0x3c000
stub = {}
for off, name in got:
    idx = (off - BASE_GOT) // 8
    stub[STUB0 + idx * 16] = name

want = sys.argv[1:]
rev = {}
for s, n in stub.items():
    rev.setdefault(n, []).append(s)

# scan disassembly for bl #0x3cXXX
import re
calls = {}
for line in open(r'<CVE_TOOLKIT>\dis_full.txt', encoding='utf-8'):
    m = re.match(r'^([0-9a-f]{8})  bl\s+#0x([0-9a-f]+)', line)
    if not m:
        continue
    src = int(m.group(1), 16)
    dst = int(m.group(2), 16)
    if dst in stub:
        calls.setdefault(stub[dst], []).append(src)

if want:
    for n in want:
        print('%-18s stub=%s calls=%d %s' % (n, [hex(x) for x in rev.get(n, [])],
              len(calls.get(n, [])), [hex(a) for a in calls.get(n, [])][:12]))
else:
    for n, s in sorted(rev.items()):
        print('%-24s %s calls=%d' % (n, [hex(x) for x in s], len(calls.get(n, []))))
