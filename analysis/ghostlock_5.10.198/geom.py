import sys, importlib.util
from capstone import Cs, CS_ARCH_ARM64, CS_MODE_ARM

g = r'<CVE_TOOLKIT>'
img_path = g + r'\Image.bin'
spec = importlib.util.spec_from_file_location('pv', g + r'\pi_verify.py')
pv = importlib.util.module_from_spec(spec); spec.loader.exec_module(pv)

d = open(img_path, 'rb').read()
img, size = pv.image_payload(d)
r = pv.recover(d, verbose=False)
syms = r[2]
BASE = 0xFFFFFFC008000000
pairs = sorted(syms.by_addr.items())
addrs = [a for a, _ in pairs]

md = Cs(CS_ARCH_ARM64, CS_MODE_ARM)
md.detail = False

def next_sym(a):
    import bisect
    i = bisect.bisect_right(addrs, a)
    return addrs[i] if i < len(addrs) else BASE + size

def dis(name):
    a = syms.addr(name)
    if a is None:
        print('MISSING', name); return None
    end = next_sym(a)
    off = a - BASE
    code = img[off:off + min(end - a, 0x4000)]
    ins = list(md.disasm(code, a))
    spd = 0
    adds = []
    calls = []
    frames = []
    for i in ins:
        m = i.mnemonic
        if m == 'sub' and i.op_str.startswith('sp, sp, #'):
            try: spd += int(i.op_str.split('#')[1], 0)
            except: pass
        elif m == 'add' and i.op_str.startswith('sp, sp, #'):
            try: spd -= int(i.op_str.split('#')[1], 0)
            except: pass
        elif m in ('stp','str') and '[sp, #-' in i.op_str:
            try:
                v = int(i.op_str.split('[sp, #-')[1].split(']')[0], 0)
                spd += v
            except: pass
        if m.startswith('add') and ', sp, #' in i.op_str:
            parts = i.op_str.replace(' ', '').split(',')
            if len(parts) == 3 and parts[0].startswith('x') or parts[0].startswith('w'):
                try:
                    adds.append((i.address, parts[0], int(parts[2].lstrip('#'), 0), spd))
                except: pass
        if m == 'bl':
            calls.append((i.address, i.op_str))
    return dict(name=name, start=a, end=end, ins=ins, spd=spd, adds=adds, calls=calls)

for fn in ('__arm64_sys_select', 'core_sys_select', 'do_select',
           '__arm64_sys_futex', 'do_futex', 'futex_wait_requeue_pi', 'futex_lock_pi'):
    x = dis(fn)
    if not x: continue
    print('\n=== %s @0x%x  end=0x%x  len=%d  final_sp_delta=0x%x' % (x['name'], x['start'], x['end'], len(x['ins']), x['spd']))
    print('  add reg, sp, #imm  (imm, sp_delta_at_that_point):')
    for a, reg, imm, sd in x['adds'][:14]:
        print('    0x%x  %s <- sp + 0x%x   (spdelta=0x%x)' % (a, reg, imm, sd))
    print('  bl calls:')
    for a, t in x['calls'][:10]:
        print('    0x%x  %s' % (a, t))