"""Checked lower bounds for the DES S-boxes: for k = 4, 5, ..., refute "k LUT3 gates compute S-box s" with a
DRUP proof checked by rupcheck, until a call times out. The bound is then the last refuted k plus 1.

  python des_bounds.py [--workers 8] [--timeout 43200] [--plain]

The encoding has symmetry breaking unless --plain (method sat+drup+sym or sat+drup, as in the README).
Appends {"name", "k", "method", "verified", ...} per call to data/des_bounds.jsonl; rerunning resumes.
"""
import argparse, json, os, subprocess, sys, time
import lut3
from checker import refute
from des import SBOXES

OUT = 'data/des_bounds.jsonl'


def one(name, k, plain):
    """One refutation, run in its own process so the parent can enforce the time limit (pysat cannot
    interrupt CaDiCaL)."""
    cl, _ = lut3.build(6, lut3.columns(SBOXES[name], 6, 4), k, sym=not plain)
    r = refute(cl, f"proofs/des/{name}_k{k}{'_plain' if plain else ''}", 3e6)  # the parent enforces the real limit
    print(json.dumps({'name': name, 'k': k, 'method': 'sat+drup' if plain else 'sat+drup+sym', **r}))


def launch(name, k, plain):
    args = [sys.executable, '-u', __file__, '--one', name, str(k)] + (['--plain'] if plain else [])
    return subprocess.Popen(args, stdout=subprocess.PIPE, text=True, creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0)), time.time()


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('--workers', type=int, default=8)
    ap.add_argument('--timeout', type=float, default=43200, help='seconds per refutation')
    ap.add_argument('--plain', action='store_true')
    ap.add_argument('--one', nargs=2, help=argparse.SUPPRESS)
    a = ap.parse_args()
    if a.one:
        one(a.one[0], int(a.one[1]), a.plain)
        sys.exit(0)
    method = 'sat+drup' if a.plain else 'sat+drup+sym'
    done = [json.loads(l) for l in open(OUT)] if os.path.exists(OUT) else []
    todo = []
    for name in SBOXES:
        mine = [r for r in done if r['name'] == name and r['method'] == method]
        if mine and not mine[-1]['verified']:
            continue  # stopped at a k that timed out or has a circuit
        todo.append((name, mine[-1]['k'] + 1 if mine else 4))
    running = {}
    with open(OUT, 'a', newline='\n') as f:
        while todo or running:
            while todo and len(running) < a.workers:
                name, k = todo.pop(0)
                running[name] = (k, *launch(name, k, a.plain))
            for name, (k, proc, t0) in list(running.items()):
                if proc.poll() is None and time.time() - t0 < a.timeout:
                    continue
                if proc.poll() is None:
                    proc.kill()
                    proc.wait()
                    r = {'name': name, 'k': k, 'method': method, 'verified': False, 'solver': 'TIMEOUT'}
                    drat = f"proofs/des/{name}_k{k}{'_plain' if a.plain else ''}.drat"
                    for _ in range(30):  # partial proof, possibly huge; Windows may hold the file briefly
                        try:
                            os.path.exists(drat) and os.remove(drat)
                            break
                        except PermissionError:
                            time.sleep(2)
                else:
                    out = proc.stdout.read().strip().splitlines()
                    r = json.loads(out[-1]) if out else {'name': name, 'k': k, 'method': method, 'verified': False, 'solver': 'CRASH'}
                f.write(json.dumps(r) + '\n')
                f.flush()
                print(name, k, 'refuted' if r['verified'] else r.get('solver', 'not refuted'), flush=True)
                del running[name]
                if r['verified']:
                    todo.append((name, k + 1))
            time.sleep(5)
