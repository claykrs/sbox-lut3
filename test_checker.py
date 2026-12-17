"""Self-test for rupcheck: a valid proof passes; a proof that deletes a clause it later needs, and a proof
with lemmas removed, are both rejected.

  python test_checker.py
"""
import os, random, subprocess, sys, tempfile
from pysat.formula import CNF
from pysat.solvers import Solver
import lut3
from checker import CHECKER


def check(cnf, proof):
    with tempfile.TemporaryDirectory() as d:
        c, p = os.path.join(d, 'f.cnf'), os.path.join(d, 'f.drat')
        CNF(from_clauses=cnf).to_file(c)
        open(p, 'w').write('\n'.join(proof) + '\n')
        return subprocess.run([CHECKER, c, p], capture_output=True, text=True).returncode == 0


xor2 = [[1, 2], [1, -2], [-1, 2], [-1, -2]]
cases = [('valid tiny proof', check(xor2, ['1 0', '0']), True),
         ('uses a clause it deleted (deletions must be applied)', check(xor2, ['d 1 2 0', '1 0', '0']), False)]
T = lut3.columns([0xc, 5, 6, 0xb, 9, 0, 0xa, 0xd, 3, 0xe, 0xf, 8, 4, 7, 1, 2], 4, 4)  # PRESENT needs 7
cl, _ = lut3.build(4, T, 6, sym=False)
with Solver(name='cadical195', bootstrap_with=cl, with_proof=True) as s:
    assert s.solve() is False
    proof = s.get_proof()
cases.append(('real CaDiCaL proof (PRESENT, 6 gates)', check(cl, proof), True))
random.seed(3)
lemmas = [i for i, l in enumerate(proof) if not l.startswith('d') and len(l.split()) > 2]
drop = set(random.sample(lemmas, 40))
cases.append(('same proof with 40 lemmas removed', check(cl, [l for i, l in enumerate(proof) if i not in drop]), False))
bad = 0
for name, got, want in cases:
    print(('ok  ' if got == want else 'FAIL'), name, '-> accepted' if got else '-> rejected')
    bad += got != want
sys.exit(1 if bad else 0)
