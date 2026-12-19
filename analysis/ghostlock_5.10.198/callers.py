import sys
from capstone import *
d=open(r'./lspriv/liblsprivilege.so','rb').read()
TEXT_OFF,TEXT_LEN,TEXT_VA=0x13e60,0x249d0,0x17e60
md=Cs(CS_ARCH_ARM64,CS_MODE_ARM)
ins=list(md.disasm(d[TEXT_OFF:TEXT_OFF+TEXT_LEN],TEXT_VA))
tgt={int(x,0) for x in sys.argv[1:]}
for i in ins:
    if i.mnemonic in ('bl','b'):
        try: a=int(i.op_str.strip('#'),0)
        except: continue
        if a in tgt: print(hex(i.address),'->',hex(a))
