# -*- coding: utf-8 -*-
"""Compare instruction streams (mnemonics only, branch targets ignored) and print
the exact stack geometry numbers for old/new images."""
import sys
sys.path.insert(0, r'<CVE_TOOLKIT>')
import pi_verify as P
from capstone import Cs, CS_ARCH_ARM64, CS_MODE_LITTLE_ENDIAN
md = Cs(CS_ARCH_ARM64, CS_MODE_LITTLE_ENDIAN)

def load(p):
    d = open(p, 'rb').read()
    img, sz, sym = P.recover(d, verbose=False)
    return img, sym

oi, osym = load(r'<CVE_TOOLKIT>\Image.bin')
ni, nsym = load(r'<WORKSPACE>\unpack1420\kernel')

def mnems(img, off, n=0xa00):
    return [(i.mnemonic, ''.join(c if not c.isdigit() else '#' for c in i.op_str))
            for i in md.disasm(img[off:off + n], off)]

FUNCS = ['futex_wait_requeue_pi', 'rt_mutex_wait_proxy_lock', 'rt_mutex_setprio',
         'remove_waiter', 'task_blocks_on_rt_mutex', 'rt_mutex_adjust_prio_chain',
         'core_sys_select', '__arm64_sys_pselect6', '__arm64_sys_futex', 'do_futex']
print('%-26s %-6s %-6s %-9s %s' % ('function', 'old#', 'new#', 'stream', 'first mismatch'))
for f in FUNCS:
    a, b = osym.off(f), nsym.off(f)
    ma, mb = mnems(oi, a), mnems(ni, b)
    n = min(len(ma), len(mb))
    mism = [(k, ma[k], mb[k]) for k in range(n) if ma[k] != mb[k]]
    same = len(ma) == len(mb) and not mism
    print('%-26s %-6d %-6d %-9s %s' % (f, len(ma), len(mb), 'SAME' if same else 'DIFF',
                                       '' if not mism else 'insn#%d %s vs %s' % mism[0]))

print('\n--- geometry (kernel-side stack slots) ---')
def geo(img, sym, fn, tag):
    off = sym.off(fn)
    ins = list(md.disasm(img[off:off + 0x300], off))
    frame = 0
    loc = []
    for i in ins:
        if i.mnemonic == 'stp' and '[sp, #-' in i.op_str and ']!' in i.op_str:
            frame += int(i.op_str.split('#-')[1].split(']')[0], 16)
        elif i.mnemonic == 'sub' and i.op_str.startswith('sp, sp, #'):
            frame += int(i.op_str.split('#')[1], 16)
        elif i.mnemonic in ('add',) and ', sp, #' in i.op_str:
            try:
                loc.append(int(i.op_str.split('#')[1], 16))
            except Exception:
                pass
    print('  %-22s %-4s frame=0x%-6x sp-slots=%s' % (fn, tag, frame, sorted(set(loc))))

for fn in ('__arm64_sys_pselect6', 'core_sys_select', '__arm64_sys_futex', 'do_futex',
           'futex_wait_requeue_pi'):
    geo(oi, osym, fn, 'OLD')
    geo(ni, nsym, fn, 'NEW')