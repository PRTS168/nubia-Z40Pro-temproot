d=open(r'<ROOT226_WORK>\lspriv_test','rb').read()
for kw in [b'runtime home', b'root script written', b'LSPrivilege', b'payload', b'.lsprivilege_root.sh']:
    idx=[m.start() for m in __import__('re').finditer(__import__('re').escape(kw),d)]
    print(kw, [hex(i) for i in idx[:8]])
i=d.find(b'runtime home'); print(d[i-40:i+160])
i=d.find(b'root script written'); print(d[i-40:i+160])
