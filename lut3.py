"""Exact synthesis of S-box circuits from 3-input LUT gates (AVX-512 vpternlog, CUDA LOP3) with SAT.

Cost model: every gate is any Boolean function of 3 earlier nodes (inputs or gates) and costs 1.
NOT is free inside the circuit (a consumer absorbs it); outputs must be exact, not complemented.
An output may be an input wire directly (cost 0). Row x of the truth table is input x; input i = bit i of x,
output j = bit j of S[x].

  python lut3.py <hex-sbox> [--n N] [--kmax K] [--timeout SEC]
"""
import argparse, itertools, json, sys, threading, time
from pysat.solvers import Solver
from pysat.card import CardEnc, EncType
from pysat.formula import IDPool


def columns(sbox, n, m):
    """Output truth tables as ints: bit x of col[j] = bit j of sbox[x]."""
    return [sum(((sbox[x] >> j) & 1) << x for x in range(1 << n)) for j in range(m)]


def build(n, targets, k, pool=None, sym=True):
    """CNF saying: k LUT3 gates over n inputs compute every target truth table. Returns (clauses, decode)."""
    R = 1 << n
    N = n + k
    p = pool or IDPool()
    cl = []
    inval = lambda a, r: (r >> a) & 1
    allt = list(itertools.combinations(range(N), 3))
    tidx = {t: i for i, t in enumerate(allt)}
    trip = [[t for t in allt if t[2] < n + i] for i in range(k)]
    sel = lambda i, t: p.id(('s', i, t))
    tt = lambda i, j: p.id(('t', i, j))
    val = lambda g, r: p.id(('v', g, r))
    out = lambda j, g: p.id(('o', j, g))

    def lit(a, r, bit):  # literal "node a has value bit on row r"; True/False for inputs
        if a < n:
            return inval(a, r) == bit
        return val(a, r) if bit else -val(a, r)

    for i in range(k):
        g = n + i
        cl += CardEnc.equals([sel(i, t) for t in trip[i]], 1, vpool=p, encoding=EncType.seqcounter).clauses
        for t in trip[i]:
            s = sel(i, t)
            for r in range(R):
                for pat in range(8):
                    bits = [(pat >> q) & 1 for q in range(3)]
                    cond = []
                    ok = True
                    for a, b in zip(t, bits):
                        L = lit(a, r, b)
                        if L is True:
                            continue
                        if L is False:
                            ok = False
                            break
                        cond.append(-L)
                    if not ok:
                        continue
                    base = [-s] + cond
                    cl.append(base + [-val(g, r), tt(i, pat)])
                    cl.append(base + [val(g, r), -tt(i, pat)])
    for j, f in enumerate(targets):
        opts = []
        for a in range(n):
            if f == sum(inval(a, r) << r for r in range(R)):
                opts.append(out(j, a))
        for i in range(k):
            g = n + i
            o = out(j, g)
            opts.append(o)
            for r in range(R):
                cl.append([-o, val(g, r) if (f >> r) & 1 else -val(g, r)])
        cl += CardEnc.equals(opts, 1, vpool=p, encoding=EncType.seqcounter).clauses
    # symmetry breaking (all valid: they keep at least one minimum circuit)
    for i in range(k if sym else 0):
        g = n + i
        is_out = [out(j, g) for j in range(len(targets))]
        users = [sel(i2, t) for i2 in range(i + 1, k) for t in trip[i2] if g in t]
        cl.append(is_out + users)            # every gate is used
        cl.append(is_out + [-tt(i, 0)])      # inner gates normalized to f(0,0,0)=0 (consumers absorb NOT)
        if i + 1 < k:                        # independent neighbours appear in triple order
            for t2 in trip[i + 1]:
                if g in t2:
                    continue
                for t1 in trip[i]:
                    if tidx[t1] > tidx[t2]:
                        cl.append([-sel(i, t1), -sel(i + 1, t2)])

    def decode(model):
        S = set(x for x in model if x > 0)
        gates = []
        for i in range(k):
            t = next(t for t in trip[i] if sel(i, t) in S)
            gates.append([*t, sum((tt(i, j) in S) << j for j in range(8))])
        outs = [next(g for g in range(N) if p.obj2id.get(('o', j, g)) in S) for j in range(len(targets))]
        return {'n': n, 'gates': gates, 'outputs': outs}
    return cl, decode


def evaluate(c):
    """Truth tables (ints over 2^n rows) of every node."""
    n = c['n']
    R = 1 << n
    full = (1 << R) - 1
    v = [sum(((r >> a) & 1) << r for r in range(R)) for a in range(n)]
    for a, b, cc, t in c['gates']:
        x = 0
        for pat in range(8):
            if (t >> pat) & 1:
                m = full
                for node, bit in zip((a, b, cc), ((pat >> 0) & 1, (pat >> 1) & 1, (pat >> 2) & 1)):
                    m &= v[node] if bit else ~v[node] & full
                x |= m
        v.append(x)
    return v


def check(c, targets):
    v = evaluate(c)
    return [v[g] for g in c['outputs']] == list(targets)


def solve(n, targets, k, timeout=None, solver='cadical195'):
    """Return circuit, False (UNSAT, i.e. no k-gate circuit), or None (timeout)."""
    cl, decode = build(n, targets, k)
    with Solver(name=solver, bootstrap_with=cl) as s:
        timer = None
        if timeout:
            timer = threading.Timer(timeout, s.interrupt)
            timer.start()
        res = s.solve_limited(expect_interrupt=True) if timeout else s.solve()
        if timer:
            timer.cancel()
        if res is None:
            return None
        if not res:
            return False
        c = decode(s.get_model())
        assert check(c, targets), 'decoded circuit fails its own check'
        return c


def minimize(n, targets, kmax=20, timeout=None, kmin=None, log=sys.stderr):
    """Smallest k with a circuit; returns (best_circuit, proved_lower_bound)."""
    lb = kmin if kmin is not None else len({f for f in targets if f not in evaluate({'n': n, 'gates': []})})
    k = lb
    while k <= kmax:
        t0 = time.time()
        r = solve(n, targets, k, timeout)
        print(f'  k={k}: {"SAT" if r else "UNSAT" if r is False else "TIMEOUT"} {time.time()-t0:.1f}s', file=log, flush=True)
        if r:
            return r, k  # every k' < k was UNSAT (or the trivial bound)
        if r is None:
            return None, k  # k unknown: lower bound is k
        k += 1
    return None, k


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('sbox', help='hex string, one digit per entry for 4-bit, or comma list')
    ap.add_argument('--n', type=int, default=4)
    ap.add_argument('--m', type=int)
    ap.add_argument('--kmax', type=int, default=20)
    ap.add_argument('--timeout', type=float)
    a = ap.parse_args()
    sb = [int(x, 16) for x in (a.sbox.split(',') if ',' in a.sbox else a.sbox)]
    assert len(sb) == 1 << a.n
    targets = columns(sb, a.n, a.m or a.n)
    c, lb = minimize(a.n, targets, a.kmax, a.timeout)
    print(json.dumps({'sbox': a.sbox, 'min_gates': len(c['gates']) if c else None, 'lower_bound': lb, 'circuit': c}))
