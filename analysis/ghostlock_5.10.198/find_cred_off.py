# Scan kernel Image.bin for the getuid()/geteuid() code pattern:
#   ldr xN, [xN, #cred_off]   ; current->cred
#   ldr w0, [xN, #4]          ; cred->uid
# to pin the cred offset independently of any profile assumption.
import struct, sys

IMG = r'<CVE_TOOLKIT>\Image.bin'
data = open(IMG, 'rb').read()
print('image bytes', len(data))


def ldr_x_imm(rt, rn, off):
    assert off % 8 == 0
    imm12 = off >> 3
    return 0xF9400000 | (imm12 << 10) | (rn << 5) | rt


def ldr_w_imm(rt, rn, off):
    assert off % 4 == 0
    imm12 = off >> 2
    return 0xB9400000 | (imm12 << 10) | (rn << 5) | rt


def find(pat):
    out = []
    start = 0
    while True:
        i = data.find(pat, start)
        if i < 0:
            break
        out.append(i)
        start = i + 1
    return out


results = {}
for off in range(0x760, 0x7a8, 8):
    for reg in range(0, 32):
        seq = struct.pack('<I', ldr_x_imm(reg, reg, off)) + struct.pack('<I', ldr_w_imm(0, reg, 4))
        hits = find(seq)
        if hits:
            results[(off, reg)] = hits

for (off, reg), hits in sorted(results.items()):
    print('cred_off=0x%x reg=x%d hits=%d at %s' % (off, reg, len(hits), [hex(h) for h in hits[:6]]))