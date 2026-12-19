# Verify pid/tgid offsets: getpid()/gettid() read current->pid/tgid directly.
#   mrs xN, sp_el0 ; ldr w0, [xN, #imm]
import time
from capstone import Cs, CS_ARCH_ARM64, CS_MODE_ARM

IMG = r'<CVE_TOOLKIT>\Image.bin'
data = open(IMG, 'rb').read()
LIMIT = min(len(data), 0x1000000)
md = Cs(CS_ARCH_ARM64, CS_MODE_ARM)
hits = {}
CHUNK = 1 << 20
for base in range(0, LIMIT, CHUNK):
    blob = data[base:base + CHUNK]
    cur = None
    for ins in md.disasm(blob, base):
        if ins.mnemonic == 'mrs' and 'sp_el0' in ins.op_str:
            cur = [ins.op_str.split(',')[0].strip(), 0]
            continue
        if cur is None:
            continue
        cur[1] += 1
        if cur[1] > 3:
            cur = None
            continue
        if ins.mnemonic == 'ldr' and '[' in ins.op_str:
            dst, mem = ins.op_str.split(', ', 1)
            dst = dst.strip()
            inner = mem[1:mem.index(']')]
            parts = [x.strip() for x in inner.split(',')]
            if len(parts) == 2 and parts[0] == cur[0] and parts[1].startswith('#') and dst.startswith('w'):
                imm = int(parts[1][1:], 0)
                if 0x400 <= imm <= 0x800:
                    hits.setdefault(imm, []).append(hex(ins.address))
for imm, addrs in sorted(hits.items(), key=lambda kv: -len(kv[1]))[:10]:
    print('imm=0x%x count=%d e.g. %s' % (imm, len(addrs), addrs[:4]))