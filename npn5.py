"""Exact LUT3 cost of every n-input Boolean function, one representative per NPN class (n = 5: 616,126 classes).

  python npn5.py [--n 5] [--workers 4] [--limit N]

Representatives: data/npn{n}_reps.txt from npn_classes.c (the smallest truth table of each class). Permuting
and negating inputs and negating the output are free for a LUT3, so every member of a class costs the same,
except where the function is a bare input: the representative of the literal class is a negated input
(cost 1) while the plain input costs 0. A constant costs 1 (one gate with a constant table).

Per class: lut3.minimize finds the smallest k (search with symmetry breaking); the circuit passes lut3.check;
then k-1 is refuted with no symmetry breaking and a DRUP proof checked by rupcheck ("sat+drup"), unless the
counting bound already gives k ("counting"). Proof files are deleted once checked (both are reproducible).
No per-call timeout: pysat's CaDiCaL ignores interrupts, and single 5-input functions are small.
Appends one row per class to data/npn{n}.jsonl; a rerun skips classes already verified.
"""
import argparse, json, os, time
from multiprocessing import Pool
import lut3
from checker import refute


def one(args):
    n, tt = args
    t0 = time.time()
    f = int(tt, 16)
    c, lb = lut3.minimize(n, [f], kmax=20, log=open(os.devnull, 'w'))
    assert c and lut3.check(c, [f]), tt
    k = len(c['gates'])
    row = {'tt': tt, 'min': k, 'circuit': c}
    if k <= lut3.trivial_bound(n, [f]):
        row.update(method='counting', verified=True)
    else:
        cl, _ = lut3.build(n, [f], k - 1, sym=False)
        path = f'proofs/npn{n}/{tt}_k{k - 1}'
        for attempt in range(5):  # pysat's proof temp file sometimes fails to open ("Cannot create proof file pointer")
            try:
                r = refute(cl, path, 1e6)  # no real timeout (see docstring)
                break
            except Exception as e:
                r = {'verified': False, 'solver': f'ERROR {e}'}
                time.sleep(2)
        for ext in ('.cnf', '.drat'):
            if r['verified'] and os.path.exists(path + ext):
                os.remove(path + ext)
        row.update(method='sat+drup', **r)
    row['secs'] = round(time.time() - t0, 2)
    return row


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('--n', type=int, default=5)
    ap.add_argument('--workers', type=int, default=4)
    ap.add_argument('--limit', type=int, help='only the first N unfinished classes')
    a = ap.parse_args()
    out = f'data/npn{a.n}.jsonl'
    reps = open(f'data/npn{a.n}_reps.txt').read().split()
    done = set()
    if os.path.exists(out):
        for line in open(out):
            r = json.loads(line)
            if r['verified']:
                done.add(r['tt'])
    todo = [t for t in reps if t not in done][:a.limit]
    print(f'=== {time.ctime()}: {len(done)}/{len(reps)} done, {len(todo)} to do', flush=True)
    # pysat leaks a C FILE* per proof and the C runtime allows ~512, so workers are replaced every 200 classes (50 tasks of chunksize 4)
    with Pool(a.workers, maxtasksperchild=50) as p, open(out, 'a', newline='\n') as f:
        for i, r in enumerate(p.imap_unordered(one, [(a.n, t) for t in todo], chunksize=4), 1):
            f.write(json.dumps(r) + '\n')
            f.flush()
            if not r['verified'] or i % 1000 == 0:
                print(i, json.dumps({k: v for k, v in r.items() if k != 'circuit'}), flush=True)
    print(f'=== finished {time.ctime()}', flush=True)
