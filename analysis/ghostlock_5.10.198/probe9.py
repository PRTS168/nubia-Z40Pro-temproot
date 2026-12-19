import sys
sys.path.insert(0, r"<CVE_TOOLKIT>")
import pi_verify as P
d=open(r"<CVE_TOOLKIT>\Image.bin","rb").read()
img,size,syms=P.recover(d, verbose=False)
BASE=syms.base
def adds(fn):
    a=syms.addr(fn)
    if a is None: return None
    out=[]
    for pc,w,dd in P.disasm(img,a-BASE,BASE):
        if dd and dd[0]=="add" and 0x840<=dd[3]<=0x8b0:
            out.append((pc-BASE,dd[3]))
    return out
for f in ("__set_task_comm","set_task_comm","get_task_mm","__get_task_mm","mm_access",
          "exit_mm","task_membarrier_flush","__task_pid_nr_ns"):
    r=adds(f)
    print("%-24s %s"%(f, "MISSING" if r is None else ("n="+str(len(r))+" "+", ".join("0x%x@%06x"%(o,a) for a,o in r[:8]))))
print("\n--- remove_waiter 里所有 add 立即数 ---")
a=syms.addr("remove_waiter")
for pc,w,dd in P.disasm(img,a-BASE,BASE):
    if dd and dd[0]=="add" and dd[3]>0x100:
        print("  %06x add x%d, x%d, #0x%x"%(pc-BASE,dd[1],dd[2],dd[3]))
