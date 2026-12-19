# -*- coding: utf-8 -*-
"""Locate call sites (BL) to a kernel function and report the caller's frame size.

Usage: python chain.py <Image.bin> <symbol> [<symbol> ...]
"""
import sys, importlib.util

spec = importlib.util.spec_from_file_location("pv", r"<CVE_TOOLKIT>\pi_verify.py")
pv = importlib.util.module_from_spec(spec)
spec.loader.exec_module(pv)

BASE = 0xFFFFFFC008000000


def sxt(v, bits):
    m = 1 << (bits - 1)
    return (v & (m - 1)) - (v & m)


def frame_of(img, addr):
    """Return (frame_size, [prologue instrs]) by scanning the prologue."""
    off = addr - BASE
    pro = []
    frame = None
    for i in range(0, 60):
        w = pv.u32(img, off + 4 * i)
        pro.append((addr + 4 * i, w))
        # sub sp, sp, #imm  => 0xD1000000 | imm12<<10 | 31<<5 | 31
        if (w & 0xFF8003FF) == 0xD10003FF:
            imm = (w >> 10) & 0xFFF
            frame = imm
            break
        # stp x29, x30, [sp, #-N]! prologue: 0xA9xx7BFD
        if (w & 0xFFC07FFF) == 0xA9807BFD:
            continue
    return frame, pro


def main():
    img = open(sys.argv[1], 'rb').read()
    r = pv.recover(img, verbose=False)
    syms = r[2] if isinstance(r, tuple) else r
    targets = sys.argv[2:]
    for t in targets:
        ta = syms.addr(t)
        print(f"### callers of {t} @ {ta:#x}")
        if ta is None:
            print("  (symbol missing)")
            continue
        found = 0
        # scan 4-byte aligned over the image
        for o in range(0, len(img) - 4, 4):
            w = pv.u32(img, o)
            if (w >> 26) != 0x25:      # BL
                continue
            pc = BASE + o
            tgt = pc + (sxt(w & 0x03FFFFFF, 26) << 2)
            if tgt != ta:
                continue
            caller = syms.name_at(pc)
            fr, pro = frame_of(img, syms.addr(caller) if caller else pc)
            print(f"  site {pc:#x}  caller={caller}  caller_frame={fr if fr is None else hex(fr)}")
            found += 1
            if found > 6:
                break
        if not found:
            print("  no BL found (maybe tail call / indirect)")


if __name__ == "__main__":
    main()