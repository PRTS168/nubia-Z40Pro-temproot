# -*- coding: utf-8 -*-
import re, sys
targets = [int(x, 16) for x in sys.argv[2:]]
dis = sys.argv[1]
regs = {}
for ln in open(dis, encoding='utf-8', errors='replace'):
    m = re.match(r'\s*([0-9a-f]+):\s+(.*)$', ln)
    if not m:
        continue
    a = m.group(1); ins = m.group(2).strip()
    m2 = re.match(r'adrp\s+(x\d+),\s+(0x[0-9a-f]+)', ins)
    if m2:
        regs[m2.group(1)] = int(m2.group(2), 16)
        continue
    m2 = re.match(r'add\s+(x\d+),\s+(x\d+),\s+#(0x[0-9a-f]+|\d+)', ins)
    if m2:
        dst, src = m2.group(1), m2.group(2)
        if src in regs:
            val = regs[src] + int(m2.group(3), 0)
            regs[dst] = val
            if val in targets:
                print('HIT target=%#x at %s: %s' % (val, a, ins))
            continue
        regs.pop(dst, None)
        continue
    # anything else writing a reg to first operand invalidates it
    m2 = re.match(r'(?:ldr|mov|ldp|adr|ldrsw|uxtw)?\s*(x\d+)', ins)
    if m2:
        dst = m2.group(1)
        if not ins.startswith('str') and not ins.startswith('cmp') and not ins.startswith('tst'):
            regs.pop(dst, None)
    if ins.startswith('bl ') or ins.startswith('b ') or ins.startswith('ret') or ins.startswith('cb') or ins.startswith('tb'):
        regs.clear()