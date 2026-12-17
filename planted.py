"""Soundness check for UNSAT claims: build random k-gate circuits, take 4 of their nodes as outputs,
and require lut3.solve(.., k) to be SAT (with and without symmetry breaking). An UNSAT here = encoding bug.

  python planted.py [--trials 60] [--k 5 6 7]
"""
import argparse, random, sys
from pysat.solvers import Solver
import lut3

ap = argparse.ArgumentParser()
ap.add_argument('--trials', type=int, default=60)
ap.add_argument('--k', type=int, nargs='+', default=[5, 6, 7])
ap.add_argument('--seed', type=int, default=1)
a = ap.parse_args()
rng = random.Random(a.seed)
bad = 0
for k in a.k:
    for trial in range(a.trials):
        gates = [[*sorted(rng.sample(range(4 + i), 3)), rng.randrange(256)] for i in range(k)]
        v = lut3.evaluate({'n': 4, 'gates': gates})
        outs = rng.sample(range(4 + k), 4)  # may repeat functions or pick inputs: both are legal targets
        T = [v[g] for g in outs]
        for sym in (True, False):
            cl, decode = lut3.build(4, T, k, sym=sym)
            with Solver(name='cadical195', bootstrap_with=cl) as s:
                if s.solve():
                    assert lut3.check(decode(s.get_model()), T)
                else:
                    bad += 1
                    print('UNSAT on a planted circuit:', k, sym, gates, outs, flush=True)
    print(f'k={k}: {a.trials} planted circuits, {bad} failures so far', flush=True)
sys.exit(1 if bad else 0)
