# -*- coding: utf-8 -*-
"""Differential stack-geometry check: OLD 5.10.198 vs NEW 5.10.226.
Prints prologue frame size and every sp-relative local for the pselect/futex chain."""
import sys
sys.path.insert(0, r'<CVE_TOOLKIT>')
import pi_verify as P
from capstone import Cs, CS_ARCH_ARM64, CS_MODE_LITTLE_ENDIAN

md = Cs(CS_ARCH_ARM64, CS_MODE_LITTLE_ENDIAN)
md.detail = False

FUNCS = ['__arm64_sys_pselect6', '__arm64_sys_select', 'core_sys_select',
         'do_select', '__arm64_sys_futex', 'do_futex', 'futex_wait_requeue_pi',
         'futex_wait']

def analyze(path, tag):
    d = open(path, 'rb').read()
    img, size, sym = P.recover(d, verbose=False)
    base = sym.base
    print('#' * 78)
    print('##', tag, ' base=0x%x' % base)
    res = {}
    for fn in FUNCS:
        off = sym.off(fn)
        if off is None:
            print('  %-24s MISSING' % fn); res[fn] = None; continue
        code = img[off: off + 0x400]
        ins = list(md.disasm(code, base + off))
        frame = 0
        locals_ = []
        calls = []
        for i in ins:
            op = i.op_str
            if i.mnemonic == 'stp' and '[sp, #-' in op and ']!' in op:
                try:
                    frame += int(op.split('#-')[1].split(']')[0], 16)
                except Exception:
                    pass
            elif i.mnemonic == 'sub' and op.startswith('sp, sp, #'):
                try:
                    frame += int(op.split('#')[1], 16)
                except Exception:
                    pass
            elif i.mnemonic in ('add', 'str', 'stp', 'ldr', 'ldp', 'strb', 'mov') and 'sp, #' in op:
                for part in op.split(', '):
                    if part.startswith('#'):
                        try:
                            v = int(part[1:], 16)
                        except Exception:
                            continue
                        locals_.append((v, i.mnemonic, op))
            elif i.mnemonic == 'bl':
                calls.append((i.address - (base + off), op))
        locals_.sort()
        print('  %-24s @+0x%06x  frame=0x%x' % (fn, off, frame))
        seen = set()
        for v, mn, op in locals_:
            key = (v, mn)
            if key in seen or v < 0x8:
                continue
            seen.add(key)
            print('        sp+#0x%03x  %-6s %s' % (v, mn, op))
        for rel, op in calls[:6]:
            print('        +0x%04x bl %s' % (rel, op))
        res[fn] = (frame, [v for v, _, _ in locals_])
    return res

old = analyze(r'<CVE_TOOLKIT>\Image.bin', 'OLD 5.10.198')
new = analyze(r'<WORKSPACE>\unpack1420\kernel', 'NEW 5.10.226')

print('\n' + '=' * 78)
print('DIFF SUMMARY (frame sizes)')
for fn in FUNCS:
    a = old.get(fn); b = new.get(fn)
    fa = a[0] if a else None
    fb = b[0] if b else None
    print('  %-24s old=%-6s new=%-6s %s' % (fn, fa, fb, 'SAME' if fa == fb else '*** DIFF ***'))