"""Independent check: turn every circuit into AVX-512 vpternlog C code, compile with zig cc, run on this CPU
and compare against a plain table lookup of the S-box written in C. Shares no code with lut3.py.

  python hwcheck.py data/min4.jsonl
"""
import json, subprocess, sys, os

src = sys.argv[1]
rows = [json.loads(l) for l in open(src) if json.loads(l).get('circuit')]
C = ['#include <immintrin.h>', '#include <stdio.h>', '#include <stdint.h>', '']
for k, r in enumerate(rows):
    c = r['circuit']
    n = c['n']
    C.append(f'static int check{k}(void) {{')
    C.append(f'  static const int S[{1 << n}] = {{{",".join(str(int(ch, 16)) for ch in (r["lut"].split(",") if "," in r["lut"] else r["lut"]))}}};')
    # bitsliced inputs: 64-bit lane j holds bit x of input i for x = 64*j .. (all lanes same pattern for n<=6)
    C.append(f'  __m512i v[{n + len(c["gates"])}];')
    for i in range(n):
        word = sum(((x >> i) & 1) << x for x in range(1 << n))
        C.append(f'  v[{i}] = _mm512_set1_epi64((long long){word}ULL);')
    for g, (a, b, cc, t) in enumerate(c['gates']):
        # vpternlog: result bit = imm[(A<<2)|(B<<1)|C]; our table index is a + 2b + 4c, so A=c, B=b, C=a
        C.append(f'  v[{n + g}] = _mm512_ternarylogic_epi64(v[{cc}], v[{b}], v[{a}], {t});')
    C.append('  uint64_t o[8];')
    for j, node in enumerate(c['outputs']):
        C.append(f'  {{ uint64_t w[8]; _mm512_storeu_si512(w, v[{node}]); o[{j}] = w[3]; }}')
    C.append(f'  for (int x = 0; x < {1 << n}; x++) for (int j = 0; j < {len(c["outputs"])}; j++)')
    C.append('    if (((o[j] >> x) & 1) != ((S[x] >> j) & 1)) return 0;')
    C.append('  return 1;\n}')
C.append('int main(void) { int ok = 0;')
for k, r in enumerate(rows):
    C.append(f'  if (check{k}()) ok++; else printf("FAIL {r["name"]}\\n");')
C.append(f'  printf("%d/{len(rows)} circuits correct on hardware\\n", ok); return ok != {len(rows)}; }}')
os.makedirs('build', exist_ok=True)
open('build/hwcheck.c', 'w').write('\n'.join(C))
subprocess.run(['zig', 'cc', '-O1', '-mavx512f', '-o', 'build/hwcheck.exe', 'build/hwcheck.c'], check=True)
sys.exit(subprocess.run([os.path.abspath('build/hwcheck.exe')]).returncode)
