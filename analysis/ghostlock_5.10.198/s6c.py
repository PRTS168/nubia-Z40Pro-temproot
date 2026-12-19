from capstone import *
d=open(r'./lspriv/liblsprivilege.so','rb').read()
md=Cs(CS_ARCH_ARM64,CS_MODE_ARM)
ins=list(md.disasm(d[0x13e60:0x13e60+0x249d0],0x17e60))
for i in ins:
    if i.mnemonic in ('str','strb','stur','sturb') and '#0x6c]' in i.op_str:
        print(hex(i.address), i.mnemonic, i.op_str)
