# -*- coding: utf-8 -*-
"""Byte-level comparison of route-critical kernel functions, OLD vs NEW."""
import sys, hashlib
sys.path.insert(0, r'<CVE_TOOLKIT>')
import pi_verify as P

FUNCS = ['futex_wait_requeue_pi', 'rt_mutex_wait_proxy_lock', 'rt_mutex_start_proxy_lock',
         'rt_mutex_setprio', 'remove_waiter', 'task_blocks_on_rt_mutex',
         'rt_mutex_adjust_prio_chain', 'futex_lock_pi', 'futex_wait', '__arm64_sys_futex',
         'do_futex', 'core_sys_select', '__arm64_sys_pselect6', 'do_select',
         'get_task_mm', 'mm_access', 'mmput', '__set_task_comm', 'commit_creds']

def load(p):
    d = open(p, 'rb').read()
    img, sz, sym = P.recover(d, verbose=False)
    return img, sym

oi, osym = load(r'<CVE_TOOLKIT>\Image.bin')
ni, nsym = load(r'<WORKSPACE>\unpack1420\kernel')

print('%-26s %-10s %-10s %-8s %s' % ('function', 'size(old)', 'size(new)', 'same?', 'note'))
for f in FUNCS:
    a, b = osym.off(f), nsym.off(f)
    if a is None or b is None:
        print('%-26s %-10s %-10s %-8s %s' % (f, a, b, '-', 'MISSING')); continue
    # compare first 0x300 bytes
    da, db = oi[a:a + 0x300], ni[b:b + 0x300]
    same = da == db
    # count differing bytes
    n = sum(1 for x, y in zip(da, db) if x != y)
    print('%-26s 0x%-8x 0x%-8x %-8s %s' % (f, a, b, 'IDENT' if same else 'DIFF',
                                           '' if same else '%d/%d bytes differ in first 0x300' % (n, len(da))))