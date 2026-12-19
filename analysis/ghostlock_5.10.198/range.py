import sys
PATH = r'<CVE_TOOLKIT>\dis_full.txt'
lo = int(sys.argv[1], 0)
hi = int(sys.argv[2], 0)
for line in open(PATH, encoding='utf-8'):
    if len(line) < 9:
        continue
    try:
        a = int(line[:8], 16)
    except ValueError:
        continue
    if lo <= a <= hi:
        print(line.rstrip())