"""Certify the 4-bit minima that prove.py could not (the hard 8-instruction ones), cube by cube, with
symmetry breaking. Each cube's proof is small, so memory stays low. Certified rows get method
"sat+drup+sym" (marked proved* in the README).

  python prove_cubes.py [--workers 4] [--timeout 3600]

Resumable: finished cubes go to data/cubes/sbox4.jsonl; a fully refuted S-box is appended to data/proofs4.jsonl.
"""
import argparse, json, os
from multiprocessing import Pool
import lut3
from prove_sbox import cubes, run_cube

CUBES, PROOFS = 'data/cubes/sbox4.jsonl', 'data/proofs4.jsonl'

if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('--workers', type=int, default=4)
    ap.add_argument('--timeout', type=float, default=3600)
    a = ap.parse_args()
    proved = {json.loads(l)['name'] for l in open(PROOFS) if json.loads(l)['verified']} if os.path.exists(PROOFS) else set()
    os.makedirs('data/cubes', exist_ok=True)
    done = {json.loads(l)['cube']: json.loads(l) for l in open(CUBES)} if os.path.exists(CUBES) else {}
    rows = sorted((json.loads(l) for l in open('data/circuits4.jsonl')), key=lambda r: r['min'])  # easy ones first
    jobs, owner, need = [], {}, {}
    for r in rows:
        if r['name'] in proved or not r['min']:
            continue
        base, cs = cubes(4, lut3.columns([int(c, 16) for c in r['sbox']], 4, 4), r['min'] - 1, sym=True)
        need[r['name']] = len(cs)
        for i, j, u in cs:
            cid = f"sbox4/{r['name']}/cube_{i}_{j}"
            owner[cid] = r
            if cid not in done:
                jobs.append((base, u, cid, a.timeout))
    print(f'{len(need)} S-boxes, {len(jobs)} cubes to do', flush=True)

    def finish(name):
        rs = [c for cid, c in done.items() if owner.get(cid, {}).get('name') == name]
        if len(rs) == need[name] and all(c['verified'] for c in rs):
            r = next(o for o in owner.values() if o['name'] == name)
            with open(PROOFS, 'a') as f:
                f.write(json.dumps({'name': name, 'min': r['min'], 'method': 'sat+drup+sym', 'verified': True,
                                    'cubes': len(rs), 'solve_s': round(sum(c['solve_s'] for c in rs), 1)}) + '\n')
            print(f'PROVED* {name}: minimum {r["min"]}', flush=True)

    for name in need:  # S-boxes whose cubes all finished in an earlier run
        finish(name)
    with Pool(a.workers, maxtasksperchild=50) as p, open(CUBES, 'a') as f:
        for c in p.imap(run_cube, jobs, chunksize=1):  # imap keeps S-box order, so each finishes before the next starts
            f.write(json.dumps(c) + '\n')
            f.flush()
            done[c['cube']] = c
            if not c['verified']:
                print('NOT REFUTED', json.dumps(c), flush=True)
            name = owner[c['cube']]['name']
            if sum(1 for cid in done if owner.get(cid, {}).get('name') == name) == need[name]:
                finish(name)
