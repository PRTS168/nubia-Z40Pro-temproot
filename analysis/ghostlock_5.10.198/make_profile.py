import struct, json

kern = open(r'<CVE_TOOLKIT>\Image.bin','rb').read()
base = 0xffffffc008000000
init_cred = 41552608
init_task = 41467584

def u64(o): return struct.unpack_from('<Q', kern, o)[0]
def u32(o): return struct.unpack_from('<I', kern, o)[0]
def s64(v): return v - (1<<64) if v >= (1<<63) else v

refs = []
for off in (128,136,144,152):
    v = u64(init_cred+off)
    refs.append((off, v, s64(v)))

print('init_cred refs:')
for off,v,s in refs:
    print(f'  +{off}: {v:#018x}  signed={s}')

print('init_cred usage', u32(init_cred))
print('caps[0..4]', [hex(u64(init_cred+40+i*8)) for i in range(5)])
print('securebits', hex(u32(init_cred+80)))
print('cap_bset', hex(u64(init_cred+88)))
print('bytes 120..176:', kern[init_cred+120:init_cred+176].hex())

conf = f'''# LSPrivilege kernel profile: 5.10.198-android12-9-00016-g26d1d5093064-ab11282459
# ZTE/nubia NX701J (P898A11), MyOS14.0.11, SM8450 (waipio), GKI 5.10.
# offset.* from this device's own boot_b image (kallsyms);
# task_struct geometry cross-checked against init_task static values in the image;
# cred refs read out of init_cred in the same image.
release = "5.10.198-android12-9-00016-g26d1d5093064-ab11282459"
schema_version = 1
kernel_major = 5
recommend_shizuku = 0
kernel_phys_load = 2818572288      # 0xA8000000
kernel_phys_offset = 2147483648    # DRAM base 0x80000000
route {{
  select_stack {{
    waiter_shift = -2
  }}
}}
fallback {{
  to = "none"
}}
kernelsnitch {{
  collisions = 4
  mm_struct_sz = 1280
}}
task_struct {{
  prio = 132
  normal_prio = 140
  sched_task_group = 784
  pi_lock = 2156
  pi_waiters = 2176
  pi_top_task = 2192
  pi_blocked_on = 2200
  pid = 1480
  tgid = 1484
  atomic_flags = 1424
  real_cred = 1912
  cred = 1920
  comm = 1936
  tasks = 1224
  seccomp = 2120
}}
cred {{
  copy_size = 168
  usage_offset = 0
  usage_value = 1
  caps_offset = 40
  caps_count = 5
  caps_value = -1
  ref_count = 3
  ref0_offset = 128
  ref0_image = {refs[0][2]}
  ref1_offset = 136
  ref1_image = {refs[1][2]}
  ref2_offset = 144
  ref2_image = {refs[2][2]}
  ref3_offset = null
  ref3_image = null
}}
offset {{
  init_task = 41467584
  init_cred = 41552608
  empty_zero_page = 43499520
  root_task_group = 43520064
  selinux_enforcing = 44239768
  selinux_blob_sizes = 36602488
  security_hook_heads = 36600808
  slide_nfulnl_logger = 41423776
  slide_loggers_0_1 = 41423576
  slide_boot_id = 44366773
}}
'''
p = r'<CVE_TOOLKIT>\5.10.198-android12-9-00016-g26d1d5093064-ab11282459.conf'
open(p,'w',encoding='utf-8').write(conf)
print('written', p)
