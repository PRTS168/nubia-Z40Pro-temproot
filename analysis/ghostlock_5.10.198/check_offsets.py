import struct, gzip, io, sys, json

img_path = r'./boot_b_current.img'
data = open(img_path, 'rb').read()
print('file size', len(data))
assert data[:8] == b'ANDROID!'
kernel_size, = struct.unpack_from('<I', data, 8)
page_size, = struct.unpack_from('<I', data, 36)
header_version, = struct.unpack_from('<I', data, 40)
print('kernel_size', kernel_size, 'page_size', page_size, 'header_ver', header_version)
off = page_size if header_version < 3 else 4096
kern = data[off:off+kernel_size]
print('kern head', kern[:4].hex())

if kern[:2] == b'\x1f\x8b':
    kern = gzip.decompress(kern)
    print('gunzipped', len(kern))
elif kern[:4] == b'\x02\x21\x4c\x18':
    print('LZ4 legacy - need lz4')
elif kern[:4] == b'\x04\x22\x4d\x18':
    print('LZ4 frame - need lz4')

open(r'<CVE_TOOLKIT>\Image.bin','wb').write(kern)

if kern[0x38:0x3c] == b'ARM\x64':
    sz, = struct.unpack_from('<Q', kern, 0x10)
    print('arm64 image declared size', hex(sz))

init_task = 41467584
init_cred = 41552608
root_task_group = 43520064
base = 18446743798965862400

def u64(o):
    return struct.unpack_from('<Q', kern, o)[0]
def u32(o):
    return struct.unpack_from('<I', kern, o)[0]
def s32(o):
    return struct.unpack_from('<i', kern, o)[0]

checks = {
 'real_cred': (0x778, 'ptr', init_cred),
 'cred': (0x780, 'ptr', init_cred),
 'pi_lock(raw)': (0x86c, 'u32', None),
 'pi_waiters': (0x880, 'selfptr', 0x880),
 'pi_top_task': (0x890, 'ptr', None),
 'pi_blocked_on': (0x898, 'ptr', None),
 'pid': (0x5c8, 'u32', 0),
 'tgid': (0x5cc, 'u32', 0),
 'atomic_flags': (0x590, 'u32', 0),
 'prio': (0x84, 's32', 120),
 'normal_prio': (0x8c, 's32', 120),
 'sched_task_group': (0x310, 'ptr', root_task_group),
 'tasks.next': (0x4c8, 'selfptr', 0x4c8),
 'seccomp.mode': (0x848, 'u32', 0),
 'comm': (0x790, 'str', b'swapper/0'),
}
print('--- init_task field check (offsets from Sony 5.10.236 profile) ---')
for name,(o,kind,expect) in checks.items():
    if kind == 'ptr':
        v = u64(init_task+o)
        exp = None if expect is None else (base + expect)
        print(f'{name:18s} @0x{o:x}: {v:#x}  expect {exp if exp is None else hex(exp)}  {"OK" if exp is None or v==exp else "MISMATCH"}')
    elif kind == 'selfptr':
        v = u64(init_task+o)
        print(f'{name:18s} @0x{o:x}: {v:#x}  expect {init_task+o:#x}  {"OK" if v==init_task+o else "MISMATCH"}')
    elif kind == 'u32':
        v = u32(init_task+o)
        print(f'{name:18s} @0x{o:x}: {v:#x}  expect {expect}  {"OK" if expect is None or v==expect else "MISMATCH"}')
    elif kind == 's32':
        v = s32(init_task+o)
        print(f'{name:18s} @0x{o:x}: {v}  expect {expect}  {"OK" if v==expect else "MISMATCH"}')
    elif kind == 'str':
        v = kern[init_task+o:init_task+o+16]
        print(f'{name:18s} @0x{o:x}: {v!r}  expect {expect!r}  {"OK" if v.startswith(expect) else "MISMATCH"}')

print('--- init_cred refs ---')
for name,o in [('user',128),('user_ns',136),('group_info',144),('security',152)]:
    print(name, hex(u64(init_cred+o)))
print('cred usage', u32(init_cred), 'caps0', hex(u64(init_cred+40)))
print('init_cred vaddr', hex(base+init_cred))
print('init_task vaddr', hex(base+init_task))
