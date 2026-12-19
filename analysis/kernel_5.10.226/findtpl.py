d=open(r'<ROOT226_WORK>\lspriv_test','rb').read()
import re
for kw in [b'#!/system/bin/sh', b'HOME_DIR', b'SAFE_MODE', b'chmod 644 "$LOG"', b'root script']:
    idx=[m.start() for m in re.finditer(re.escape(kw),d)]
    print(kw,len(idx),[hex(i) for i in idx[:10]])
# print bytes around first HOME_DIR occurrence
i=d.find(b'HOME_DIR')
print(repr(d[i-200:i+400]))
