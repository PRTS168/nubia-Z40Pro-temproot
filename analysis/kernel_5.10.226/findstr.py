import re
d=open(r'<ROOT226_WORK>\lspriv_test','rb').read()
# section .rodata vma=0x3b10 file offset? readelf-like from objdump -h not shown; compute mapping via readelf? Use llvm-objdump -h separately.
for kw in [b'seccomp\x00', b'W3: TIF_SECCOMP', b'comm\x00', b'task_struct\x00']:
    print(kw, [hex(i) for i in [d.find(kw)]])
