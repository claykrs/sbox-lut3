"""Checks data/optimal_cost4.csv (from enum_cost4.c) against everything else in the repo. Exit code 0 = all pass.

1. Each listed class representative is optimal (bijection, differential uniformity 4, linearity 8), and the
   classes are disjoint with the stated sizes.
2. Each representative has a 4-instruction circuit, found again by the SAT solver in lut3.py.
3. Of the optimal S-boxes in data/sboxes4.csv, exactly those whose proved minimum is 4 fall in a listed class.
"""
import csv, itertools, json, sys
import lut3

PERMS = list(itertools.permutations(range(4)))


def permbits(v, p):
    return sum(((v >> i) & 1) << p[i] for i in range(4))


def orbit(S):
    """Every S-box reached by permuting or negating inputs and outputs: all have the same cost."""
    out = set()
    for pi in PERMS:
        for a in range(16):
            T = [S[permbits(x, pi) ^ a] for x in range(16)]
            for po in PERMS:
                U = [permbits(t, po) for t in T]
                for b in range(16):
                    out.add(tuple(u ^ b for u in U))
    return out


def optimal(S):
    if sorted(S) != list(range(16)):
        return False
    du = max(sum(S[x] ^ S[x ^ d] == e for x in range(16)) for d in range(1, 16) for e in range(16))
    lin = max(abs(sum((-1) ** (bin(a & x).count('1') + bin(b & S[x]).count('1')) for x in range(16)))
              for a in range(16) for b in range(1, 16))
    return du == 4 and lin == 8


def pack(S):
    """The order enum_cost4.c picks representatives by: digit x at bits 4x."""
    return sum(v << (4 * x) for x, v in enumerate(S))


def hexs(s):
    return [int(c, 16) for c in s]


fail = 0
rows = list(csv.DictReader(open('data/optimal_cost4.csv')))
union = set()
for r in rows:
    S = hexs(r['sbox'])
    o = orbit(S)
    if not optimal(S) or len(o) != int(r['class_size']) or union & o or min(o, key=pack) != tuple(S):
        print('bad class', r['sbox']); fail += 1
    union |= o
    c = lut3.solve(4, lut3.columns(S, 4, 4), 4)
    if not c:
        print('no 4-instruction circuit', r['sbox']); fail += 1
print(f'{len(rows)} classes, {len(union)} S-boxes, each with a 4-instruction circuit')

mins = {json.loads(l)['name']: json.loads(l)['min'] for l in open('data/circuits4.jsonl')}
n_opt = n4 = 0
for r in csv.DictReader(open('data/sboxes4.csv')):
    S = hexs(r['sbox'])
    if not optimal(S):
        continue
    n_opt += 1
    n4 += mins[r['name']] == 4
    if (tuple(S) in union) != (mins[r['name']] == 4):
        print('disagrees with SAT minimum', r['name'], mins[r['name']]); fail += 1
print(f'{n_opt} optimal S-boxes in the list, {n4} of cost 4, all consistent' if not fail else f'{fail} failures')
sys.exit(1 if fail else 0)
