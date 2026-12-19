# -*- coding: utf-8 -*-
"""Parse LSPrivilege PRIV1 (v2) binary profile and dump every section/key."""
import struct, sys

def parse(path):
    d = open(path, 'rb').read()
    magic, ver, fe, be, mw, rel_len, pad = struct.unpack_from('<IHHHHHH', d, 0)
    print(f'--- {path}')
    print(f'size={len(d)} magic={magic:#x} ver={ver} frontend={fe} backend={be} wire={mw}')
    assert magic == 0x0D000721, 'bad magic'
    o = 14
    rel = d[o:o+rel_len].decode('utf-8', 'replace')
    o += rel_len
    print(f'release="{rel}"')
    o += 2  # padding to kHeaderSize=16
    (nsec,) = struct.unpack_from('<H', d, o); o += 2
    print(f'sections={nsec}')
    for _ in range(nsec):
        (nl,) = struct.unpack_from('<B', d, o); o += 1
        name = d[o:o+nl].decode(); o += nl
        (cnt,) = struct.unpack_from('<I', d, o); o += 4
        print(f'  [{name}] {cnt} entries')
        for _ in range(cnt):
            (kl,) = struct.unpack_from('<B', d, o); o += 1
            key = d[o:o+kl].decode(); o += kl
            (val,) = struct.unpack_from('<Q', d, o); o += 8
            sv = val - (1 << 64) if val >= (1 << 63) else val
            print(f'      {key} = {val}   (signed {sv}, hex {val:#x})')
    print(f'consumed {o} / {len(d)} bytes  ' + ('OK' if o == len(d) else 'MISMATCH'))

if __name__ == '__main__':
    for p in sys.argv[1:]:
        parse(p)