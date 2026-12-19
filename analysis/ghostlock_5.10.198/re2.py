import sys
from capstone import *

SO = r'./lspriv/liblsprivilege.so'
d = open(SO, 'rb').read()
TEXT_OFF, TEXT_LEN, TEXT_VA = 0x13e60, 0x249d0, 0x17e60
md = Cs(CS_ARCH_ARM64, CS_MODE_ARM)
insns = list(md.disasm(d[TEXT_OFF:TEXT_OFF+TEXT_LEN], TEXT_VA))


def xrefs(targets, window=6):
    out = {}
    pages = {}
    for ins in insns:
        if ins.mnemonic == 'adrp':
            try:
                reg, imm = ins.op_str.split(', ')
                pages[reg] = (int(imm.strip('#'), 0), ins.address, 0)
            except Exception:
                pass
            continue
        # age
        for r in list(pages):
            p, a, age = pages[r]
            if age > window:
                del pages[r]
            else:
                pages[r] = (p, a, age+1)
        if ins.mnemonic in ('add', 'ldr', 'ldrb', 'str'):
            ops = [o.strip() for o in ins.op_str.split(',')]
            src = None
            imm = None
            for o in ops:
                if o.startswith('#0x') or o.startswith('#'):
                    try:
                        imm = int(o.strip('#'), 0)
                    except Exception:
                        pass
            for o in ops:
                if o in pages and o not in ('sp',):
                    src = o
                    break
            if src and imm is not None:
                va = pages[src][0] + imm
                if va in targets:
                    out.setdefault(va, []).append((ins.address, ins.mnemonic, ins.op_str))
    return out


def dump(start, count):
    hit = False
    for ins in insns:
        if ins.address >= start:
            hit = True
        if hit:
            print(hex(ins.address), ins.mnemonic, ins.op_str)
            count -= 1
            if count <= 0:
                break


if __name__ == '__main__':
    if sys.argv[1] == 'ref':
        tg = {int(x, 0) for x in sys.argv[2:]}
        r = xrefs(tg)
        for t in sorted(tg):
            print(hex(t), [(hex(a), m, o) for a, m, o in r.get(t, [])])
    elif sys.argv[1] == 'dump':
        dump(int(sys.argv[2], 0), int(sys.argv[3]))
