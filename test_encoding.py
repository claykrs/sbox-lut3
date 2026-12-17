"""Soundness test for every "impossible" claim: build random k-gate circuits, take 4 of their nodes as
outputs, and require the k-gate CNF to be satisfiable, with and without symmetry breaking. Any UNSAT here
would mean the encoding wrongly rules out real circuits. Each is also tried with a depth bound equal to the
planted circuit's own depth (with symmetry breaking only if every planted gate is used). Exit code 0 = no failures.

  python test_encoding.py [--trials 60] [--k 5 6 7]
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
        D = max(1, lut3.depth({'n': 4, 'gates': gates, 'outputs': outs}))
        for sym in (True, False):
            # With a depth bound, the planted circuit's own depth must be allowed. Symmetry breaking asks every
            # gate to be used, which a minimum circuit satisfies; without a depth bound an unused gate can be
            # fed to a later one, but under a bound it may not, so that case is only tried on circuits whose
            # gates are all used.
            used = set(outs) | {a for g in gates for a in g[:3]}
            for depth in (None, D) if not sym or all(4 + i in used for i in range(k)) else (None,):
                cl, decode = lut3.build(4, T, k, sym=sym, depth=depth)
                with Solver(name='cadical195', bootstrap_with=cl) as s:
                    if s.solve():
                        c = decode(s.get_model())
                        assert lut3.check(c, T) and (depth is None or lut3.depth(c) <= depth)
                    else:
                        bad += 1
                        print('UNSAT on a planted circuit:', k, sym, depth, gates, outs, flush=True)
    print(f'k={k}: {a.trials} planted circuits, {bad} failures so far', flush=True)
sys.exit(1 if bad else 0)
