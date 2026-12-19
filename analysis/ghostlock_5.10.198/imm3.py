from capstone import *
d=open(r'./lspriv/liblsprivilege.so','rb').read()
md=Cs(CS_ARCH_ARM64,CS_MODE_ARM)
ins=list(md.disasm(d[0x13e60:0x13e60+0x249d0],0x17e60))
want={'#0xbc1','#0x5c1','#0xc1a','#0x9fb'}
for k,i in enumerate(ins):
    if i.mnemonic=='add' and any(w in i.op_str for w in want):
        prev=[f"{p.mnemonic} {p.op_str}" for p in ins[max(0,k-3):k]]
        print(hex(i.address), i.op_str, '||', ' ; '.join(prev))
