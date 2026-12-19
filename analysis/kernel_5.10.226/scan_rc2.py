import os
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
                while j<len(lines) and (lines[j].startswith('    ') or lines[j].strip()=='' or lines[j].strip().startswith('#')):
                    s=lines[j].strip()
                    if s and not s.startswith('#'): body.append((j+1,s))
                    j+=1
                for ln,s in body:
                    if ('exec' in s or 'setprop' in s or 'write' in s or s.startswith('start ')) and ('$' in s or '/data' in s or 'setenforce' in s or 'selinux' in s):
                        print(os.path.basename(p), i+1, trig)
                        print('   ',ln,s)
                i=j
            else: i+=1
