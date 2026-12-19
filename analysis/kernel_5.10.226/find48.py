import re
lines=open(r'<WORKSPACE>\lspriv_disasm.txt',encoding='utf-8',errors='replace').read().splitlines()
ins=[]
for ln in lines:
    m=re.match(r'\s*([0-9a-f]+):\s+(.*)$',ln)
    if m: ins.append((int(m.group(1),16),m.group(2).strip()))
# find all instructions reading/writing [xN, #0x48]
for i,(a,t) in enumerate(ins):
    if re.search(r'\[x\d+, #0x48\]',t) and 0x28000<=a<=0x3b100:
        # look back for adrp 0x47000 + add #0xd60
        ctx=[ins[j][1] for j in range(max(0,i-12),i+1)]
        if any('0xd60' in c for c in ctx) or True:
            if any(('0xd60' in c) for c in ctx):
                print('--- hit at %x'%a)
                for j in range(max(0,i-8),min(len(ins),i+18)):
                    print('%x: %s'%(ins[j][0],ins[j][1]))
