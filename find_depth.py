"""Latency: for every S-box, the fewest instructions at each depth bound, down to the smallest possible depth.

Depth is the number of instructions on the longest path from an input to an output, which bounds latency
when there is enough parallel hardware. For each S-box this finds, for D = 1, 2, ..., the minimum k_D of
instructions in a circuit of depth at most D, stopping once k_D equals the size minimum from
data/circuits4.jsonl. Every "k_D - 1 is impossible" claim is a SAT refutation with a DRUP proof checked by
rupcheck. The encoding includes symmetry breaking (method sat+drup+sym in the README): plain proofs at depth
2 run to gigabytes.

  python find_depth.py [--workers 16] [--timeout 3600]

Appends one JSON line per S-box to data/depth4.jsonl; rerunning skips S-boxes already there. Fields:
"pareto": [[D, k_D, verified, circuit], ...], only the depths where k_D drops, starting at the smallest
depth the inputs allow; verified is true when every k from the size minimum up to k_D - 1 was refuted at
depth D with a checked proof, false if one timed out; k_D is null if no circuit of at most 4n instructions
has that depth. "min_depth_at_min": the smallest depth at which the size minimum is reached.
"""
import argparse, json, os
from multiprocessing import Pool
import lut3
from checker import refute

OUT = 'data/depth4.jsonl'


def sbox_of(r):
    s = r['sbox']
    return [int(x, 16) for x in (s.split(',') if ',' in s else s)]


def support(f, n):
    """Number of inputs truth table f depends on."""
    return sum(any((f >> x & 1) != (f >> (x ^ 1 << i) & 1) for x in range(1 << n)) for i in range(n))


def run(args):
    r, timeout = args
    n, kmin = r['circuit']['n'], r['min']
    T = lut3.columns(sbox_of(r), n, n)
    D = 1  # a depth-D circuit reaches at most 3^D inputs
    while 3 ** D < max(support(f, n) for f in T):
        D += 1
    pareto, kmax = [], None
    while kmax != kmin:
        verified, k = True, kmin
        cap = kmax - 1 if kmax else 4 * n  # only fewer than the last depth's count is news
        while k <= cap:
            c = lut3.solve(n, T, k, timeout=timeout, depth_max=D)
            if c:
                pareto.append([D, k, verified, c])
                kmax = k
                break
            if c is None:  # timeout: k is not known to be impossible
                verified = False
            else:  # k < kmin is already covered by the size minimum
                cl, _ = lut3.build(n, T, k, sym=True, depth=D)
                verified &= refute(cl, f"proofs/depth/{r['name']}_D{D}_k{k}", timeout)['verified']
            k += 1
        else:
            if not kmax:
                pareto.append([D, None, verified, None])  # nothing within 4n instructions at this depth
        D += 1
    return {'name': r['name'], 'sbox': r['sbox'], 'min': kmin, 'min_depth_at_min': pareto[-1][0], 'pareto': pareto}


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('--workers', type=int, default=os.cpu_count())
    ap.add_argument('--timeout', type=float, default=3600, help='seconds per SAT call')
    a = ap.parse_args()
    rows = [json.loads(l) for l in open('data/circuits4.jsonl')] + [json.load(open('data/ascon.json'))]
    done = {json.loads(l)['name'] for l in open(OUT)} if os.path.exists(OUT) else set()
    todo = [r for r in rows if r['name'] not in done]
    print(f'{len(todo)} S-boxes to do', flush=True)
    with Pool(a.workers) as p, open(OUT, 'a', newline='\n') as f:
        for res in p.imap_unordered(run, [(r, a.timeout) for r in todo]):
            f.write(json.dumps(res) + '\n')
            f.flush()
            print(res['name'], [p[:3] for p in res['pareto']], flush=True)
