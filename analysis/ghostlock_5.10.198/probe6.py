import sys, struct
sys.path.insert(0, r"<CVE_TOOLKIT>")
import pi_verify as P
d=open(r"<CVE_TOOLKIT>\Image.bin","rb").read()
img,size,syms=P.recover(d, verbose=False)
B=syms.base
for n in ("selinux_state","selinux_enforcing","security_hook_heads","selinux_blob_sizes",
          "init_user_ns","init_groups","root_user","noop_backing_dev_info","init_task","init_cred"):
    a=syms.addr(n)
    print("%-22s %s"%(n, "MISSING" if a is None else "0x%x  off=0x%x"%(a,a-B)))
print("\nselinux_state bytes:", img[syms.off("selinux_state"):syms.off("selinux_state")+16].hex())
