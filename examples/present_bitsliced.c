// PRESENT-80 encryption of 512 blocks at once on AVX-512, using the proved-minimal S-box circuit.
//
// Why this is worth having:
//  - The S-box layer is sbox_Present from kernels/sboxes_avx512.h: 7 vpternlogq instructions for 512 S-box
//    lookups. sbox-lut3 proves 7 is the minimum (no AVX-512 circuit with 6 exists), so this layer cannot get
//    any shorter with this instruction.
//  - It is constant-time: no table lookups indexed by secret data, so no cache-timing leak. The usual fast
//    software PRESENT (byte tables, compared below) indexes memory with the secret state.
//  - The bit permutation (pLayer) costs nothing: in bitsliced form it is a renaming of registers.
//
// Build and run (AVX-512 CPU):   zig cc -O2 -mavx512f -o build/present.exe examples/present_bitsliced.c && build\present.exe
#include <immintrin.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
#include "../kernels/sboxes_avx512.h"

typedef unsigned __int128 u128;
static const uint8_t S[16] = {0xC, 0x5, 0x6, 0xB, 0x9, 0x0, 0xA, 0xD, 0x3, 0xE, 0xF, 0x8, 0x4, 0x7, 0x1, 0x2};
static int P(int i) { return i == 63 ? 63 : (i * 16) % 63; }

// The 32 round keys of PRESENT-80 (key = 80 bits, top 16 in key_hi).
static void key_schedule(uint16_t key_hi, uint64_t key_lo, uint64_t rk[32]) {
  const u128 M = ((u128)1 << 80) - 1;
  u128 k = ((u128)key_hi << 64) | key_lo;
  for (int i = 1; i <= 32; i++) {
    rk[i - 1] = (uint64_t)(k >> 16);
    k = ((k << 61) | (k >> 19)) & M;
    k = (k & ~((u128)0xF << 76)) | ((u128)S[(int)(k >> 76)] << 76);
    k ^= (u128)i << 15;
  }
}

// ---- bitsliced: s[b] holds bit b of all 512 blocks ----
static void encrypt512(__m512i s[64], const uint64_t rk[32]) {
  __m512i t[64];
  for (int r = 0; r < 31; r++) {
    for (int b = 0; b < 64; b++)  // add round key: the key is the same for every block, so XOR with all-zeros or all-ones
      s[b] = _mm512_xor_si512(s[b], _mm512_set1_epi64(-(int64_t)((rk[r] >> b) & 1)));
    for (int n = 0; n < 16; n++) {  // 16 S-boxes, 7 instructions each, then pLayer by writing to the permuted slot
      __m512i y[4];
      sbox_Present(&s[4 * n], y);
      for (int i = 0; i < 4; i++) t[P(4 * n + i)] = y[i];
    }
    memcpy(s, t, sizeof t);
  }
  for (int b = 0; b < 64; b++) s[b] = _mm512_xor_si512(s[b], _mm512_set1_epi64(-(int64_t)((rk[31] >> b) & 1)));
}

static void to_slices(const uint64_t blk[512], __m512i s[64]) {
  uint64_t w[64][8] = {{0}};
  for (int j = 0; j < 512; j++)
    for (int b = 0; b < 64; b++) w[b][j >> 6] |= ((blk[j] >> b) & 1) << (j & 63);
  for (int b = 0; b < 64; b++) s[b] = _mm512_loadu_si512(w[b]);
}

static void from_slices(const __m512i s[64], uint64_t blk[512]) {
  uint64_t w[64][8];
  for (int b = 0; b < 64; b++) _mm512_storeu_si512(w[b], s[b]);
  for (int j = 0; j < 512; j++) {
    uint64_t v = 0;
    for (int b = 0; b < 64; b++) v |= ((w[b][j >> 6] >> (j & 63)) & 1) << b;
    blk[j] = v;
  }
}

// ---- the usual fast table version: per byte, S-box and pLayer folded into one 64-bit table ----
static uint64_t SP[8][256];
static void table_init(void) {
  for (int p = 0; p < 8; p++)
    for (int v = 0; v < 256; v++) {
      uint64_t x = (uint64_t)(S[v & 15] | (S[v >> 4] << 4)) << (8 * p), y = 0;
      for (int b = 0; b < 64; b++) y |= ((x >> b) & 1) << P(b);
      SP[p][v] = y;
    }
}
static uint64_t encrypt_table(uint64_t x, const uint64_t rk[32]) {
  for (int r = 0; r < 31; r++) {
    x ^= rk[r];
    uint64_t y = 0;
    for (int p = 0; p < 8; p++) y ^= SP[p][(x >> (8 * p)) & 0xFF];  // secret-dependent memory index
    x = y;
  }
  return x ^ rk[31];
}

static double now(void) { struct timespec t; timespec_get(&t, TIME_UTC); return t.tv_sec + t.tv_nsec * 1e-9; }

int main(void) {
  table_init();
  // Published test vectors (Bogdanov et al., CHES 2007): plaintext, key -> ciphertext
  struct { uint64_t pt; uint16_t kh; uint64_t kl, ct; } tv[4] = {
      {0, 0, 0, 0x5579C1387B228445ULL},
      {0, 0xFFFF, ~0ULL, 0xE72C46C0F5945049ULL},
      {~0ULL, 0, 0, 0xA112FFC72F68417BULL},
      {~0ULL, 0xFFFF, ~0ULL, 0x3333DCD3213210D2ULL}};
  static uint64_t blk[512], out[512];
  __m512i s[64];
  uint64_t rk[32];
  int bad = 0;
  for (int v = 0; v < 4; v++) {
    key_schedule(tv[v].kh, tv[v].kl, rk);
    for (int j = 0; j < 512; j++) blk[j] = tv[v].pt;
    to_slices(blk, s); encrypt512(s, rk); from_slices(s, out);
    for (int j = 0; j < 512; j++) bad += out[j] != tv[v].ct;
    bad += encrypt_table(tv[v].pt, rk) != tv[v].ct;
  }
  // random blocks, random key: both versions must agree
  srand(7);
  key_schedule((uint16_t)rand(), ((uint64_t)rand() << 40) ^ ((uint64_t)rand() << 20) ^ (uint64_t)rand(), rk);
  for (int j = 0; j < 512; j++) blk[j] = ((uint64_t)rand() << 42) ^ ((uint64_t)rand() << 21) ^ (uint64_t)rand();
  to_slices(blk, s); encrypt512(s, rk); from_slices(s, out);
  for (int j = 0; j < 512; j++) bad += out[j] != encrypt_table(blk[j], rk);
  printf("correctness: %s (4 test vectors x 512 lanes, 512 random blocks vs the table version)\n", bad ? "FAILED" : "ok");
  if (bad) return 1;

  const int N = 4000;  // 4000 x 512 blocks each way
  volatile uint64_t sink = 0;
  double t0 = now();
  for (int i = 0; i < N; i++) { encrypt512(s, rk); }
  double t1 = now();
  for (int i = 0; i < N; i++) for (int j = 0; j < 512; j++) sink ^= blk[j] = encrypt_table(blk[j], rk);
  double t2 = now();
  double t3 = now();
  for (int i = 0; i < N / 20; i++) { to_slices(blk, s); from_slices(s, out); }
  double t4 = now();
  double nb = (double)N * 512, slice = (t1 - t0) / nb * 1e9, table = (t2 - t1) / nb * 1e9, conv = (t4 - t3) / (nb / 20) * 1e9;
  printf("bitsliced, 7-instruction S-box: %6.2f ns/block  (%5.0f MB/s)  constant-time\n", slice, 8e3 / slice);
  printf("table lookups (usual software): %6.2f ns/block  (%5.0f MB/s)  leaks through cache timing\n", table, 8e3 / table);
  printf("speedup %.1fx; per round: 16 x 7 = 112 ternary instructions for 512 blocks, pLayer free\n", table / slice);
  printf("(converting to and from bitsliced form with this naive loop adds %.2f ns/block; CTR mode or a batched transpose avoids most of it)\n", conv);
  return (int)(sink & 0);
}
