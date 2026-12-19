import re
lines=open(r'<WORKSPACE>\lspriv_disasm.txt',encoding='utf-8',errors='replace').read().splitlines()
ins=[]
for ln in lines:
    m=re.match(r'\s*([0-9a-f]+):\s+(.*)$',ln)
    if m: ins.append((int(m.group(1),16),m.group(2).strip()))
idx={a:i for i,(a,t) in enumerate(ins)}
# find function starts around 0x2bd00
start=0x2ba00; end=0x2c100
for a,t in ins:
    if start<=a<=end:
        print('%x: %s'%(a,t))
