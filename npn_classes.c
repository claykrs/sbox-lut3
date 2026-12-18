/* NPN class representatives of n-input Boolean functions (n = 1..5).
   Two functions are NPN-equivalent when one becomes the other by permuting inputs, negating inputs and
   negating the output. Scans all 2^(2^n) truth tables in increasing order with a visited bitset; each
   unvisited table is the smallest of its class, so it is printed and its whole orbit is marked.
   Counts (OEIS A000370): n=3 14, n=4 222, n=5 616126. n=5 needs a 512 MB bitset.

     zig cc -O2 -o build/npn_classes.exe npn_classes.c && build/npn_classes 5 > data/npn5_reps.txt
   Prints one hex truth table per line (bit x = f(x)); the count goes to stderr. */
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>

static int n, R, nperm;
static int perms[120][5];

static void gen_perms(int *p, int used, int depth) {
    if (depth == n) { for (int i = 0; i < n; i++) perms[nperm][i] = p[i]; nperm++; return; }
    for (int v = 0; v < n; v++)
        if (!(used >> v & 1)) { p[depth] = v; gen_perms(p, used | 1 << v, depth + 1); }
}

int main(int argc, char **argv) {
    n = argc > 1 ? atoi(argv[1]) : 5;
    if (n < 1 || n > 5) { fprintf(stderr, "n must be 1..5\n"); return 1; }
    R = 1 << n;
    int p[5];
    gen_perms(p, 0, 0);
    /* map[t][x]: the row y with g(x) = f(y) for transform t = (perm, input negation mask) */
    int nt = nperm * R;
    uint8_t *map = malloc((size_t)nt * R);
    for (int pi = 0; pi < nperm; pi++)
        for (int neg = 0; neg < R; neg++)
            for (int x = 0; x < R; x++) {
                int y = 0;
                for (int i = 0; i < n; i++) y |= (x >> i & 1) << perms[pi][i];
                map[((size_t)pi * R + neg) * R + x] = (uint8_t)(y ^ neg);
            }
    uint64_t total = 1ull << R, full = total - 1;
    uint64_t *seen = calloc((size_t)((total + 63) / 64), 8);
    if (!seen || !map) { fprintf(stderr, "out of memory\n"); return 1; }
    uint64_t count = 0;
    for (uint64_t f = 0; f < total; f++) {
        if (seen[f >> 6] >> (f & 63) & 1) continue;
        printf("%0*llx\n", (R + 3) / 4, (unsigned long long)f);
        count++;
        for (int t = 0; t < nt; t++) {
            const uint8_t *m = map + (size_t)t * R;
            uint64_t g = 0;
            for (int x = 0; x < R; x++) g |= (f >> m[x] & 1) << x;
            seen[g >> 6] |= 1ull << (g & 63);
            uint64_t h = ~g & full;
            seen[h >> 6] |= 1ull << (h & 63);
        }
    }
    fprintf(stderr, "%llu classes\n", (unsigned long long)count);
    return 0;
}
