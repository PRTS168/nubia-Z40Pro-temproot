# Find getuid/geteuid: mrs xN, sp_el0 -> ldr xM,[xN,#imm] -> ldr wZ,[xM,#4]
import struct, time
from capstone import Cs, CS_ARCH_ARM64, CS_MODE_ARM

IMG = r'<CVE_TOOLKIT>\Image.bin'
data = open(IMG, 'rb').read()
LIMIT = min(len(data), 0x1800000)
md = Cs(CS_ARCH_ARM64, CS_MODE_ARM)
hits = []
CHUNK = 1 << 20
for base in range(0, LIMIT, CHUNK):
    blob = data[base:base + CHUNK]
    cur = None      # (reg, addr, age)
    cand = None     # (reg, imm, addr, age)
    for ins in md.disasm(blob, base):
        if ins.mnemonic == 'mrs' and 'sp_el0' in ins.op_str:
            cur = [ins.op_str.split(',')[0].strip(), ins.address, 0]
            cand = None
            continue
        if cur is not None:
            cur[2] += 1
            if cur[2] > 8:
                cur = None
        if cand is not None:
            cand[3] += 1
        if ins.mnemonic == 'ldr' and '[' in ins.op_str:
            dst, mem = ins.op_str.split(', ', 1)
            dst = dst.strip()
            inner = mem[1:mem.index(']')]
            parts = [x.strip() for x in inner.split(',')]
            if len(parts) == 2 and parts[1].startswith('#'):
                base_reg = parts[0]
                imm = int(parts[1][1:], 0)
                # 1) pointer load from current
                if cur is not None and base_reg == cur[0] and dst.startswith('x') and 0x600 <= imm <= 0x900:
                    cand = [dst, imm, ins.address, 0]
                # 2) uid load from that pointer
                elif cand is not None and base_reg == cand[0] and imm == 4 and dst.startswith('w') and cand[3] <= 3:
                    hits.append((cand[1], hex(cand[2]), ins.address, dst))
for imm, a, b, d in hits:
    print('cred=0x%x  load@%s  uid@0x%x -> %s' % (imm, a, b, d))
print('total', len(hits))