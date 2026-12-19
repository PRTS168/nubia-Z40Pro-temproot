import re
lines=open(r'<WORKSPACE>\lspriv_disasm.txt',encoding='utf-8',errors='replace').read().splitlines()
for ln in lines:
    m=re.match(r'\s*([0-9a-f]+):\s+(.*)$',ln)
    if m:
        a=int(m.group(1),16)
        if 0x2cc00<=a<=0x2cdc0 or 0x2d890<=a<=0x2d920: print('%x: %s'%(a,m.group(2).strip()))
