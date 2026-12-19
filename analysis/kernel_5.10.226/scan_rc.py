import os,re
root=r'<WORKSPACE>\rc_dump'
for dp,_,fs in os.walk(root):
    for f in fs:
        p=os.path.join(dp,f)
        try: lines=open(p,errors='ignore').read().splitlines()
        except: continue
        cur=[]; in_on=False; trig=''
        for i,l in enumerate(lines,1):
            s=l.strip()
            if s.startswith('on '):
                in_on=True; trig=s; cur=[]
            elif s.startswith('service ') or s.startswith('import '):
                in_on=False
            elif in_on and (s.startswith('exec') or s.startswith('write') or s.startswith('start ') or s.startswith('setprop ')):
                if '$' in s or ('exec' in s and '/data' in s) or 'setenforce' in s:
                    cur.append((i,s))
            if in_on and cur and (s=='' or l.startswith('    ')==False):
                pass
        # simpler: print all on-blocks with exec lines
        blocks=[]; i=0
        while i<len(lines):
            if lines[i].strip().startswith('on '):
                j=i+1; body=[]
                while j<len(lines) and (lines[j].startswith('    ') or lines[j].strip()=='' or lines[j].strip().startswith('#')):
                    if lines[j].strip() and not lines[j].strip().startswith('#'): body.append((j+1,lines[j].strip()))
                    j+=1
                if any(('exec' in b[1] and '$' in b[1]) or 'setenforce' in b[1] or ('write' in b[1] and '$' in b[1] and '/proc/sys' not in b[1]) for b in body):
                    print('FILE',p,'LINE',i+1,lines[i].strip())
                    for ln,b in body:
                        if 'exec' in b or 'write' in b or 'setenforce' in b: print('   ',ln,b)
                i=j
            else: i+=1
