import re
d=open(r'<ROOT226_WORK>\lspriv_test','rb').read()
ss=[m.group().decode('latin1') for m in re.finditer(rb'[\x20-\x7e]{4,}', d)]
kw=['W3','seccomp','Seccomp','SECCOMP','TIF','profile','task_struct','comm','pi_lock','cred']
for s in ss:
    if any(k in s for k in kw):
        print(repr(s))
