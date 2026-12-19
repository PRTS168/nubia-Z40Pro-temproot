import socket,struct,sys
SERIAL='<SERIAL>'
def rx(s,n):
    d=b''
    while len(d)<n:
        c=s.recv(n-len(d))
        if not c: break
        d+=c
    return d
def stat(path):
    s=socket.create_connection(('127.0.0.1',5037),4); s.settimeout(3)
    req=('host:transport:'+SERIAL).encode(); s.sendall(b'%04x'%len(req)+req); assert rx(s,4)==b'OKAY'
    b=b'sync:'; s.sendall(b'%04x'%len(b)+b); rep=rx(s,4)
    if rep!=b'OKAY': print(path,'sync open',rep); return
    pb=path.encode(); s.sendall(b'STAT'+struct.pack('<I',len(pb))+pb)
    mid=rx(s,4)
    if mid==b'STAT':
        body=rx(s,12); mode,size,mtime=struct.unpack('<III',body)
        print(f'{path}: rawmode={mode:o} size={size} mtime={mtime} type={(mode&0o170000):o}')
    elif mid==b'FAIL':
        sz=struct.unpack('<I',rx(s,4))[0]; print(path,'FAIL',rx(s,sz))
    else: print(path,'unknown',mid)
    s.close()
for p in sys.argv[1:]:
    try: stat(p)
    except Exception as e: print(p,'ERR',repr(e))
