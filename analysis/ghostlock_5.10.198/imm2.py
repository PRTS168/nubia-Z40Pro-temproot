from capstone import *
d=open(r'./lspriv/liblsprivilege.so','rb').read()
md=Cs(CS_ARCH_ARM64,CS_MODE_ARM)
ins=list(md.disasm(d[0x13e60:0x13e60+0x249d0],0x17e60))
for i in ins:
    s=i.op_str
    if i.mnemonic=='add' and ('#0xc19' in s or s.endswith('#0x5c0')):
        print(hex(i.address), i.mnemonic, s)
