# -*- coding: utf-8 -*-
"""Package base.apk + classes.dex + native payloads into an installable APK.

usage: python mkapk.py base.apk classes.dex out.apk [payload_dir]

payload_dir defaults to ../prebuilt/payload_5.10.226 and must contain:
  lspriv_test      third-party LSPrivilege liblsprivilege.so (see ../prebuilt/README.md)
  libhookfd.so     built from rootkit/libhookfd.c
  profile.bin      matching kernel profile (5.10.226 or 5.10.198)
"""
import sys, zipfile, os

def main():
    if len(sys.argv) < 4:
        print(__doc__)
        return 2
    base, dex, out = sys.argv[1], sys.argv[2], sys.argv[3]
    here = os.path.dirname(os.path.abspath(__file__))
    payload_dir = sys.argv[4] if len(sys.argv) > 4 else os.path.normpath(
        os.path.join(here, '..', 'prebuilt', 'payload_5.10.226'))
    libs = [
        ('lib/arm64-v8a/liblspriv.so', 'lspriv_test'),
        ('lib/arm64-v8a/libhookfd.so', 'libhookfd.so'),
        ('lib/arm64-v8a/libprofile.so', 'profile.bin'),
    ]
    missing = [f for _, f in libs if not os.path.isfile(os.path.join(payload_dir, f))]
    if missing:
        print('[x] missing payload file(s) in %s: %s' % (payload_dir, ', '.join(missing)))
        print('    Put LSPrivilege liblsprivilege.so (renamed lspriv_test, MD5 bcef5ced145698cbd660f7e4b13bb36a),')
        print('    libhookfd.so and profile.bin there; see ../prebuilt/README.md')
        return 1
    if os.path.exists(out):
        os.remove(out)
    zin = zipfile.ZipFile(base)
    zout = zipfile.ZipFile(out, 'w', zipfile.ZIP_DEFLATED)
    for item in zin.infolist():
        data = zin.read(item.filename)
        zout.writestr(item, data)
    zin.close()
    zout.write(dex, 'classes.dex', zipfile.ZIP_DEFLATED)
    for name, fn in libs:
        zout.write(os.path.join(payload_dir, fn), name, zipfile.ZIP_DEFLATED)
    zout.close()
    print('mkapk ok ->', out, os.path.getsize(out), 'bytes')

if __name__ == '__main__':
    sys.exit(main())