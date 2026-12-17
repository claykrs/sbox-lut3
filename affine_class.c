/* Affine equivalence of 4-bit S-boxes: S ~ R when S = B o R o A for affine bijections A, B.

  affine_class refs.txt < sboxes.txt
Each line of refs.txt is "name,sbox"; each line of stdin is an sbox (16 hex digits, digit x = S[x]).
Prints "sbox,names", where names are all references equivalent to it, joined by ';' (empty if none).
For each of the 322560 affine A it builds B = (S o A)^-1-side map S o A o R^-1 and tests that B is affine.
*/
#include <stdio.h>
#include <string.h>

static unsigned char A[322560][16];
static int nA;

static int parse(const char *h, int *S) {
    for (int x = 0; x < 16; x++) {
        int c = h[x];
        S[x] = c >= '0' && c <= '9' ? c - '0' : c >= 'a' && c <= 'f' ? c - 'a' + 10 : c >= 'A' && c <= 'F' ? c - 'A' + 10 : -1;
        if (S[x] < 0) return 0;
    }
    return 1;
}

static int equivalent(const int *S, const int *R) {
    int Rinv[16];
    for (int x = 0; x < 16; x++) Rinv[R[x]] = x;
    for (int k = 0; k < nA; k++) {
        int B[16], ok = 1;  /* S(A(x)) = B(R(x))  =>  B(y) = S(A(Rinv(y))) */
        for (int y = 0; y < 16; y++) B[y] = S[A[k][Rinv[y]]];
        for (int y = 0; y < 16 && ok; y++)
            ok = (B[y] ^ B[0]) == ((y & 1 ? B[1] ^ B[0] : 0) ^ (y & 2 ? B[2] ^ B[0] : 0) ^
                                   (y & 4 ? B[4] ^ B[0] : 0) ^ (y & 8 ? B[8] ^ B[0] : 0));
        if (ok) return 1;  /* B is a bijection because S and R are */
    }
    return 0;
}

int main(int argc, char **argv) {
    for (int c = 0; c < 65536; c++) {  /* columns c0..c3 of a linear map, then a translation */
        int col[4] = {c & 15, c >> 4 & 15, c >> 8 & 15, c >> 12 & 15}, img = 0, v[16];
        for (int x = 0; x < 16; x++) {
            v[x] = 0;
            for (int i = 0; i < 4; i++) if (x >> i & 1) v[x] ^= col[i];
            img |= 1 << v[x];
        }
        if (img != 0xffff) continue;
        for (int t = 0; t < 16; t++, nA++) for (int x = 0; x < 16; x++) A[nA][x] = v[x] ^ t;
    }
    if (argc < 2) return 2;
    FILE *f = fopen(argv[1], "r");
    if (!f) return 2;
    char line[256], names[16][64];
    int R[16][16], nr = 0, S[16];
    while (nr < 16 && fgets(line, sizeof line, f)) {
        char *comma = strchr(line, ',');
        if (!comma || !parse(comma + 1, R[nr])) continue;  /* skips a header */
        *comma = 0;
        strcpy(names[nr++], line);
    }
    fclose(f);
    while (fgets(line, sizeof line, stdin)) {
        if (!parse(line, S)) continue;
        printf("%.16s,", line);
        for (int r = 0, first = 1; r < nr; r++)
            if (equivalent(S, R[r])) { printf(first ? "%s" : ";%s", names[r]); first = 0; }
        printf("\n");
        fflush(stdout);
    }
    return 0;
}
