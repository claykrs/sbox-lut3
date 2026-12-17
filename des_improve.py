"""Shorten the DES circuits by exact resynthesis of windows: take w consecutive gates (in a random
topological order), and ask the SAT solver for w - 1 gates that compute the same values the rest of the
circuit reads from them, from the same window inputs. Repeats until stopped.

  python des_improve.py [--workers 16] [--per-sbox 2] [--rounds 60] [--minutes 10] [--wmax 8]

Each round starts every search from the best circuit so far. Appends every new best circuit, checked against
the full S-box, to data/des_circuits.jsonl.
"""
import argparse, json, random, time
from multiprocessing import Pool
import lut3
from des import SBOXES


def shuffle_topo(c, rng):
    """Same circuit, gates in a random topological order."""
    n, G = c['n'], c['gates']
    users = [[] for _ in G]
    need = []
    for i, g in enumerate(G):
        deps = {a - n for a in g[:3] if a >= n}
        need.append(len(deps))
        for d in deps:
            users[d].append(i)
    ready = [i for i in range(len(G)) if not need[i]]
    order = []
    while ready:
        i = ready.pop(rng.randrange(len(ready)))
        order.append(i)
        for u in users[i]:
            need[u] -= 1
            if not need[u]:
                ready.append(u)
    pos = {old: n + new for new, old in enumerate(order)}
    m = lambda a: a if a < n else pos[a - n]
    gates = []
    for old in order:
        a, b, cc, t = G[old]
        gates.append([m(a), m(b), m(cc), t])
    return {'n': n, 'gates': gates, 'outputs': [m(o) for o in c['outputs']]}


def try_window(c, s, w, timeout):
    """Resynthesize gates s..s+w-1 with w - 1 gates; return the shorter circuit or None."""
    n, G = c['n'], c['gates']
    lo, hi = n + s, n + s + w
    v = lut3.evaluate(c)
    ins = sorted({a for g in G[s:s + w] for a in g[:3] if a < lo})
    outs = sorted({a for g in G[s + w:] for a in g[:3] if lo <= a < hi} | {o for o in c['outputs'] if lo <= o < hi})
    if len(outs) > w - 1 or len(ins) > 14:  # wider cuts make the CNF too slow to build
        return None
    rows = {}  # distinct input patterns; outputs are functions of them
    for r in range(1 << n):
        rows.setdefault(tuple(v[a] >> r & 1 for a in ins), r)
    R = list(rows.values())
    pack = lambda f: sum((f >> r & 1) << i for i, r in enumerate(R))
    cl, decode = lut3.build(len(ins), [pack(v[o]) for o in outs], w - 1, inputs=[pack(v[a]) for a in ins], rows=len(R))
    from pysat.solvers import Solver
    import threading
    with Solver(name='glucose4', bootstrap_with=cl) as solver:  # CaDiCaL in pysat cannot be interrupted
        timer = threading.Timer(timeout, solver.interrupt)
        timer.start()
        ok = solver.solve_limited(expect_interrupt=True)
        timer.cancel()
        if not ok:
            return None
        sub = decode(solver.get_model())
    k = len(ins)
    m_in = lambda a: ins[a] if a < k else lo + a - k  # sub node -> new circuit node
    new = [[m_in(a), m_in(b), m_in(cc), t] for a, b, cc, t in sub['gates']]
    where = {o: m_in(sub['outputs'][j]) for j, o in enumerate(outs)}
    m = lambda a: a if a < lo else where[a] if a < hi else a - 1
    tail = [[m(a), m(b), m(cc), t] for a, b, cc, t in G[s + w:]]
    return {'n': n, 'gates': G[:s] + new + tail, 'outputs': [m(o) for o in c['outputs']]}


def worker(args):
    name, c, minutes, wmax, timeout, seed = args
    rng = random.Random(seed)
    T = lut3.columns(SBOXES[name], 6, 4)
    end = time.time() + 60 * minutes
    while time.time() < end:
        c2 = shuffle_topo(c, rng)
        w = rng.randint(3, min(wmax, len(c2['gates'])))
        s = rng.randrange(0, len(c2['gates']) - w + 1)
        r = try_window(c2, s, w, timeout)
        if r and lut3.check(r, T):
            c = r
    return name, c


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('--workers', type=int, default=8)
    ap.add_argument('--per-sbox', type=int, default=1, help='independent searches per S-box')
    ap.add_argument('--rounds', type=int, default=60)
    ap.add_argument('--minutes', type=float, default=10, help='per round; each round restarts from the best')
    ap.add_argument('--wmax', type=int, default=8)
    ap.add_argument('--timeout', type=float, default=30, help='seconds per SAT call')
    ap.add_argument('--only', nargs='*', help='S-box names, default all')
    a = ap.parse_args()
    best = {}
    for l in open('data/des_circuits.jsonl'):
        r = json.loads(l)
        if r['name'] not in best or r['k'] < best[r['name']]['k']:
            best[r['name']] = r
    names = a.only or sorted(best)
    with Pool(a.workers) as p:
        for rnd in range(a.rounds):
            jobs = [(name, best[name]['circuit'], a.minutes, a.wmax, a.timeout, (rnd * 1000 + i) * 10 + j)
                    for i, name in enumerate(names) for j in range(a.per_sbox)]
            for name, c in p.imap_unordered(worker, jobs):
                k = len(c['gates'])
                if k < best[name]['k']:
                    best[name] = {'name': name, 'k': k, 'source': 'des_improve.py', 'circuit': c}
                    with open('data/des_circuits.jsonl', 'a', newline='\n') as f:
                        f.write(json.dumps(best[name]) + '\n')
                    print(f'round {rnd}: {name} -> {k}', flush=True)
            print(f'round {rnd} done:', {n: best[n]['k'] for n in names}, flush=True)
