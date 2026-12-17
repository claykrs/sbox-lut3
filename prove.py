"""Certify lower bounds: for each S-box whose minimum is k, show that no (k-1)-gate circuit exists.
Builds the CNF WITHOUT symmetry breaking (so the certificate needs no symmetry argument; --sym keeps it), solves with
CaDiCaL writing a DRAT proof, and checks the proof with our own checker rupcheck.

  python prove.py data/min4.jsonl  [--timeout 3600] [--workers 8]
Writes proofs/<name>_k<k-1>.{cnf,drat} and appends verdicts to data/proofs4.jsonl.
"""
import argparse, json, os, subprocess, threading, time
from multiprocessing import Pool
from pysat.formula import CNF
from pysat.solvers import Solver
import lut3

CHECK = os.path.abspath('rupcheck/target/release/rupcheck.exe')


def certify(args):
    r, timeout, sym = args
    k = r['min'] - 1
    T = lut3.columns([int(c, 16) for c in r['lut']], 4, 4)
    trivial = len({f for f in T if f not in lut3.evaluate({'n': 4, 'gates': []})})
    base = f"proofs/{r['name']}_k{k}{'_sym' if sym else ''}"
    if r['min'] <= trivial:
        return {'name': r['name'], 'min': r['min'], 'method': 'counting', 'verified': True}
    cl, _ = lut3.build(4, T, k, sym=sym)
    CNF(from_clauses=cl).to_file(base + '.cnf')
    t0 = time.time()
    with Solver(name='cadical195', bootstrap_with=cl, with_proof=True) as s:
        timer = threading.Timer(timeout, s.interrupt)
        timer.start()
        res = s.solve_limited(expect_interrupt=True)
        timer.cancel()
        if res is not False:
            return {'name': r['name'], 'min': r['min'], 'method': 'sat', 'verified': False,
                    'solver': 'TIMEOUT' if res is None else 'SAT?!'}
        with open(base + '.drat', 'w') as f:
            f.write('\n'.join(s.get_proof()) + '\n')
    st = time.time() - t0
    out = subprocess.run([CHECK, base + '.cnf', base + '.drat'], capture_output=True, text=True)
    mb = os.path.getsize(base + '.drat') / 1e6
    if out.returncode == 0:
        os.remove(base + '.drat')  # shortcut: reproducible from the cnf; keep it if an outside checker needs the file
    return {'name': r['name'], 'min': r['min'], 'method': 'sat+drup+sym' if sym else 'sat+drup', 'verified': out.returncode == 0,
            'solve_s': round(st, 1), 'check': out.stdout.strip(), 'proof_mb': round(mb, 2)}


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('src')
    ap.add_argument('--timeout', type=float, default=3600)
    ap.add_argument('--workers', type=int, default=8)
    ap.add_argument('--sym', action='store_true', help='keep symmetry breaking (faster; relies on its validity, see planted.py)')
    a = ap.parse_args()
    os.makedirs('proofs', exist_ok=True)
    out = 'data/proofs4.jsonl'
    done = {json.loads(l)['name'] for l in open(out)} if os.path.exists(out) else set()
    rows = [json.loads(l) for l in open(a.src)]
    rows = [r for r in rows if r['proved'] and r['name'] not in done]
    with Pool(a.workers) as p, open(out, 'a') as f:
        for res in p.imap_unordered(certify, [(r, a.timeout, a.sym) for r in rows]):
            f.write(json.dumps(res) + '\n')
            f.flush()
            print(json.dumps(res), flush=True)
