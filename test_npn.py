"""Checks the NPN representative files from npn_classes.c: class counts (OEIS A000370) and, for n = 3 by brute
force, that the classes partition all functions and each representative is the smallest of its class.

  python test_npn.py
"""
from itertools import permutations


def orbit(f, n):
    R = 1 << n
    res = set()
    for p in permutations(range(n)):
        for neg in range(R):
            g = 0
            for x in range(R):
                y = sum(((x >> i) & 1) << p[i] for i in range(n)) ^ neg
                g |= ((f >> y) & 1) << x
            res |= {g, g ^ ((1 << R) - 1)}
    return res


def reps(n):
    return [int(t, 16) for t in open(f'data/npn{n}_reps.txt').read().split()]


assert len(reps(3)) == 14 and len(reps(4)) == 222 and len(reps(5)) == 616126
r3 = reps(3)
covered = set()
for f in r3:
    o = orbit(f, 3)
    assert min(o) == f and not (o & covered)
    covered |= o
assert covered == set(range(256))
print('ok')
