from capstone import *
d=open(r'./lspriv/liblsprivilege.so','rb').read()
md=Cs(CS_ARCH_ARM64,CS_MODE_ARM)
ins=list(md.disasm(d[0x13e60:0x13e60+0x249d0],0x17e60))
W={0x3a0fc,0x3a404,0x3a5fc}
for k,i in enumerate(ins):
    if i.mnemonic=='bl':
        try: a=int(i.op_str.strip('#'),0)
        except: continue
        if a in W:
            print('---',hex(i.address),'->',hex(a))
            for p in ins[max(0,k-6):k]:
                print('    ',hex(p.address),p.mnemonic,p.op_str)
