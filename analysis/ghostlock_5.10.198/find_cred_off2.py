# Locate current->cred offset by finding the getuid()-style sequence:
#   mrs  xN, sp_el0          ; current
#   ldr  xM, [xN, #imm]      ; current->cred
#   ... ldr wZ, [xM, #4]     ; cred->uid
# We histogram the imm values that follow an sp_el0 read and are later
# dereferenced at +4 (uid).
import sys, struct, time
from capstone import Cs, CS_ARCH_ARM64, CS_MODE_ARM

IMG = r'<CVE_TOOLKIT>\Image.bin'
data = open(IMG, 'rb').read()
LIMIT = min(len(data), 0x1800000)
md = Cs(CS_ARCH_ARM64, CS_MODE_ARM)

hist = {}
examples = {}
CHUNK = 1 << 20
t0 = time.time()
for base in range(0, LIMIT, CHUNK):
    blob = data[base:base + CHUNK]
    pending = []  # list of (reg, imm, addr, idx)
    for ins in md.disasm(blob, base):
        if ins.mnemonic == 'mrs' and 'sp_el0' in ins.op_str:
            reg = ins.op_str.split(',')[0].strip()
            pending.append([reg, None, ins.address, 0])
            continue
        for p in pending:
            p[3] += 1
        pending = [p for p in pending if p[3] <= 6]
        if ins.mnemonic in ('ldr', 'ldur') and '[' in ins.op_str:
            try:
                dst, mem = ins.op_str.split(', ', 1)
            except ValueError:
                continue
            dst = dst.strip()
            if not mem.startswith('['):
                continue
            inner = mem[1:mem.index(']')]
            parts = [x.strip() for x in inner.split(',')]
            if len(parts) != 2 or not parts[1].startswith('#'):
                continue
            basereg = parts[0]
            try:
                imm = int(parts[1][1:], 0)
            except ValueError:
                continue
            for p in pending:
                if p[0] == basereg and p[1] is None and 0x600 <= imm <= 0x900:
                    key = (imm, dst.startswith('w'))
                    hist[key] = hist.get(key, 0) + 1
                    examples.setdefault(key, []).append((hex(ins.address), ins.mnemonic, ins.op_str))
    if base % (8 * CHUNK) == 0:
        print('scanned 0x%x  %.1fs' % (base, time.time() - t0), flush=True)

print('--- histogram (imm, is_w) ---')
for k, v in sorted(hist.items(), key=lambda kv: -kv[1])[:20]:
    print('imm=0x%x w=%s count=%d  e.g. %s' % (k[0], k[1], v, examples[k][:3]))