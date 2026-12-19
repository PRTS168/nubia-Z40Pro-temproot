# -*- coding: utf-8 -*-
"""Map the working profile's offset.* values onto old-image symbols, then compute
the same quantities for the new image."""
import sys
sys.path.insert(0, r'<CVE_TOOLKIT>')
import pi_verify as P

WORKING = {  # from the profile.bin that actually produced root
    'init_task': 0x278bec0,
    'init_cred': 0x27a0ae0,
    'empty_zero_page': 0x297c000,
    'root_task_group': 0x2981040,
    'selinux_enforcing': 0x2a30b98,
    'selinux_blob_sizes': 0x22e8278,
    'security_hook_heads': 0x22e7be8,
    'slide_nfulnl_logger': 0x27813a0,
    'slide_loggers_0_1': 0x27812d8,
    'slide_boot_id': 0x2a4fbb5,
}
CAND = ['init_task', 'init_cred', 'empty_zero_page', 'root_task_group',
        'selinux_state', 'selinux_enforcing', 'selinux_blob_sizes', 'security_hook_heads',
        'loggers', 'nfulnl_logger', 'sysctl_bootid', 'linux_banner', 'boot_id']

def load(path):
    d = open(path, 'rb').read()
    img, size, sym = P.recover(d, verbose=False)
    return img, size, sym

osi, _, osym = load(r'<CVE_TOOLKIT>\Image.bin')
nsi, _, nsym = load(r'<WORKSPACE>\unpack1420\kernel')

print('%-24s %-12s %-12s %-12s' % ('symbol', 'old_off', 'new_off', 'note'))
symvals = {}
for n in CAND:
    a = osym.off(n); b = nsym.off(n)
    symvals[n] = (a, b)
    print('%-24s %-12s %-12s' % (n, ('0x%x' % a) if a is not None else 'MISSING',
                                 ('0x%x' % b) if b is not None else 'MISSING'))

print('\n--- how the working profile relates to OLD symbols ---')
for key, work in WORKING.items():
    hits = []
    for n, (a, b) in symvals.items():
        if a is None:
            continue
        d = work - a
        if abs(d) <= 0x200:
            hits.append('%s%+d' % (n, d))
    print('%-22s 0x%09x  <=  %s' % (key, work, ', '.join(hits) if hits else 'NO NEARBY SYMBOL'))

print('\n--- proposed NEW values (same symbol / same delta) ---')
proposal = {}
for key, work in WORKING.items():
    hits = []
    for n, (a, b) in symvals.items():
        if a is None or b is None:
            continue
        d = work - a
        if abs(d) <= 0x200:
            hits.append((abs(d), n, d, b + d))
    if not hits:
        print('%-22s ??? no mapping' % key)
        continue
    hits.sort()
    _, n, d, newv = hits[0]
    proposal[key] = newv
    print('%-22s 0x%09x  (= %s%+d on new image)' % (key, newv, n, d))

print('\n--- profile-ready numbers (decimal) ---')
for k, v in proposal.items():
    print('    ("%s", %d),  # 0x%x' % (k, v, v))
print('\nrefs:')
for n in ('root_user', 'init_user_ns', 'init_groups'):
    print('    %-14s 0x%x' % (n, nsym.base + nsym.off(n)))