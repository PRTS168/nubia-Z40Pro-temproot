import struct,re
d=open(r'<ROOT226_WORK>\lspriv_test','rb').read()
for va,name in [(0x69be,'seccomp'),(0x45d6,'comm'),(0x592d,'task_struct')]:
    pat=struct.pack('<Q',va)
    offs=[m.start() for m in re.finditer(re.escape(pat),d)]
    print(name,hex(va),'ptr occurrences',[hex(o) for o in offs])
