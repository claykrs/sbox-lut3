"""Exact synthesis of S-box circuits from 3-input LUT gates (AVX-512 vpternlog, CUDA LOP3) with SAT.

Cost model: every gate is any Boolean function of 3 earlier nodes (inputs or gates) and costs 1.
NOT is free inside the circuit (a consumer absorbs it); outputs must be exact, not complemented.
An output may be an input wire directly (cost 0). Row x of the truth table is input x; input i = bit i of x,
output j = bit j of S[x].

  python lut3.py c56b90ad3ef84712          # 4-bit S-box (PRESENT), one hex digit per entry
  python lut3.py 4,b,1f,14,1a,15,9,2,1b,5,8,12,1d,3,6,1c,1e,13,7,e,0,d,11,18,10,c,1,19,16,a,f,17 --n 5   # Ascon

Prints {"sbox", "min", "lower_bound", "circuit"}. A circuit is {"n", "gates", "outputs"}: gate g (node n+g) is
[a, b, c, table], meaning node n+g = bit (a + 2b + 4c) of table, where a, b, c are the values of earlier nodes;
outputs[j] is the node holding output bit j.
"""
import argparse, itertools, json, sys, threading, time
from pysat.solvers import Solver
from pysat.card import CardEnc, EncType
from pysat.formula import IDPool


def columns(sbox, n, m):
    """Output truth tables as ints: bit x of col[j] = bit j of sbox[x]."""
    return [sum(((sbox[x] >> j) & 1) << x for x in range(1 << n)) for j in range(m)]


def build(n, targets, k, pool=None, sym=True, depth=None, inputs=None, rows=None):
    """CNF saying: k LUT3 gates over n inputs compute every target truth table, and, if depth is given, no
    gate is more than depth gates from the inputs. Returns (clauses, decode). By default the inputs are the
    n variables over all 2^n rows; inputs (truth tables over rows rows) replaces them, for resynthesizing
    part of a larger circuit."""
    R = rows if inputs else 1 << n
    N = n + k
    p = pool or IDPool()
    cl = []
    inval = (lambda a, r: (inputs[a] >> r) & 1) if inputs else (lambda a, r: (r >> a) & 1)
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
    if depth is not None:  # ('d', i, d): gate i is at most d gates deep; every gate is at most depth deep
        assert depth >= 1, 'a depth bound counts gates, so it is at least 1'
        dl = lambda i, d: p.id(('d', i, d))
        for i in range(k):
            cl.append([dl(i, depth)])
            for t in trip[i]:
                for a in t:
                    if a < n:
                        continue
                    cl.append([-sel(i, t), -dl(i, 1)])
                    for d in range(2, depth + 1):
                        cl.append([-sel(i, t), -dl(i, d), dl(a - n, d - 1)])
    # symmetry breaking (all valid: they keep at least one minimum circuit; removing an unused gate or
    # swapping independent neighbours does not deepen any gate, so they stay valid under a depth bound)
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


def trivial_bound(n, targets):
    """Each distinct target that is not an input needs its own gate."""
    inputs = evaluate({'n': n, 'gates': []})
    return len({f for f in targets if f not in inputs})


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
    """True if circuit c computes exactly the target truth tables."""
    v = evaluate(c)
    return [v[g] for g in c['outputs']] == list(targets)


def depth(c):
    """Gates on the longest path from an input to an output (0 if every output is an input)."""
    d = [0] * c['n']
    for a, b, cc, _ in c['gates']:
        d.append(1 + max(d[a], d[b], d[cc]))
    return max(d[g] for g in c['outputs'])


def solve(n, targets, k, timeout=None, solver='cadical195', depth_max=None):
    """Return circuit, False (UNSAT, i.e. no k-gate circuit within depth_max), or None (timeout)."""
    cl, decode = build(n, targets, k, depth=depth_max)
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
        assert depth_max is None or depth(c) <= depth_max, 'decoded circuit is too deep'
        return c


def minimize(n, targets, kmax=20, timeout=None, kmin=None, log=sys.stderr):
    """Smallest k with a circuit; returns (best_circuit, proved_lower_bound)."""
    lb = kmin if kmin is not None else trivial_bound(n, targets)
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
    ap.add_argument('sbox', help='hex string with one digit per entry (4-bit), or comma-separated hex entries')
    ap.add_argument('--n', type=int, default=4, help='input bits')
    ap.add_argument('--m', type=int, help='output bits (default n)')
    ap.add_argument('--kmax', type=int, default=20, help='give up above this many instructions')
    ap.add_argument('--timeout', type=float, help='seconds per SAT call')
    a = ap.parse_args()
    sb = [int(x, 16) for x in (a.sbox.split(',') if ',' in a.sbox else a.sbox)]
    assert len(sb) == 1 << a.n
    targets = columns(sb, a.n, a.m or a.n)
    c, lb = minimize(a.n, targets, a.kmax, a.timeout)
    print(json.dumps({'sbox': a.sbox, 'min': len(c['gates']) if c else None, 'lower_bound': lb, 'circuit': c}))
