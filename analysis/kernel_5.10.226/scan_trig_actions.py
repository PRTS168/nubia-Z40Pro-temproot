import os,re
root=r'<WORKSPACE>\rc_dump'
for dp,_,fs in os.walk(root):
    for f in fs:
        p=os.path.join(dp,f)
        try: lines=open(p,errors='ignore').read().splitlines()
        except: continue
        i=0
        while i<len(lines):
            if lines[i].strip().startswith('on property:'):
                trig=lines[i].strip(); j=i+1; body=[]
                while j<len(lines) and (lines[j].startswith(' ') or lines[j].strip()=='') and not lines[j].strip().startswith('service '):
                    s=lines[j].strip()
                    if s and not s.startswith('#'): body.append(s)
                    j+=1
                hits=[b for b in body if re.match(r'(start|stop|restart)\s+',b) or 'exec' in b]
                if hits:
                    print(os.path.basename(p), trig)
                    for h in hits: print('    ',h)
                i=j
            else: i+=1
