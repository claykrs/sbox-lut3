"""Prove that one S-box has no circuit with k instructions, split into independent cubes.

  python prove_sbox.py <sbox> --k 8 --name ascon [--sym] [--workers 8] [--timeout 7200]

Every circuit picks exactly one input triple for gate 0 and one for gate 1 (an exactly-one constraint in the
CNF), so fixing that pair gives cubes that cover every case. If every cube has a checked DRUP refutation,
no k-instruction circuit exists. Results go to data/cubes/<name>_k<k>[_sym].jsonl (resumable).
--sym adds the symmetry-breaking clauses (much faster); the result then also relies on their validity,
argued in lut3.build and tested by test_encoding.py.
"""
import argparse, json, os
from multiprocessing import Pool
from pysat.formula import IDPool
import lut3
from checker import refute


def cubes(n, targets, k, sym):
    """CNF for 'k gates compute targets' and its cubes, as (base_clauses, [(i, j, [unit literals])])."""
    pool = IDPool()
    base, _ = lut3.build(n, targets, k, pool=pool, sym=sym)
    t0 = [t for t in pool.obj2id if t[0] == 's' and t[1] == 0]
    t1 = [t for t in pool.obj2id if t[0] == 's' and t[1] == 1] or [None]  # k = 1 has no gate 1
    return base, [(i, j, [pool.id(x)] + ([pool.id(y)] if y else [])) for i, x in enumerate(t0) for j, y in enumerate(t1)]


def run_cube(args):
    base, units, cid, timeout = args
    return {'cube': cid, **refute(base + [[u] for u in units], os.path.join('proofs', cid), timeout)}


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('sbox', help='comma-separated hex entries, or one hex digit per entry for 4-bit')
    ap.add_argument('--k', type=int, required=True, help='instruction count to refute')
    ap.add_argument('--name', required=True)
    ap.add_argument('--sym', action='store_true')
    ap.add_argument('--workers', type=int, default=os.cpu_count())
    ap.add_argument('--timeout', type=float, default=7200)
    a = ap.parse_args()
    sb = [int(x, 16) for x in (a.sbox.split(',') if ',' in a.sbox else a.sbox)]
    n = (len(sb) - 1).bit_length()
    base, cs = cubes(n, lut3.columns(sb, n, n), a.k, a.sym)
    tag = f"{a.name}_k{a.k}{'_sym' if a.sym else ''}"
    os.makedirs('data/cubes', exist_ok=True)
    out = f'data/cubes/{tag}.jsonl'
    done = {json.loads(l)['cube'] for l in open(out)} if os.path.exists(out) else set()
    jobs = [(base, u, f'{tag}/cube_{i}_{j}', a.timeout) for i, j, u in cs]
    jobs = [j for j in jobs if j[2] not in done]
    print(f'{tag}: {len(cs)} cubes, {len(jobs)} to do', flush=True)
    with Pool(a.workers, maxtasksperchild=50) as p, open(out, 'a') as f:
        for r in p.imap_unordered(run_cube, jobs):
            f.write(json.dumps(r) + '\n')
            f.flush()
            print(json.dumps(r), flush=True)
    ok = {json.loads(l)['cube'] for l in open(out) if json.loads(l)['verified']}
    print(f'{len(ok)}/{len(cs)} cubes refuted and checked' + (': no circuit exists' if len(ok) == len(cs) else ''), flush=True)
    raise SystemExit(0 if len(ok) == len(cs) else 1)
