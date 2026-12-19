# -*- coding: utf-8 -*-
"""Independent re-verification of task_struct / cred offsets and stack geometry
for a raw arm64 Image, using pi_verify.py's kallsyms recovery + decoder."""
import sys, struct, os
sys.path.insert(0, r'<CVE_TOOLKIT>')
import pi_verify as P

KERN = r'<WORKSPACE>\unpack1420\kernel'
OUT = r'<WORKSPACE>\dis226'
os.makedirs(OUT, exist_ok=True)

d = open(KERN, 'rb').read()
img, size, sym = P.recover(d)
base = sym.base
def o(n): return sym.off(n)
def u32(off): return struct.unpack_from('<I', img, off)[0]
def u64(off): return struct.unpack_from('<Q', img, off)[0]
def s32(off): return struct.unpack_from('<i', img, off)[0]

def a2n(addr):
    n = sym.name_at(addr)
    return n if n else ('0x%x' % addr)

print('\n########## 0. image identity ##########')
print('base=_text 0x%x   image_payload size 0x%x' % (base, size))
print('_end off 0x%x -> 0x%x' % (o('_end'), base + o('_end')))
print('dir in image for release:',
      img.find(b'Linux version 5.10.226-android12-9-00047-g4968e29b7f92-ab12786767'))

# ---------------- 1. symbol offsets needed by profile ----------------
need = ['init_task', 'init_cred', 'empty_zero_page', 'root_task_group',
        'selinux_state', 'selinux_enforcing', 'selinux_blob_sizes', 'security_hook_heads',
        'loggers', 'nfulnl_logger', 'sysctl_bootid', 'root_user', 'init_user_ns',
        'init_groups', 'init_ucounts', 'noop_backing_dev_info']
print('\n########## 1. symbol offsets (image off, as profile wants) ##########')
symtab = {}
for n in need:
    v = o(n)
    print('  %-24s %s' % (n, 'MISSING' if v is None else '%d  0x%x' % (v, v)))
    symtab[n] = v

# ---------------- 2. init_task static anchors ----------------
print('\n########## 2. init_task static anchors ##########')
it = o('init_task'); ic = o('init_cred')
checks = []
def chk(label, exp, got, ok=None):
    ok = (exp == got) if ok is None else ok
    checks.append((label, exp, got, ok))
    print('  [%s] %-28s expect=%s got=%s' % ('OK ' if ok else 'BAD', label, exp, got))

chk('prio', 120, s32(it + 0x084))
chk('normal_prio', 120, s32(it + 0x08c))
chk('sched_task_group', base + o('root_task_group'), u64(it + 0x310))
chk('tasks.next self', base + it + 0x4c8, u64(it + 0x4c8))
chk('atomic_flags', 0, u64(it + 0x590))
chk('pid', 0, s32(it + 0x5c8))
chk('tgid', 0, s32(it + 0x5cc))
chk('real_cred', base + ic, u64(it + 0x778))
chk('cred', base + ic, u64(it + 0x780))
chk('comm', b'swapper', img[it + 0x790: it + 0x790 + 8][:7])
chk('loginuid(-1)@0x840', 0xFFFFFFFF, u32(it + 0x840))
chk('sessionid(-1)@0x844', 0xFFFFFFFF, u32(it + 0x844))
chk('seccomp.mode@0x848', 0, u32(it + 0x848))
# extra discriminators around cred
chk('0x770 u64', 0, u64(it + 0x770), ok=None)

print('\nwindow init_task+0x760..0x8a0:')
P.hexdump(img, it, 0x760, 0x8a0)

# ---------------- 3. struct cred layout from init_cred ----------------
print('\n########## 3. struct cred layout (from init_cred) ##########')
print('  usage      +0x00 = %d' % u32(ic))
print('  securebits +0x24 = %d' % u32(ic + 0x24))
for i in range(5):
    print('  cap[%d]     +0x%02x = 0x%x' % (i, 40 + i * 8, u64(ic + 40 + i * 8)))
print('  bytes 0x50..0x60: ' + img[ic + 0x50: ic + 0x60].hex())
for off, nm in ((0x58, 'user'), (0x60, 'user_ns'), (0x68, 'ucounts'), (0x70, 'group_info'),
                (0x78, 'security')):
    v = u64(ic + off)
    print('  %-9s +0x%02x = 0x%x  %s' % (nm, off, v, a2n(v) if v else ''))
print('  root_user    = 0x%x' % (base + o('root_user')))
print('  init_user_ns = 0x%x' % (base + o('init_user_ns')))
print('  init_groups  = 0x%x' % (base + o('init_groups')))

# ---------------- 4. PI function disassembly ----------------
PIF = ['remove_waiter', 'task_blocks_on_rt_mutex', 'rt_mutex_setprio',
       'rt_mutex_adjust_prio_chain', 'rt_mutex_start_proxy_lock']
def dump(name):
    off = o(name)
    if off is None:
        print('  %s MISSING' % name); return None
    ins = P.disasm(img, off, base)
    lines = []
    for addr, w, dec in ins:
        rel = addr - (base + off)
        if dec is None:
            lines.append('  +%04x %08x  <undecoded>' % (rel, w)); continue
        k = dec[0]
        if k in ('ldr', 'str', 'ldr32', 'str32'):
            imm = dec[3]
            s = '  +%04x %08x  %-6s r%d, [r%d, #0x%x]   @task+0x%x' % (rel, w, k, dec[1], dec[2], imm, imm)
            if imm in (0x86c, 0x868, 0x870, 0x878, 0x880, 0x888, 0x890, 0x898, 0x778, 0x780, 0x790, 0x848):
                s += '   <<<<'
            lines.append(s)
        elif k in ('add', 'sub'):
            imm = dec[3]
            s = '  +%04x %08x  %-6s r%d, r%d, #0x%x' % (rel, w, k, dec[1], dec[2], imm)
            if imm in (0x86c, 0x868, 0x870, 0x878, 0x880, 0x888, 0x890, 0x898):
                s += '   <<<<'
            lines.append(s)
        elif k == 'bl':
            lines.append('  +%04x %08x  bl    %s' % (rel, w, a2n(dec[3])))
        else:
            lines.append('  +%04x %08x  %s' % (rel, w, dec))
    txt = '\n'.join(lines)
    open(os.path.join(OUT, 'dis_%s.txt' % name), 'w', encoding='utf-8').write(txt)
    return txt

print('\n########## 4. PI function offsets-hit summary ##########')
for f in PIF:
    off = o(f)
    if off is None:
        print('  %-30s MISSING' % f); continue
    ins = P.disasm(img, off, base)
    hits = {}
    for addr, w, dec in ins:
        if not dec: continue
        if dec[0] in ('ldr', 'str', 'ldr32', 'str32', 'add', 'sub'):
            imm = dec[3]
            if dec[0] in ('add', 'sub', 'ldr', 'str', 'ldr32', 'str32') and imm >= 0x700 and imm <= 0xa00:
                hits.setdefault(imm, []).append(dec[0])
    print('  %-30s @0x%x  %s' % (f, base + off,
          ', '.join('0x%x:%s' % (k, '/'.join(sorted(set(v)))) for k, v in sorted(hits.items()))))

# ---------------- 5. struct cred size ----------------
print('\n########## 5. cred size (put_cred_rcu) ##########')
t = dump('put_cred_rcu')
if t:
    for ln in t.splitlines():
        if 'sub' in ln or 'str' in ln or 'bl' in ln:
            print(ln)