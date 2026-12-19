import sys
from capstone import Cs, CS_ARCH_ARM64, CS_MODE_ARM

IMG = r'<CVE_TOOLKIT>\Image.bin'
data = open(IMG, 'rb').read()
md = Cs(CS_ARCH_ARM64, CS_MODE_ARM)
TEXT = 0xffffffc008000000

def dump(off, n):
    print('--- off 0x%x (va 0x%x) ---' % (off, TEXT + off))
    for ins in md.disasm(data[off:off + 4 * n], TEXT + off):
        print('  %x  %s %s' % (ins.address, ins.mnemonic, ins.op_str))

for a, b in [(0x7d0590, 24), (0x7d08e0, 24), (0x77e930, 16)]:
    dump(a, b)