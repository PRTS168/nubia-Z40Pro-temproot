import struct
d=open(r'<ROOT226_WORK>\lspriv_test','rb').read()
def foff(va):
    # .data.rel.ro: va 0x40840 -> off 0x38840 ; rodata va==off
    if 0x40840<=va<0x40840+0x20c0: return va-0x40840+0x38840
    return va
def cstr(va):
    if 0x3b10<=va<0x3b10+0x7bc0:
        e=d.find(b'\x00',va)
        return d[va:e].decode('latin1','replace')
    return None
for va in range(0x41978,0x41f20,8):
    q=struct.unpack_from('<Q',d,foff(va))[0]
    s=cstr(q)
    extra=''
    if s is not None and 0<len(s)<40 and all(32<=ord(c)<127 for c in s): extra=' str="%s"'%s
    print('%06x: %016x%s'%(va,q,extra))
