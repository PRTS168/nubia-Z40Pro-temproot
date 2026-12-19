import sys
sys.path.insert(0, r"<CVE_TOOLKIT>")
import pi_verify as P
d=open(r"<CVE_TOOLKIT>\Image.bin","rb").read()
img,size,syms=P.recover(d, verbose=False)
BASE=syms.base
a=syms.addr("rt_mutex_setprio"); ins=P.disasm(img,a-BASE,BASE)
for i,(pc,w,dd) in enumerate(ins):
    if dd and dd[0] in ("ldaxr32","ldaxr","stxr","add") and (dd[0]!="add" or dd[3] in (0x86c,0x874,0x880,0x868)):
        print("---- context around %06x %08x %s"%(pc-BASE,w,dd[0]))
        for j in range(max(0,i-8), i+4):
            p2,w2,d2=ins[j]
            if not d2: print("   %06x %08x .word"%(p2-BASE,w2)); continue
            k,rd,rn,imm=d2
            nm=syms.name_at(imm) if k=="bl" else ""
            print("   %06x %08x %-9s rd=%2d rn=%2d imm=%#06x %s"%(p2-BASE,w2,k,rd,rn,imm,nm))
