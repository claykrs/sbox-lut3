"""Find the minimum LUT3 circuit for every 4-bit S-box in data/sboxes4.csv.

  python find_minima.py [--workers 8] [--timeout 1800]

Appends one JSON line per S-box to data/circuits4.jsonl; rerunning skips S-boxes already there.
"min" is the smallest k for which a circuit exists: the solver found k-1 impossible (or the counting bound
applies). Those impossibility claims are certified separately by prove.py and prove_cubes.py.
"""
import argparse, csv, io, json, os
from multiprocessing import Pool
import lut3

SRC, OUT = 'data/sboxes4.csv', 'data/circuits4.jsonl'


def run(args):
    row, timeout = args
    T = lut3.columns([int(c, 16) for c in row['sbox']], 4, 4)
    c, lb = lut3.minimize(4, T, kmax=16, timeout=timeout, log=io.StringIO())
    return {'name': row['name'], 'sbox': row['sbox'], 'min': len(c['gates']) if c else None, 'lower_bound': lb,
            'sovyn2023': int(row['sovyn2023']), 'sboxgates': int(row['sboxgates']), 'circuit': c}


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('--workers', type=int, default=os.cpu_count())
    ap.add_argument('--timeout', type=float, default=1800, help='seconds per SAT call')
    a = ap.parse_args()
    rows = list(csv.DictReader(open(SRC)))
    done = {json.loads(l)['name'] for l in open(OUT)} if os.path.exists(OUT) else set()
    todo = [r for r in rows if r['name'] not in done]
    print(f'{len(todo)} S-boxes to do', flush=True)
    with Pool(a.workers) as p, open(OUT, 'a') as f:
        for res in p.imap_unordered(run, [(r, a.timeout) for r in todo]):
            f.write(json.dumps(res) + '\n')
            f.flush()
            print(f"{res['name']}: published {res['sovyn2023']}, minimum {res['min']}", flush=True)
