"""Sorts the optimal S-boxes of cost 4 (data/optimal_cost4.csv) into the 16 affine classes of optimal 4-bit
S-boxes, adds properties a designer compares them by, and rewrites data/optimal_cost4.csv with them.

  python classify_cost4.py                 # compiler: $CC, default "zig cc"

Checks first, and exits 1 if any fails: the 16 references in data/affine_classes4.csv are optimal and
pairwise inequivalent, and every optimal S-box in data/sboxes4.csv and every cost-4 class falls in exactly one.
Columns added, all the same for every member of a class:
  affine_class  G0..G15 (Leander and Poschmann's numbering, see data/affine_classes4.csv)
  quadratic     how many of the 15 nonzero components have degree 2 (the rest have degree 3)
  diff_branch   min over a != b of wt(a ^ b) + wt(S(a) ^ S(b))
  lin_branch    min over (u, v) != 0 with a nonzero Walsh coefficient of wt(u) + wt(v)
"""
import csv, os, shlex, subprocess, sys

wt = lambda v: bin(v).count('1')


def walsh(S, u, v):
    return sum((-1) ** (wt(u & x) + wt(v & S[x])) for x in range(16))


def optimal(S):
    du = max(sum(S[x] ^ S[x ^ d] == e for x in range(16)) for d in range(1, 16) for e in range(16))
    return sorted(S) == list(range(16)) and du == 4 and max(
        abs(walsh(S, u, v)) for u in range(16) for v in range(1, 16)) == 8


def degree(f):
    a = list(f)
    for i in range(4):
        for x in range(16):
            if x >> i & 1:
                a[x] ^= a[x ^ (1 << i)]
    return max((wt(x) for x in range(16) if a[x]), default=0)


def props(S):
    return {
        'quadratic': sum(degree([wt(v & S[x]) & 1 for x in range(16)]) == 2 for v in range(1, 16)),
        'diff_branch': min(wt(a ^ b) + wt(S[a] ^ S[b]) for a in range(16) for b in range(16) if a != b),
        'lin_branch': min(wt(u) + wt(v) for u in range(16) for v in range(16) if (u or v) and walsh(S, u, v)),
    }


hexs = lambda s: [int(c, 16) for c in s]
os.makedirs('build', exist_ok=True)
cc = shlex.split(os.environ.get('CC', 'zig cc'))
subprocess.run(cc + ['-O2', '-o', 'build/affine_class.exe', 'affine_class.c'], check=True)


def classify(sboxes):
    out = subprocess.run([os.path.abspath('build/affine_class.exe'), 'data/affine_classes4.csv'], check=True,
                         input='\n'.join(sboxes) + '\n', capture_output=True, text=True).stdout
    return dict(l.split(',') for l in out.split())


fail = 0
refs = list(csv.DictReader(open('data/affine_classes4.csv')))
got = classify([r['sbox'] for r in refs])
for r in refs:
    if not optimal(hexs(r['sbox'])) or got[r['sbox']] != r['class']:
        print('bad reference', r['class']); fail += 1
known = [r for r in csv.DictReader(open('data/sboxes4.csv')) if optimal(hexs(r['sbox']))]
got = classify([r['sbox'] for r in known])
for r in known:
    if got[r['sbox']].count('G') != 1:
        print('not in exactly one class:', r['name'], got[r['sbox']]); fail += 1
rows = list(csv.DictReader(open('data/optimal_cost4.csv')))
got = classify([r['sbox'] for r in rows])
for r in rows:
    if got[r['sbox']].count('G') != 1:
        print('not in exactly one class:', r['sbox'], got[r['sbox']]); fail += 1
    r.update(affine_class=got[r['sbox']], **props(hexs(r['sbox'])))
if fail:
    sys.exit(1)

rows.sort(key=lambda r: (int(r['affine_class'][1:]), r['sbox']))
with open('data/optimal_cost4.csv', 'w', newline='\n') as f:
    w = csv.DictWriter(f, ['sbox', 'class_size', 'affine_class', 'quadratic', 'diff_branch', 'lin_branch'])
    w.writeheader()
    w.writerows(rows)
per = {}
for r in rows:
    per.setdefault(r['affine_class'], []).append(r)
for g in sorted(per, key=lambda g: int(g[1:])):
    p = per[g]
    print(f"{g}: {len(p)} classes, {sum(int(r['class_size']) for r in p)} S-boxes; quadratic {sorted({r['quadratic'] for r in p})}, "
          f"diff_branch {sorted({r['diff_branch'] for r in p})}, lin_branch {sorted({r['lin_branch'] for r in p})}")
print(f'all checks pass: 16 references, {len(known)} listed optimal S-boxes and {len(rows)} cost-4 classes each in one affine class')
