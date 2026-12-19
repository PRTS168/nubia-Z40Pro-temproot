import sys
sys.path.insert(0, r"<CVE_TOOLKIT>")
import pi_verify as P
d=open(r"<CVE_TOOLKIT>\Image.bin","rb").read()
img,size,syms=P.recover(d, verbose=False)
BASE=syms.base
def scan(fn, lo=0x700, hi=0x900):
    a=syms.addr(fn)
    if a is None: print("\n%s MISSING"%fn); return
    ins=P.disasm(img,a-BASE,BASE)
    print("\n### %s @0x%x insns=%d"%(fn,a,len(ins)))
    for pc,w,dd in ins:
        if not dd: continue
        k,rd,rn,imm=dd
        if k in ("ldaxr","ldaxr32","stxr") :
            print("  %06x %08x %s atomic"%(pc-BASE,w,k))
        elif k=="bl":
            nm=syms.name_at(imm) or ""
            if "spin" in nm or "mutex" in nm or "comm" in nm:
                print("  %06x %08x bl %s"%(pc-BASE,w,nm))
        elif k in ("ldr","str","ldr32","str32") and lo<=imm<=hi:
            print("  %06x %08x %-6s rd=%2d rn=%2d off=0x%03x"%(pc-BASE,w,k,rd,rn,imm))
for f in ("rt_mutex_setprio","__set_task_comm","get_task_mm"):
    scan(f)
