# Dump the whole .so text segment to a plain-text disassembly for grepping.
from capstone import Cs, CS_ARCH_ARM64, CS_MODE_ARM

SO = r'./lspriv/liblsprivilege.so'
OUT = r'<CVE_TOOLKIT>\dis_full.txt'
d = open(SO, 'rb').read()

segs = [(0x0, 0x13e54, 0x0), (0x13e60, 0x249d0, 0x17e60), (0x38840, 0x3b0a0 - 0x38840, 0x40840)]
md = Cs(CS_ARCH_ARM64, CS_MODE_ARM)
md.skipdata = True
with open(OUT, 'w', encoding='utf-8') as f:
    for off, size, va in segs:
        blob = d[off:off + size]
        f.write('\n===== SEG off=0x%x va=0x%x size=0x%x =====\n' % (off, va, size))
        for ins in md.disasm(blob, va):
            f.write('%08x  %-8s %s\n' % (ins.address, ins.mnemonic, ins.op_str))
print('done')
