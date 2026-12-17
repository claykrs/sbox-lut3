/* Every cryptographically optimal 4-bit S-box that 4 LUT3 instructions can compute.

An optimal S-box (bijection, differential uniformity 4, linearity 8) has 4 distinct nonlinear output bits,
so a 4-instruction circuit for it has one instruction per output bit: output j is instruction j, up to a
permutation of the outputs. This program walks every such circuit (each instruction: any 3-input function
of 3 earlier nodes), pruning a partial circuit as soon as one of its components (XOR of a nonempty set of
the instructions so far) is unbalanced or has a Walsh coefficient above 8, then keeps the S-boxes with
differential uniformity 4. Permuting or negating inputs, and negating or permuting outputs, keeps the
cost, so the first instruction is fixed up to that symmetry and the results are reported as one canonical
representative per class, with the class size.

  cc -O2 -o build/enum_cost4 enum_cost4.c && build/enum_cost4 > data/optimal_cost4.csv
  python check_cost4.py

Output: header, then "sbox,class_size" per class; the sbox is 16 hex digits, digit x = S[x]
(input bit i = bit i of x). Counts go to stderr.
*/
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

static uint16_t X[4], L[16];
static int PERM[24][4];

static int nl_ok(uint16_t c) {  /* balanced, and every Walsh coefficient within [-8, 8] */
    if (__builtin_popcount(c) != 8) return 0;
    for (int l = 1; l < 16; l++) {
        int w = 16 - 2 * __builtin_popcount((uint16_t)(c ^ L[l]));
        if (w > 8 || w < -8) return 0;
    }
    return 1;
}

/* hash set of packed S-boxes (digit x at bits 4x..4x+3); 0 marks an empty slot, and no bijection packs to 0 */
typedef struct { uint64_t *k; size_t cap, n; } Set;
static int set_add(Set *s, uint64_t v) {
    if (2 * (s->n + 1) > s->cap) {
        Set t = {calloc(s->cap ? 2 * s->cap : 1024, 8), s->cap ? 2 * s->cap : 1024, 0};
        for (size_t i = 0; i < s->cap; i++) if (s->k[i]) set_add(&t, s->k[i]);
        free(s->k); *s = t;
    }
    size_t i = (v * 0x9E3779B97F4A7C15ull) >> 20 & (s->cap - 1);
    while (s->k[i]) { if (s->k[i] == v) return 0; i = (i + 1) & (s->cap - 1); }
    s->k[i] = v; s->n++;
    return 1;
}

static Set found;
static uint64_t leaves;
static uint16_t node[8], comp[16];
static uint8_t seen[4][65536 / 8];

static void emit(void) {
    int S[16];
    uint64_t p = 0;
    leaves++;
    for (int x = 0; x < 16; x++) {
        S[x] = 0;
        for (int j = 0; j < 4; j++) S[x] |= (node[4 + j] >> x & 1) << j;
        p |= (uint64_t)S[x] << (4 * x);
    }
    for (int d = 1; d < 16; d++) {
        int cnt[16] = {0};
        for (int x = 0; x < 16; x++) if (++cnt[S[x] ^ S[x ^ d]] > 4) return;
    }
    set_add(&found, p);
}

static void rec(int d) {
    if (d == 4) { emit(); return; }
    int n = 4 + d;
    uint16_t added[8960];
    int na = 0;
    for (int a = 0; a < n; a++) for (int b = a + 1; b < n; b++) for (int c = b + 1; c < n; c++) {
        uint16_t m[8], r = 0;
        for (int q = 0; q < 8; q++)
            m[q] = (q & 1 ? node[a] : ~node[a]) & (q & 2 ? node[b] : ~node[b]) & (q & 4 ? node[c] : ~node[c]);
        for (int t = 1; t < 256; t++) {  /* Gray code: table g(t) = t ^ t>>1 differs from the last in one bit */
            r ^= m[__builtin_ctz(t)];
            uint16_t g = r;
            if (seen[d][g >> 3] >> (g & 7) & 1) continue;
            seen[d][g >> 3] |= 1 << (g & 7);
            added[na++] = g;
            int ok = 1;
            for (int s = 0; s < (1 << d) && ok; s++) ok = nl_ok(comp[s] ^ g);
            if (!ok) continue;
#ifndef NO_SYM  /* cc -DNO_SYM: walk every first instruction, as a check of the reduction */
            if (d == 0) {  /* first instruction: only the smallest of its class under input perm/neg, output neg */
                int least = 1;
                for (int pi = 0; pi < 24 && least; pi++) for (int a2 = 0; a2 < 16 && least; a2++) {
                    uint16_t h = 0;
                    for (int x = 0; x < 16; x++) {
                        int y = 0;
                        for (int i = 0; i < 4; i++) y |= (x >> i & 1) << PERM[pi][i];
                        h |= (g >> (y ^ a2) & 1) << x;
                    }
                    if (h < g || (uint16_t)~h < g) least = 0;
                }
                if (!least) continue;
            }
#endif
            node[n] = g;
            for (int s = 0; s < (1 << d); s++) comp[(1 << d) + s] = comp[s] ^ g;
            rec(d + 1);
        }
    }
    for (int i = 0; i < na; i++) seen[d][added[i] >> 3] &= ~(1 << (added[i] & 7));
}

static uint64_t transform(const int *S, int pi, int a, int po, int b) {
    uint64_t v = 0;
    for (int x = 0; x < 16; x++) {
        int y = 0, z = 0;
        for (int i = 0; i < 4; i++) y |= (x >> i & 1) << PERM[pi][i];
        int s = S[y ^ a];
        for (int i = 0; i < 4; i++) z |= (s >> i & 1) << PERM[po][i];
        v |= (uint64_t)(z ^ b) << (4 * x);
    }
    return v;
}

typedef struct { uint64_t s; int size; } Cls;
static int cmp(const void *p, const void *q) {
    uint64_t a = ((const Cls *)p)->s, b = ((const Cls *)q)->s;
    return a < b ? -1 : a > b;
}

int main(void) {
    int np = 0;
    for (int a = 0; a < 4; a++) for (int b = 0; b < 4; b++) for (int c = 0; c < 4; c++) for (int d = 0; d < 4; d++)
        if (a != b && a != c && a != d && b != c && b != d && c != d) {
            PERM[np][0] = a; PERM[np][1] = b; PERM[np][2] = c; PERM[np][3] = d; np++;
        }
    for (int i = 0; i < 4; i++) for (int x = 0; x < 16; x++) X[i] |= (x >> i & 1) << x;
    for (int l = 0; l < 16; l++) for (int i = 0; i < 4; i++) if (l >> i & 1) L[l] ^= X[i];
    for (int i = 0; i < 4; i++) node[i] = X[i];
    comp[0] = 0;
    rec(0);

    Set reps = {0};
    Cls *cls = NULL;
    size_t ncls = 0;
    uint64_t total = 0;
    for (size_t i = 0; i < found.cap; i++) {
        if (!found.k[i]) continue;
        int S[16];
        for (int x = 0; x < 16; x++) S[x] = found.k[i] >> (4 * x) & 15;
        uint64_t best = ~0ull;
        int stab = 0;
        for (int pi = 0; pi < 24; pi++) for (int a = 0; a < 16; a++)
            for (int po = 0; po < 24; po++) for (int b = 0; b < 16; b++) {
                uint64_t v = transform(S, pi, a, po, b);
                if (v < best) best = v;
                if (v == found.k[i]) stab++;
            }
        if (set_add(&reps, best)) {
            cls = realloc(cls, (ncls + 1) * sizeof *cls);
            cls[ncls].s = best; cls[ncls].size = 147456 / stab;  /* 24 * 16 input maps times 24 * 16 output maps */
            total += cls[ncls].size; ncls++;
        }
    }
    qsort(cls, ncls, sizeof *cls, cmp);
    printf("sbox,class_size\n");
    for (size_t i = 0; i < ncls; i++) {
        for (int x = 0; x < 16; x++) printf("%x", (int)(cls[i].s >> (4 * x) & 15));
        printf(",%d\n", cls[i].size);
    }
    fprintf(stderr, "circuits reaching depth 4: %llu\nS-boxes found (first gate canonical): %zu\n"
            "classes: %zu\noptimal S-boxes of cost 4 in all: %llu\n",
            (unsigned long long)leaves, found.n, ncls, (unsigned long long)total);
    return 0;
}
