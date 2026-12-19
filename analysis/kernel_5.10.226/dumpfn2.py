import re
lines=open(r'<WORKSPACE>\lspriv_disasm.txt',encoding='utf-8',errors='replace').read().splitlines()
ins=[]
for ln in lines:
    m=re.match(r'\s*([0-9a-f]+):\s+(.*)$',ln)
    if m: ins.append((int(m.group(1),16),m.group(2).strip()))
for a,t in ins:
    if 0x33450<=a<=0x334b0:
        print('%x: %s'%(a,t))
