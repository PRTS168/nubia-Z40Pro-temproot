from capstone import *
d=open(r'./lspriv/liblsprivilege.so','rb').read()
md=Cs(CS_ARCH_ARM64,CS_MODE_ARM)
ins=list(md.disasm(d[0x13e60:0x13e60+0x249d0],0x17e60))
for i in ins:
    if '#0x9fb' in i.op_str or '#0xac19' in i.op_str or '#0x5c0' == i.op_str[-5:]:
        print(hex(i.address), i.mnemonic, i.op_str)
