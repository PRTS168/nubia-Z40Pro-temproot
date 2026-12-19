import re
lines=open(r'<WORKSPACE>\lspriv_disasm.txt',encoding='utf-8',errors='replace').read().splitlines()
for ln in lines:
    m=re.match(r'\s*([0-9a-f]+):\s+(.*)$',ln)
    if m:
        a=int(m.group(1),16)
        if 0x39380<=a<=0x39780: print('%x: %s'%(a,m.group(2).strip()))
