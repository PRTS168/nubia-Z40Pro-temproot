import sys
sys.path.insert(0, r"<CVE_TOOLKIT>")
import pi_verify as P
d=open(r"<CVE_TOOLKIT>\Image.bin","rb").read()
img,size,syms=P.recover(d, verbose=False)
B=syms.base
for pat in ("nfulnl_logger","nf_loggers","loggers","bootid","boot_id","selinux_state"):
    print("== %s"%pat)
    for n,addrs in sorted(syms.by_name.items()):
        if n==pat or n.endswith("_"+pat) or pat in n:
            if len(n)<40:
                for a in addrs[:3]:
                    print("   %-34s 0x%x off=0x%x"%(n,a,a-B))
