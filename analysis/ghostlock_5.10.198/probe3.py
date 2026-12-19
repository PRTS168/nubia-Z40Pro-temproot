import sys
sys.path.insert(0, r"<CVE_TOOLKIT>")
import pi_verify as P
d=open(r"<CVE_TOOLKIT>\Image.bin","rb").read()
img,size,syms=P.recover(d, verbose=False)
BASE=syms.base
def show(fn, wanted, ctx=3):
    a=syms.addr(fn)
    if a is None: print(fn,"MISSING"); return
    ins=P.disasm(img, a-BASE, BASE)
    hits=[]
    for i,(pc,w,dd) in enumerate(ins):
        if not dd: continue
        k,rd,rn,imm=dd
        if k in ("ldr","str","ldr32","str32","add","sub","ldr_post","str_post","ldr_pre","str_pre") and imm in wanted:
            hits.append(i)
        elif k=="bl":
            nm=syms.name_at(imm) or ""
            if "spin_lock" in nm or "_raw_spin" in nm or nm.startswith("rb_"):
                hits.append(i)
    print("\n######## %s @0x%x  insns=%d"%(fn,a,len(ins)))
    seen=set()
    for i in hits:
        for j in range(max(0,i-ctx), min(len(ins), i+ctx+1)):
            if j in seen: continue
            seen.add(j)
            pc,w,dd=ins[j]
            if not dd:
                print("  %06x  %08x  .word"%(pc-BASE,w)); continue
            k,rd,rn,imm=dd
            nm=syms.name_at(imm) if k=="bl" else ""
            print("  %06x  %08x  %-9s rd=%2d rn=%2d imm=%#06x %s%s"%(pc-BASE,w,k,rd,rn,imm,nm,"  <<<" if j==i else ""))
for fn in ("remove_waiter","rt_mutex_adjust_prio_chain","task_blocks_on_rt_mutex"):
    show(fn,(0x86c,0x880,0x888,0x890,0x898))
