"""Certify the 4-bit lower bounds left unproved in data/proofs4.jsonl, cube by cube (low memory: each cube's
DRUP proof is small). Uses symmetry breaking, so verified rows get method 'sat+drup+sym' (shown as proved*).

  python prove4cubes.py [--workers 4] [--timeout 3600]
Resumable: finished cubes go to data/proofs4_cubes.jsonl; a fully refuted S-box is appended to data/proofs4.jsonl.
"""
import argparse, json, os
from collections import defaultdict
from multiprocessing import Pool
from pysat.formula import IDPool
import lut3
from cubeprove import cube

if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('--workers', type=int, default=4)
    ap.add_argument('--timeout', type=float, default=3600)
    a = ap.parse_args()
    proved = {json.loads(l)['name'] for l in open('data/proofs4.jsonl') if json.loads(l)['verified']}
    CUBES = 'data/proofs4_cubes.jsonl'
    done = {json.loads(l)['cube']: json.loads(l) for l in open(CUBES)} if os.path.exists(CUBES) else {}
    rows = sorted((json.loads(l) for l in open('data/min4.jsonl')), key=lambda r: r['min'])  # easy ones first
    jobs, owner, need = [], {}, defaultdict(int)
    for r in rows:
        if r['name'] in proved:
            continue
        T = lut3.columns([int(c, 16) for c in r['lut']], 4, 4)
        pool = IDPool()
        base, _ = lut3.build(4, T, r['min'] - 1, pool=pool, sym=True)
        os.makedirs(f"proofs/c4/{r['name']}", exist_ok=True)
        t0s = [t for t in pool.obj2id if t[0] == 's' and t[1] == 0]
        t1s = [t for t in pool.obj2id if t[0] == 's' and t[1] == 1] or [None]  # k=1 has no gate 1
        for i, x in enumerate(t0s):
            for j, y in enumerate(t1s):
                path = f"proofs/c4/{r['name']}/cube_{i}_{j}"
                owner[path] = r
                need[r['name']] += 1
                if path not in done:
                    jobs.append((base, [pool.id(x)] + ([pool.id(y)] if y else []), path, a.timeout))
    print(f'{len(need)} S-boxes, {len(jobs)} cubes to do', flush=True)

    def finish(name):
        rs = [c for p, c in done.items() if owner.get(p, {}).get('name') == name]
        if len(rs) == need[name] and all(c['verified'] for c in rs):
            r = next(o for o in owner.values() if o['name'] == name)
            with open('data/proofs4.jsonl', 'a') as f:
                f.write(json.dumps({'name': name, 'min': r['min'], 'method': 'sat+drup+sym', 'verified': True,
                                    'cubes': len(rs), 'solve_s': round(sum(c['solve_s'] for c in rs), 1)}) + '\n')
            print(f'PROVED* {name} min {r["min"]}', flush=True)

    for name in list(need):  # cubes finished in an earlier run
        finish(name)
    with Pool(a.workers, maxtasksperchild=50) as p, open(CUBES, 'a') as f:
        for c in p.imap(cube, jobs, chunksize=1):  # imap keeps S-box order, so each finishes before the next starts
            f.write(json.dumps(c) + '\n')
            f.flush()
            done[c['cube']] = c
            if not c['verified']:
                print('NOT REFUTED', json.dumps(c), flush=True)
            name = owner[c['cube']]['name']
            if sum(1 for p_ in done if owner.get(p_, {}).get('name') == name) == need[name]:
                finish(name)
