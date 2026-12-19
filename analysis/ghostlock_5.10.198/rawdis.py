import sys
from capstone import Cs, CS_ARCH_ARM64, CS_MODE_ARM

SO = r'./lspriv/liblsprivilege.so'
d = open(SO, 'rb').read()
lo = int(sys.argv[1], 0)
hi = int(sys.argv[2], 0)
# map VA to file offset for the second PT_LOAD
FILE_OFF, VA = 0x13e60, 0x17e60
md = Cs(CS_ARCH_ARM64, CS_MODE_ARM)
md.skipdata = True
start = FILE_OFF + (lo - VA)
end = FILE_OFF + (hi - VA)
for ins in md.disasm(d[start:end], lo):
    print('%08x  %-8s %s' % (ins.address, ins.mnemonic, ins.op_str))