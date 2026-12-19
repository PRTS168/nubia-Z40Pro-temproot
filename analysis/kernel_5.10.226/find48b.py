import re
lines=open(r'<WORKSPACE>\lspriv_disasm.txt',encoding='utf-8',errors='replace').read().splitlines()
ins=[]
for ln in lines:
    m=re.match(r'\s*([0-9a-f]+):\s+(.*)$',ln)
    if m: ins.append((int(m.group(1),16),m.group(2).strip()))
for i,(a,t) in enumerate(ins):
    if re.search(r'\[x\d+, #0x48\]',t) and 0x28000<=a<=0x3b000:
        print('%x: %s'%(a,t))
