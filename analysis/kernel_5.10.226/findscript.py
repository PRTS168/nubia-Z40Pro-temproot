import re
d=open(r'<ROOT226_WORK>\lspriv_test','rb').read()
for kw in [b'LSPrivilege root payload', b'root_evidence', b'rootd4', b'lsprivilege_root.sh', b'chmod 777']:
    idx=[m.start() for m in re.finditer(re.escape(kw),d)]
    print(kw, [hex(i) for i in idx[:5]])
