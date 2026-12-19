import sys
from capstone import *

SO = r'./lspriv/liblsprivilege.so'
d = open(SO, 'rb').read()
TEXT_OFF, TEXT_LEN = 0x17e60, 0x23f98
md = Cs(CS_ARCH_ARM64, CS_MODE_ARM)
md.detail = False
insns = list(md.disasm(d[TEXT_OFF:TEXT_OFF+TEXT_LEN], TEXT_OFF))
idx = {i.address: k for k, i in enumerate(insns)}


def find_refs(targets):
    """adrp xN, page ; add xN, xN, #off  -> page+off in targets"""
    res = {}
    for k, ins in enumerate(insns):
        if ins.mnemonic != 'adrp':
            continue
        try:
            reg, imm = ins.op_str.split(', ')
            page = int(imm.strip('#'), 0)
        except Exception:
            continue
        # look ahead up to 4 instrs for add same reg
        for j in range(k+1, min(k+5, len(insns))):
            n = insns[j]
            if n.mnemonic == 'add' and n.op_str.startswith(reg + ', ' + reg + ', #'):
                try:
                    off = int(n.op_str.split('#')[1], 0)
                except Exception:
                    break
                va = page + off
                if va in targets:
                    res.setdefault(va, []).append(n.address)
                break
            if n.mnemonic in ('adrp', 'bl', 'b'):
                break
    return res


def dump(start, count):
    k = None
    for a in sorted(idx):
        if a >= start:
            k = idx[a]
            break
    for ins in insns[k:k+count]:
        print(hex(ins.address), ins.mnemonic, ins.op_str)


if __name__ == '__main__':
    if sys.argv[1] == 'ref':
        targets = {int(x, 0) for x in sys.argv[2:]}
        r = find_refs(targets)
        for t in sorted(r):
            print(hex(t), [hex(x) for x in r[t]])
    elif sys.argv[1] == 'dump':
        dump(int(sys.argv[2], 0), int(sys.argv[3]))