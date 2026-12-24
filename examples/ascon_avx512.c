// The Ascon permutation (NIST SP 800-232: Ascon-AEAD128, Ascon-Hash256, Ascon-XOF128) on AVX-512, with the
// proved-minimal S-box circuit: 9 vpternlogq instructions for the whole 5-bit S-box layer (sbox_Ascon in
// kernels/sboxes_avx512.h; data/ascon.json; no 8-instruction circuit exists, every case checked by DRUP proofs).
// The reference S-box takes 22 instructions (17 with BMI andn).
//
// Two shapes:
//  - p_1x: one state in 5 xmm registers (AVX-512VL). For one message: plain Ascon-AEAD / Hash.
//  - p_8x: 8 independent states, one per 64-bit lane of 5 zmm registers. For many messages at once
//    (servers, hashing many inputs, Ascon-XOF trees, CTR-like modes).
// Both are checked against the reference round function of the Ascon spec on random states, and the S-box
// table is checked against the round function's own S-box (so the bit order is right).
//
// Build and run:  gcc -O2 -march=native -o build/ascon.exe examples/ascon_avx512.c && build/ascon.exe
#include <immintrin.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#include <time.h>
#include "../kernels/sboxes_avx512.h"

#define ROR(x, n) (((x) >> (n)) | ((x) << (64 - (n))))
static const uint8_t RC[12] = {0xf0, 0xe1, 0xd2, 0xc3, 0xb4, 0xa5, 0x96, 0x87, 0x78, 0x69, 0x5a, 0x4b};
static const uint8_t SBOX[32] = {0x4, 0xb, 0x1f, 0x14, 0x1a, 0x15, 0x9, 0x2, 0x1b, 0x5, 0x8, 0x12, 0x1d, 0x3, 0x6, 0x1c,
                                 0x1e, 0x13, 0x7, 0xe, 0x0, 0xd, 0x11, 0x18, 0x10, 0xc, 0x1, 0x19, 0x16, 0xa, 0xf, 0x17};

// ---------- the reference (the spec's round, as in ascon-c's opt64) ----------
static inline void ref_sbox(uint64_t s[5]) {
  uint64_t t[5];
  s[0] ^= s[4]; s[4] ^= s[3]; s[2] ^= s[1];
  for (int i = 0; i < 5; i++) t[i] = s[i] ^ (~s[(i + 1) % 5] & s[(i + 2) % 5]);
  t[1] ^= t[0]; t[0] ^= t[4]; t[3] ^= t[2]; t[2] = ~t[2];
  memcpy(s, t, sizeof t);
}
static inline void ref_linear(uint64_t s[5]) {
  s[0] ^= ROR(s[0], 19) ^ ROR(s[0], 28);
  s[1] ^= ROR(s[1], 61) ^ ROR(s[1], 39);
  s[2] ^= ROR(s[2], 1) ^ ROR(s[2], 6);
  s[3] ^= ROR(s[3], 10) ^ ROR(s[3], 17);
  s[4] ^= ROR(s[4], 7) ^ ROR(s[4], 41);
}
static void p_ref(uint64_t s[5], int rounds) {
  for (int r = 12 - rounds; r < 12; r++) { s[2] ^= RC[r]; ref_sbox(s); ref_linear(s); }
}
// the same round unrolled, word by word as in ascon-c's opt64 ROUND: the fair speed baseline
static void p_opt64(uint64_t s[5], int rounds) {
  uint64_t x0 = s[0], x1 = s[1], x2 = s[2], x3 = s[3], x4 = s[4];
  for (int r = 12 - rounds; r < 12; r++) {
    x2 ^= RC[r];
    x0 ^= x4; x4 ^= x3; x2 ^= x1;
    uint64_t t0 = x0 ^ (~x1 & x2), t1 = x1 ^ (~x2 & x3), t2 = x2 ^ (~x3 & x4), t3 = x3 ^ (~x4 & x0), t4 = x4 ^ (~x0 & x1);
    t1 ^= t0; t0 ^= t4; t3 ^= t2; t2 = ~t2;
    x0 = t0 ^ ROR(t0, 19) ^ ROR(t0, 28);
    x1 = t1 ^ ROR(t1, 61) ^ ROR(t1, 39);
    x2 = t2 ^ ROR(t2, 1) ^ ROR(t2, 6);
    x3 = t3 ^ ROR(t3, 10) ^ ROR(t3, 17);
    x4 = t4 ^ ROR(t4, 7) ^ ROR(t4, 41);
  }
  s[0] = x0; s[1] = x1; s[2] = x2; s[3] = x3; s[4] = x4;
}

// The circuit's input bit i is S-box index bit i; the spec's index is x0x1x2x3x4 with x0 the top bit,
// so circuit bit i is state word 4 - i (and the same for outputs).

// ---------- one state, xmm (AVX-512VL) ----------
#define T1(a, b, c, imm) _mm_ternarylogic_epi64(a, b, c, imm)
static void p_1x(uint64_t s[5], int rounds) {
  __m128i x0 = _mm_cvtsi64_si128(s[4]), x1 = _mm_cvtsi64_si128(s[3]), x2 = _mm_cvtsi64_si128(s[2]),
          x3 = _mm_cvtsi64_si128(s[1]), x4 = _mm_cvtsi64_si128(s[0]);  // x_i = circuit bit i
  for (int r = 12 - rounds; r < 12; r++) {
    x2 = _mm_xor_si128(x2, _mm_cvtsi32_si128(RC[r]));
    __m128i t5 = T1(x4, x3, x2, 30), t6 = T1(t5, x3, x2, 102), t7 = T1(t6, x1, x0, 102), t8 = T1(t6, x1, x0, 45);
    __m128i t9 = T1(t5, x2, x0, 90), t10 = T1(t9, t6, x1, 210), t11 = T1(t9, t7, x3, 54), t12 = T1(t9, t7, x3, 108);
    __m128i t13 = T1(t7, t6, x4, 54);
    // outputs y0..y4 = t12 t13 t8 t10 t11 (circuit bits) -> words s4..s0, then the linear layer per word
    x4 = T1(t11, _mm_ror_epi64(t11, 19), _mm_ror_epi64(t11, 28), 0x96);  // word 0
    x3 = T1(t10, _mm_ror_epi64(t10, 61), _mm_ror_epi64(t10, 39), 0x96);  // word 1
    x2 = T1(t8, _mm_ror_epi64(t8, 1), _mm_ror_epi64(t8, 6), 0x96);       // word 2
    x1 = T1(t13, _mm_ror_epi64(t13, 10), _mm_ror_epi64(t13, 17), 0x96);  // word 3
    x0 = T1(t12, _mm_ror_epi64(t12, 7), _mm_ror_epi64(t12, 41), 0x96);   // word 4
  }
  s[0] = _mm_cvtsi128_si64(x4); s[1] = _mm_cvtsi128_si64(x3); s[2] = _mm_cvtsi128_si64(x2);
  s[3] = _mm_cvtsi128_si64(x1); s[4] = _mm_cvtsi128_si64(x0);
}

// ---------- 8 states, zmm: w[j] lane l = word j of state l ----------

#define LIN(v, a, b) _mm512_ternarylogic_epi64(v, _mm512_ror_epi64(v, a), _mm512_ror_epi64(v, b), 0x96)
static void p_8x(__m512i w[5], int rounds) {
  for (int r = 12 - rounds; r < 12; r++) {
    __m512i x[5] = {w[4], w[3], _mm512_xor_si512(w[2], _mm512_set1_epi64(RC[r])), w[1], w[0]}, y[5];
    sbox_Ascon(x, y);
    w[0] = LIN(y[4], 19, 28); w[1] = LIN(y[3], 61, 39); w[2] = LIN(y[2], 1, 6); w[3] = LIN(y[1], 10, 17); w[4] = LIN(y[0], 7, 41);
  }
}
// the reference written with AND/XOR/NOT intrinsics, for an honest 8-way comparison
// (the compiler is free to merge these into vpternlog itself; the benchmark shows what it achieves)
static void p_8x_ref(__m512i w[5], int rounds) {
  const __m512i ones = _mm512_set1_epi64(-1);
  for (int r = 12 - rounds; r < 12; r++) {
    __m512i s[5] = {w[0], w[1], _mm512_xor_si512(w[2], _mm512_set1_epi64(RC[r])), w[3], w[4]}, t[5];
    s[0] = _mm512_xor_si512(s[0], s[4]); s[4] = _mm512_xor_si512(s[4], s[3]); s[2] = _mm512_xor_si512(s[2], s[1]);
    for (int i = 0; i < 5; i++) t[i] = _mm512_xor_si512(s[i], _mm512_andnot_si512(s[(i + 1) % 5], s[(i + 2) % 5]));
    t[1] = _mm512_xor_si512(t[1], t[0]); t[0] = _mm512_xor_si512(t[0], t[4]); t[3] = _mm512_xor_si512(t[3], t[2]);
    t[2] = _mm512_xor_si512(t[2], ones);
    w[0] = _mm512_xor_si512(t[0], _mm512_xor_si512(_mm512_ror_epi64(t[0], 19), _mm512_ror_epi64(t[0], 28)));
    w[1] = _mm512_xor_si512(t[1], _mm512_xor_si512(_mm512_ror_epi64(t[1], 61), _mm512_ror_epi64(t[1], 39)));
    w[2] = _mm512_xor_si512(t[2], _mm512_xor_si512(_mm512_ror_epi64(t[2], 1), _mm512_ror_epi64(t[2], 6)));
    w[3] = _mm512_xor_si512(t[3], _mm512_xor_si512(_mm512_ror_epi64(t[3], 10), _mm512_ror_epi64(t[3], 17)));
    w[4] = _mm512_xor_si512(t[4], _mm512_xor_si512(_mm512_ror_epi64(t[4], 7), _mm512_ror_epi64(t[4], 41)));
  }
}

static uint64_t rng = 0x9E3779B97F4A7C15ull;
static uint64_t next(void) { rng ^= rng << 13; rng ^= rng >> 7; rng ^= rng << 17; return rng; }
static double now(void) { struct timespec t; timespec_get(&t, TIME_UTC); return t.tv_sec + t.tv_nsec * 1e-9; }

int main(void) {
  // 1. the S-box table matches the round function's S-box (bit order: x0 is the index's top bit)
  for (int v = 0; v < 32; v++) {
    uint64_t s[5];
    for (int i = 0; i < 5; i++) s[i] = (v >> (4 - i)) & 1;
    ref_sbox(s);
    int out = 0;
    for (int i = 0; i < 5; i++) out |= (int)(s[i] & 1) << (4 - i);
    if (out != SBOX[v]) { printf("FAIL: table differs from the spec's S-box at %d\n", v); return 1; }
  }
  // 2. p_1x, p_opt64 and p_8x equal the reference on random states, for 12, 8 and 6 rounds
  for (int trial = 0; trial < 1000; trial++) {
    int rounds = trial % 3 == 0 ? 12 : trial % 3 == 1 ? 8 : 6;
    uint64_t st[8][5], a[5], b[5];
    for (int l = 0; l < 8; l++) for (int j = 0; j < 5; j++) st[l][j] = next();
    memcpy(a, st[0], sizeof a); memcpy(b, st[0], sizeof b);
    uint64_t c[5]; memcpy(c, st[0], sizeof c);
    p_ref(a, rounds); p_1x(b, rounds); p_opt64(c, rounds);
    if (memcmp(a, b, sizeof a) || memcmp(a, c, sizeof a)) { printf("FAIL: p_1x or p_opt64 differs from the reference\n"); return 1; }
    __m512i w[5], v[5];
    for (int j = 0; j < 5; j++) {
      uint64_t lane[8];
      for (int l = 0; l < 8; l++) lane[l] = st[l][j];
      w[j] = v[j] = _mm512_loadu_si512(lane);
    }
    p_8x(w, rounds); p_8x_ref(v, rounds);
    for (int l = 0; l < 8; l++) {
      uint64_t r[5];
      memcpy(r, st[l], sizeof r); p_ref(r, rounds);
      for (int j = 0; j < 5; j++) {
        uint64_t lw[8], lv[8];
        _mm512_storeu_si512(lw, w[j]); _mm512_storeu_si512(lv, v[j]);
        if (lw[l] != r[j] || lv[l] != r[j]) { printf("FAIL: 8-way differs from the reference\n"); return 1; }
      }
    }
  }
  printf("checks passed: S-box table, p_1x, p_opt64 and p_8x equal the reference (1000 random states, 6/8/12 rounds)\n");

  // 3. speed: ns per 12-round permutation (median of 5 runs)
  enum { N = 4000000 };
  double res[4][5];
  for (int run = 0; run < 5; run++) {
    uint64_t s[5] = {1, 2, 3, 4, 5};
    double t = now();
    for (int i = 0; i < N; i++) p_opt64(s, 12);
    res[0][run] = (now() - t) / N * 1e9;
    uint64_t q[5] = {1, 2, 3, 4, 5};
    t = now();
    for (int i = 0; i < N; i++) p_1x(q, 12);
    res[1][run] = (now() - t) / N * 1e9;
    if (memcmp(s, q, sizeof s)) { printf("FAIL: chains differ\n"); return 1; }
    __m512i w[5], v[5];
    for (int j = 0; j < 5; j++) w[j] = v[j] = _mm512_set1_epi64(j + 1);
    t = now();
    for (int i = 0; i < N / 8; i++) p_8x_ref(v, 12);
    res[2][run] = (now() - t) / N * 1e9;
    t = now();
    for (int i = 0; i < N / 8; i++) p_8x(w, 12);
    res[3][run] = (now() - t) / N * 1e9;
    for (int j = 0; j < 5; j++) if (_mm512_cmpneq_epi64_mask(w[j], v[j])) { printf("FAIL: 8-way chains differ\n"); return 1; }
  }
  const char *name[4] = {"reference opt64, 1 state (64-bit scalar)", "LUT3, 1 state (xmm)",
                         "reference, 8 states (zmm, AND/XOR/NOT)", "LUT3, 8 states (zmm)"};
  for (int k = 0; k < 4; k++) {
    for (int i = 0; i < 5; i++) for (int j = i + 1; j < 5; j++) if (res[k][j] < res[k][i]) { double x = res[k][i]; res[k][i] = res[k][j]; res[k][j] = x; }
    printf("%-42s %6.2f ns per permutation (p12)\n", name[k], res[k][2]);
  }
  return 0;
}
