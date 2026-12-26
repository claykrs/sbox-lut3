"""Exact LUT3 synthesis of an S-box fused with its round-key XOR (AVX-512 vpternlog, CUDA LOP3).

Model. Bitsliced block ciphers with a fixed key (disk encryption, bulk CTR) XOR a round-key word into each S-box
input (Serpent, PRESENT encryption) or output (Serpent decryption, GIFT, SKINNY). The key is known before any data,
so any function of the round key can be precomputed for free. Each gate is any Boolean function of 3 earlier nodes,
as in lut3.py, or of 2 earlier nodes plus its OWN precomputed key word: one 16-entry table over the 4 round-key bits
of this S-box (vpternlog takes one memory/broadcast operand, so one key word per gate). Separate words per gate
lose nothing: a shared word is the special case of equal tables. Inputs: data words x0..x(n-1); key-only gates are
pointless (a key word is any function already). Cost = number of gates.

  mode "in":  output j = bit j of S[x ^ key]      (key XOR before the S-box)
  mode "out": output j = bit j of S[x] ^ key_j    (key XOR after the S-box)

Row r = x | key << n (2^(2n) rows). Lower bound: setting key = 0 turns any fused circuit into a plain circuit for S
of the same size (key words become constants), so fused >= plain minimum; plain + n is an upper bound.
Rows are added lazily (CEGAR): solve on a row subset, check the circuit on all rows, add failing rows (up to 16,
one per key value). UNSAT on a
subset is UNSAT on all rows, so a refutation of the subset CNF is a full lower-bound certificate.

  python keyfuse.py <hex-sbox> --mode in|out --k K [--n 4] [--keylin]
--keylin restricts key words to XORs of key bits (smaller search; its UNSAT bounds only that model).
"""
import argparse, itertools, json, sys
from pysat.solvers import Solver
from pysat.card import CardEnc, EncType
from pysat.formula import IDPool

KEY = 'K'


def target_fn(sbox, n, mode):
    """f(j, x, key) -> required output bit."""
    if mode == 'in':
        return lambda j, x, key: (sbox[x ^ key] >> j) & 1
    return lambda j, x, key: ((sbox[x] >> j) ^ (key >> j)) & 1


class Enc:
    """Incremental CNF for k fused gates; add_row() adds one truth-table row's clauses."""

    def __init__(self, n, k, f, sym=True, keylin=False):
        self.n, self.k, self.f, self.m = n, k, f, n
        self.p = p = IDPool()
        self.cl = []
        N = n + k
        self.trip = []
        for i in range(k):
            ts = list(itertools.combinations(range(n + i), 3)) + [(a, b, KEY) for a, b in itertools.combinations(range(n + i), 2)]
            self.trip.append(ts)
        rank = lambda t: (t[0], t[1], N if t[2] == KEY else t[2])
        for i in range(k):
            self.cl += CardEnc.equals([self.sel(i, t) for t in self.trip[i]], 1, vpool=p, encoding=EncType.seqcounter).clauses
            keyed = [self.sel(i, t) for t in self.trip[i] if t[2] == KEY]
            for kk in range(1 << n):  # an unused key word is fixed to 0; key word normalized to 0 at key=0
                self.cl.append(keyed + [-self.w(i, kk)])
            self.cl.append([-self.w(i, 0)])
            for kk in range(1 << n) if keylin else ():  # key word = XOR of a subset of key bits
                bits = [b for b in range(n) if kk >> b & 1]
                for asg in range(1 << len(bits)):
                    par = bin(asg).count('1') & 1
                    base = [-self.mk(i, b) if asg >> q & 1 else self.mk(i, b) for q, b in enumerate(bits)]
                    self.cl.append(base + [self.w(i, kk) if par else -self.w(i, kk)])
        for j in range(self.m):
            self.cl += CardEnc.equals([self.out(j, n + i) for i in range(k)], 1, vpool=p, encoding=EncType.seqcounter).clauses
        for i in range(k if sym else 0):
            g = n + i
            is_out = [self.out(j, g) for j in range(self.m)]
            users = [self.sel(i2, t) for i2 in range(i + 1, k) for t in self.trip[i2] if g in t[:2] or t[2] == g]
            self.cl.append(is_out + users)           # every gate is used
            self.cl.append(is_out + [-self.tt(i, 0)])  # inner gates have f(0,0,0)=0 (consumers absorb NOT)
            if i + 1 < k:                             # independent neighbours appear in triple order
                for t2 in self.trip[i + 1]:
                    if g in t2:
                        continue
                    for t1 in self.trip[i]:
                        if rank(t1) > rank(t2):
                            self.cl.append([-self.sel(i, t1), -self.sel(i + 1, t2)])
        self.rows = []

    sel = lambda s, i, t: s.p.id(('s', i, t))
    tt = lambda s, i, q: s.p.id(('t', i, q))
    val = lambda s, g, r: s.p.id(('v', g, r))
    out = lambda s, j, g: s.p.id(('o', j, g))
    w = lambda s, i, kk: s.p.id(('w', i, kk))
    mk = lambda s, i, b: s.p.id(('mk', i, b))

    def lit(self, i, a, r, bit):
        """Literal 'input a of gate i is `bit` on row r'; True/False when constant."""
        n = self.n
        if a == KEY:
            L = self.w(i, r >> n)
        elif a < n:
            return ((r >> a) & 1) == bit
        else:
            L = self.val(a, r)
        return L if bit else -L

    def add_row(self, r):
        n, cl = self.n, []
        for i in range(self.k):
            g = n + i
            for t in self.trip[i]:
                s = self.sel(i, t)
                for pat in range(8):
                    cond, ok = [], True
                    for q, a in enumerate(t):
                        L = self.lit(i, a, r, (pat >> q) & 1)
                        if L is True:
                            continue
                        if L is False:
                            ok = False
                            break
                        cond.append(-L)
                    if ok:
                        cl.append([-s] + cond + [-self.val(g, r), self.tt(i, pat)])
                        cl.append([-s] + cond + [self.val(g, r), -self.tt(i, pat)])
        x, key = r & ((1 << n) - 1), r >> n
        for j in range(self.m):
            b = self.f(j, x, key)
            for i in range(self.k):
                cl.append([-self.out(j, n + i), self.val(n + i, r) if b else -self.val(n + i, r)])
        self.rows.append(r)
        return cl

    def decode(self, model):
        S = set(x for x in model if x > 0)
        n, gates = self.n, []
        for i in range(self.k):
            t = next(t for t in self.trip[i] if self.sel(i, t) in S)
            g = [*t, sum((self.tt(i, q) in S) << q for q in range(8))]
            if t[2] == KEY:
                g.append(sum((self.w(i, kk) in S) << kk for kk in range(1 << n)))
            gates.append(g)
        outs = [next(n + i for i in range(self.k) if self.out(j, n + i) in S) for j in range(self.m)]
        return {'n': n, 'gates': gates, 'outputs': outs}


def run(c, x, key):
    """Evaluate circuit c on data x and round key `key`; returns the output word."""
    n = c['n']
    v = [(x >> a) & 1 for a in range(n)]
    for g in c['gates']:
        a, b, cc, t = g[:4]
        ins = (v[a], v[b], (g[4] >> key) & 1 if cc == KEY else v[cc])
        v.append((t >> (ins[0] | ins[1] << 1 | ins[2] << 2)) & 1)
    return sum(v[o] << j for j, o in enumerate(c['outputs']))


def failing(c, sbox, mode):
    """Every failing row over all data and key values."""
    n = c['n']
    return [x | key << n for key in range(1 << n) for x in range(1 << n)
            if run(c, x, key) != (sbox[x ^ key] if mode == 'in' else sbox[x] ^ key)]


def check(c, sbox, mode):
    """Exhaustive check; returns the first failing row or None."""
    bad = failing(c, sbox, mode)
    return bad[0] if bad else None


def spread(bad, n, most=16):
    """Up to `most` failing rows, one per key value first (CEGAR adds them together)."""
    out, keys = [], set()
    for r in bad:
        if r >> n not in keys:
            keys.add(r >> n)
            out.append(r)
    return out[:most]


def seed_rows(n):
    return [x for x in range(1 << n)] + [(1 << j) << n for j in range(n)]  # key 0, then each single key bit at x=0


def solve(sbox, mode, k, n=4, solver='cadical195', log=None, keylin=False):
    """Circuit with k fused gates, or (False, rows) when none exists. CEGAR over rows."""
    e = Enc(n, k, target_fn(sbox, n, mode), keylin=keylin)
    with Solver(name=solver, bootstrap_with=e.cl) as s:
        for r in seed_rows(n):
            for c in e.add_row(r):
                s.add_clause(c)
        while True:
            if not s.solve():
                return False, list(e.rows)
            c = e.decode(s.get_model())
            bad = failing(c, sbox, mode)
            if not bad:
                return c, list(e.rows)
            add = spread(bad, n)
            if log:
                print(f'    k={k}: +{len(add)} rows ({len(e.rows) + len(add)} rows)', file=log, flush=True)
            for r in add:
                for cc in e.add_row(r):
                    s.add_clause(cc)


def cnf(sbox, mode, k, rows, n=4, sym=True, keylin=False):
    """Full clause list over the given rows (for a DRUP-certified refutation)."""
    e = Enc(n, k, target_fn(sbox, n, mode), sym=sym, keylin=keylin)
    cl = list(e.cl)
    for r in rows:
        cl += e.add_row(r)
    return cl


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('sbox')
    ap.add_argument('--mode', choices=['in', 'out'], required=True)
    ap.add_argument('--k', type=int, required=True)
    ap.add_argument('--n', type=int, default=4)
    ap.add_argument('--keylin', action='store_true', help='key words restricted to XORs of key bits')
    a = ap.parse_args()
    sb = [int(ch, 16) for ch in (a.sbox.split(',') if ',' in a.sbox else a.sbox)]
    c, rows = solve(sb, a.mode, a.k, a.n, log=sys.stderr, keylin=a.keylin)
    print(json.dumps({'k': a.k, 'result': 'SAT' if c else 'UNSAT', 'rows': len(rows), 'circuit': c or None}))
