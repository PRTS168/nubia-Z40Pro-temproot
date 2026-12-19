# -*- coding: utf-8 -*-
import sys, struct
sys.path.insert(0, r'<CVE_TOOLKIT>')
import pi_verify as P

def go(path, tag):
    d = open(path, 'rb').read()
    img, size, sym = P.recover(d, verbose=False)
    base = sym.base
    def o(n): return sym.off(n)
    ic = o('init_cred')
    print('=' * 70)
    print(tag, 'base=0x%x init_cred off=0x%x' % (base, ic))
    print('slots of interest:')
    for n in ('root_user', 'init_user_ns', 'init_groups', 'init_ucounts', 'init_cred'):
        v = o(n)
        print('   %-14s %s' % (n, 'MISSING' if v is None else '0x%x' % (base + v)))
    root_user = base + o('root_user'); init_user_ns = base + o('init_user_ns')
    init_groups = base + o('init_groups')
    print('\ninit_cred full window 0x00..0xc0:')
    P.hexdump(img, ic, 0, 0xc0)
    print('\npointer slots found in 0x00..0xb8:')
    for off in range(0, 0xb8, 8):
        v = struct.unpack_from('<Q', img, ic + off)[0]
        if v == 0:
            continue
        note = ''
        if v == root_user: note = '<== root_user'
        elif v == init_user_ns: note = '<== init_user_ns'
        elif v == init_groups: note = '<== init_groups'
        elif v >> 48 == 0xffff: note = 'kernel ptr'
        print('   +0x%02x (%-3d) 0x%016x %s' % (off, off, v, note))

go(r'<WORKSPACE>\unpack1420\kernel', 'NEW 5.10.226')
go(r'<CVE_TOOLKIT>\Image.bin', 'OLD 5.10.198')