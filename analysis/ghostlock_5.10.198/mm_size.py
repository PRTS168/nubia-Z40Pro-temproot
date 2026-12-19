# -*- coding: utf-8 -*-
"""Recover sizeof(struct mm_struct) from the image.

mm_init() calls kmem_cache_create_usercopy("mm_struct", sizeof(struct mm_struct), ...)
so the size is an immediate argument next to the string reference.
"""
import sys, importlib.util

spec = importlib.util.spec_from_file_location(
    "pv", r"<CVE_TOOLKIT>\pi_verify.py")
pv = importlib.util.module_from_spec(spec)
spec.loader.exec_module(pv)

BASE = 0xFFFFFFC008000000


def main():
    d = open(sys.argv[1], 'rb').read()
    img, size = pv.image_payload(d)
    r = pv.recover(d, verbose=False)
    syms = r[2]

    needle = b"mm_struct\x00"
    hits = []
    i = 0
    while True:
        i = img.find(needle, i)
        if i < 0:
            break
        hits.append(i)
        i += 1
    print("string hits:", [hex(h) for h in hits], "-> addrs:",
          [hex(BASE + h) for h in hits])

    # find ADRP/ADD pairs referencing each hit
    for h in hits:
        target = BASE + h
        page = target & ~0xFFF
        refs = []
        for off in range(0, len(img) - 8, 4):
            w1 = pv.u32(img, off)
            w2 = pv.u32(img, off + 4)
            # ADRP xD, page  (op=1, 10000)
            if (w1 & 0x9F000000) != 0x90000000:
                continue
            rd = w1 & 0x1F
            immhi = (w1 >> 5) & 0x7FFFF
            immlo = (w1 >> 29) & 0x3
            imm = (immhi << 2) | immlo
            if imm & (1 << 20):
                imm -= (1 << 21)
            pc = BASE + off
            got = (pc & ~0xFFF) + (imm << 12)
            if got != page:
                continue
            # ADD xD, xD, #imm12
            if (w2 & 0xFFC00000) != 0x91000000:
                continue
            if ((w2 >> 5) & 0x1F) != rd:
                continue
            imm12 = (w2 >> 10) & 0xFFF
            if (got + imm12) == target:
                refs.append(pc)
        for pc in refs:
            fn = syms.name_at(pc)
            print(f"  xref {pc:#x} in {fn}")
            # dump 40 instructions back to find mov w1, #imm
            start = pc - 160
            for o in range(start, pc + 8, 4):
                w = pv.u32(img, o - BASE)
                # MOVZ w1, #imm16  -> 0x52800000 | imm16<<5 | 1
                if (w & 0xFFE0001F) == 0x52800001:
                    imm = (w >> 5) & 0xFFFF
                    print(f"      mov w1, #{imm} ({imm:#x}) at {o:#x}")
                # MOVZ w2, #imm16
                if (w & 0xFFE0001F) == 0x52800002:
                    imm = (w >> 5) & 0xFFFF
                    print(f"      mov w2, #{imm} ({imm:#x}) at {o:#x}")
                # bl
                if (w >> 26) == 0x25:
                    t = o + (pv.sx(w & 0x3FFFFFF, 26) << 2)
                    nm = syms.name_at(t)
                    if nm and ("kmem_cache" in nm or "mm" in nm):
                        print(f"      bl {nm} at {o:#x}")


if __name__ == "__main__":
    main()