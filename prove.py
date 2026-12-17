"""Certify each 4-bit minimum with no extra assumption: for an S-box with minimum k, show that no
(k-1)-instruction circuit exists. The CNF has no symmetry breaking, CaDiCaL writes a DRUP proof, and our
own checker (rupcheck) verifies it. Fast for small minima; the 8-instruction cases need prove_cubes.py.

  python prove.py [--workers 8] [--timeout 3600]

Appends to data/proofs4.jsonl (method "counting" or "sat+drup"); writes proof files under proofs/.
"""
import argparse, json, os
from multiprocessing import Pool
import lut3
from checker import refute

OUT = 'data/proofs4.jsonl'


def certify(args):
    r, timeout = args
    k = r['min'] - 1
    T = lut3.columns([int(c, 16) for c in r['sbox']], 4, 4)
    row = {'name': r['name'], 'min': r['min']}
    if r['min'] <= lut3.trivial_bound(4, T):  # each distinct non-input output needs its own instruction
        return {**row, 'method': 'counting', 'verified': True}
    cl, _ = lut3.build(4, T, k, sym=False)
    res = refute(cl, f"proofs/plain/{r['name']}_k{k}", timeout)
    return {**row, 'method': 'sat+drup', **res}


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('--workers', type=int, default=os.cpu_count())
    ap.add_argument('--timeout', type=float, default=3600)
    a = ap.parse_args()
    done = {json.loads(l)['name'] for l in open(OUT) if json.loads(l)['verified']} if os.path.exists(OUT) else set()
    rows = [json.loads(l) for l in open('data/circuits4.jsonl')]
    rows = [r for r in rows if r['min'] and r['name'] not in done]
    with Pool(a.workers) as p, open(OUT, 'a') as f:
        for res in p.imap_unordered(certify, [(r, a.timeout) for r in rows]):
            f.write(json.dumps(res) + '\n')
            f.flush()
            print(json.dumps(res), flush=True)
