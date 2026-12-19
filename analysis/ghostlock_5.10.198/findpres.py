from capstone import *
d=open(r'./lspriv/liblsprivilege.so','rb').read()
md=Cs(CS_ARCH_ARM64,CS_MODE_ARM)
ins=list(md.disasm(d[0x13e60:0x13e60+0x249d0],0x17e60))
for k,i in enumerate(ins):
    if i.mnemonic=='strb' and ',' in i.op_str:
        ops=[o.strip() for o in i.op_str.split(',')]
        if len(ops)==2 and ops[1].startswith('[sp') and (ops[0].startswith('w')):
            prev=[x for x in ins[max(0,k-3):k]]
            txt=' | '.join(f"{p.mnemonic} {p.op_str}" for p in prev)
            if any(p.mnemonic=='mov' and p.op_str.endswith(', #1') and p.op_str.split(',')[0]==ops[0] for p in prev):
                print(hex(i.address), i.op_str, '  <<<', txt)
