import sys, struct
sys.path.insert(0, r"<CVE_TOOLKIT>")
import pi_verify as P
d=open(r"<CVE_TOOLKIT>\Image.bin","rb").read()
img,size,syms=P.recover(d, verbose=False)
it=syms.off("init_task"); a=syms.addr("noop_backing_dev_info")
print("init_task off 0x%x, anchor 0x%x"%(it,a))
hits=[o for o in range(0,0x1800,8) if P.u64(img,it+o)==a]
print("anchor hits in init_task[0:0x1800]:", [hex(h) for h in hits])
print("\nnon-zero words in init_task[0x820:0xb80]:")
for o in range(0x820,0xb80,8):
    v=P.u64(img,it+o)
    if v: print("  +0x%03x = 0x%016x"%(o,v))
