"""Certify "no k-gate circuit" for a large instance by splitting it into cubes on the input triples of gates 0 and 1.
Every circuit picks exactly one triple per gate (an exactly-one constraint in the CNF), so the cubes cover all cases:
if every cube CNF (base CNF + two unit clauses) has a checked DRUP refutation, the base CNF is unsatisfiable.

  python cubeprove.py data/ascon_min.json --k 8 [--sym] [--workers 8] [--timeout 7200]
Writes proofs/<tag>/cube_<a>_<b>.{cnf,drat} and data/<tag>_cubes.jsonl (resumable).
--sym keeps lut3's symmetry-breaking clauses (much faster; then the result also relies on their validity,
which is argued in lut3.build and tested by planted.py).
"""
import argparse, json, os, subprocess, threading, time
from multiprocessing import Pool
from pysat.formula import CNF, IDPool
from pysat.solvers import Solver
import lut3

CHECK = os.path.abspath('rupcheck/target/release/rupcheck.exe')


def cube(args):
    base, units, path, timeout = args
    cl = base + [[u] for u in units]
    CNF(from_clauses=cl).to_file(path + '.cnf')
    t0 = time.time()
    with Solver(name='cadical195', bootstrap_with=cl, with_proof=True) as s:
        timer = threading.Timer(timeout, s.interrupt)
        timer.start()
        res = s.solve_limited(expect_interrupt=True)
        timer.cancel()
        if res is not False:
            return {'cube': path, 'verified': False, 'solver': 'TIMEOUT' if res is None else 'SAT'}
        with open(path + '.drat', 'w') as f:
            f.write('\n'.join(s.get_proof()) + '\n')
    st = time.time() - t0
    out = subprocess.run([CHECK, path + '.cnf', path + '.drat'], capture_output=True, text=True)
    mb = os.path.getsize(path + '.drat') / 1e6
    if out.returncode == 0:
        os.remove(path + '.drat')  # shortcut: proofs are reproducible from the cnf; keep them if someone wants to re-check
    return {'cube': path, 'verified': out.returncode == 0, 'solve_s': round(st, 1), 'proof_mb': round(mb, 1),
            'check': out.stdout.strip()[:200]}


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('src', help='json with "sbox" (comma hex list) as in data/ascon_min.json')
    ap.add_argument('--k', type=int, required=True)
    ap.add_argument('--sym', action='store_true')
    ap.add_argument('--workers', type=int, default=8)
    ap.add_argument('--timeout', type=float, default=7200)
    a = ap.parse_args()
    sb = [int(x, 16) for x in json.load(open(a.src))['sbox'].split(',')]
    n = (len(sb) - 1).bit_length()
    T = lut3.columns(sb, n, n)
    pool = IDPool()
    base, _ = lut3.build(n, T, a.k, pool=pool, sym=a.sym)
    tag = f"{os.path.splitext(os.path.basename(a.src))[0]}_k{a.k}{'_sym' if a.sym else ''}"
    os.makedirs(f'proofs/{tag}', exist_ok=True)
    out = f'data/{tag}_cubes.jsonl'
    done = {json.loads(l)['cube'] for l in open(out)} if os.path.exists(out) else set()
    t0s = [t for t in pool.obj2id if t[0] == 's' and t[1] == 0]
    t1s = [t for t in pool.obj2id if t[0] == 's' and t[1] == 1]
    jobs = [(base, [pool.id(x), pool.id(y)], f'proofs/{tag}/cube_{i}_{j}', a.timeout)
            for i, x in enumerate(t0s) for j, y in enumerate(t1s)]
    print(f'{tag}: {len(jobs)} cubes, {len(jobs) - len(done & {j[2] for j in jobs})} to do', flush=True)
    jobs = [j for j in jobs if j[2] not in done]
    with Pool(a.workers, maxtasksperchild=50) as p, open(out, 'a') as f:
        for r in p.imap_unordered(cube, jobs):
            f.write(json.dumps(r) + '\n')
            f.flush()
            print(json.dumps(r), flush=True)
    rs = [json.loads(l) for l in open(out)]
    ok = sum(r['verified'] for r in rs)
    print(f'{ok}/{len(t0s) * len(t1s)} cubes refuted and checked', flush=True)
