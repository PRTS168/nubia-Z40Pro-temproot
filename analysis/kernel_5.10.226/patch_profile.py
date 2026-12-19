# -*- coding: utf-8 -*-
"""Patch one or more uint64 values inside a PRIV1 profile in place (same size)."""
import struct, sys

def patch(path_in, path_out, kvs):
    d = bytearray(open(path_in, 'rb').read())
    magic, ver, fe, be, wtype, rlen, padv = struct.unpack_from('<IHHHHHH', d, 0)
    assert magic == 0x0D000721, hex(magic)
    off = 16 + rlen
    (nsec,) = struct.unpack_from('<H', d, off); off += 2
    hits = {}
    for _ in range(nsec):
        nlen = d[off]; off += 1
        sname = d[off:off+nlen].decode(); off += nlen
        (cnt,) = struct.unpack_from('<I', d, off); off += 4
        for _ in range(cnt):
            klen = d[off]; off += 1
            key = d[off:off+klen].decode(); off += klen
            val_off = off
            (val,) = struct.unpack_from('<Q', d, off); off += 8
            full = sname + '.' + key
            if full in kvs or key in kvs:
                newv = kvs.get(full, kvs.get(key))
                struct.pack_into('<Q', d, val_off, newv & 0xFFFFFFFFFFFFFFFF)
                hits[full] = (val, newv)
    for k in kvs:
        if not any(k == h or h.endswith('.' + k) for h in hits):
            print('WARN: key not found:', k)
    open(path_out, 'wb').write(bytes(d))
    for k, (a, b) in hits.items():
        print('  %s: %d -> %d' % (k, a, b))

if __name__ == '__main__':
    src, dst = sys.argv[1], sys.argv[2]
    kvs = {}
    for a in sys.argv[3:]:
        k, v = a.split('=', 1)
        kvs[k] = int(v, 0)
    patch(src, dst, kvs)
    print('wrote', dst, len(open(dst, 'rb').read()), 'bytes')