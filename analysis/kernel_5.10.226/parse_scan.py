import re,sys
raw=open(r'<WORKSPACE>\scan_a.txt').read().splitlines()
print('lines',len(raw))
for i,line in enumerate(raw[:3]):
    m=re.search(r'comm="([^"]*)"',line)
    vals=dict((k,int(v,16)) for k,v in re.findall(r'(o[0-9a-f]+)=(0x[0-9a-f]+)',line))
    print('==',i,'comm',m.group(1) if m else None,'nfields',len(vals))
    ks=sorted(vals, key=lambda x:int(x[1:],16))
    if not ks: continue
    base=int(ks[0][1:],16)
    for k in ks:
        off=int(k[1:],16); v=vals[k]
        # print range that has interesting values
        if v!=0:
            print('  +0x%x = 0x%016x'%(off,v))
