"""Run exact LUT3 minimization on every 4-bit S-box in data/sovyn2023_ternary.csv; append results to data/min4.jsonl.

  python batch4.py [--workers 14] [--timeout 1800]
Rerunning skips S-boxes already in the output file.
"""
import argparse, io, json, os, time
from multiprocessing import Pool
import lut3

OUT = 'data/min4.jsonl'


def run(row, timeout):
    name, lut, ours, sg = row
    sb = [int(c, 16) for c in lut]
    T = lut3.columns(sb, 4, 4)
    log = io.StringIO()
    t0 = time.time()
    c, lb = lut3.minimize(4, T, kmax=16, timeout=timeout, log=log)
    return {'name': name, 'lut': lut, 'paper_ternary': int(ours), 'sboxgates': int(sg),
            'min': len(c['gates']) if c else None, 'lower_bound': lb, 'proved': c is not None,
            'secs': round(time.time() - t0, 1), 'log': log.getvalue().strip().split('\n'), 'circuit': c}


def job(args):
    return run(*args)


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('--workers', type=int, default=14)
    ap.add_argument('--timeout', type=float, default=1800)
    a = ap.parse_args()
    rows = [l.strip().split(',') for l in open('data/sovyn2023_ternary.csv')]
    done = {json.loads(l)['name'] for l in open(OUT)} if os.path.exists(OUT) else set()
    todo = [r for r in rows if r[0] not in done]
    print(f'{len(todo)} to do', flush=True)
    with Pool(a.workers) as p, open(OUT, 'a') as f:
        for res in p.imap_unordered(job, [(r, a.timeout) for r in todo]):
            f.write(json.dumps(res) + '\n')
            f.flush()
            print(res['name'], res['paper_ternary'], '->', res['min'], 'lb', res['lower_bound'], f"{res['secs']}s", flush=True)
