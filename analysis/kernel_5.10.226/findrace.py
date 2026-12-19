import re
lines=open(r'<WORKSPACE>\lspriv_disasm.txt',encoding='utf-8',errors='replace').read().splitlines()
ins=[]
for ln in lines:
    m=re.match(r'\s*([0-9a-f]+):\s+(.*)$',ln)
    if m: ins.append((int(m.group(1),16),m.group(2).strip()))
# search for adrp 0x6000 followed within 4 insns by anything mentioning 0x897 or 0x6900ish
for i,(a,t) in enumerate(ins):
    if '0x897' in t or '0x6b' in t and 'add' in t:
        print('%x: %s'%(a,t))
