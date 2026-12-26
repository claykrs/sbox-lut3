# sbox-lut3

**The fewest instructions needed to compute a crypto S-box on AVX-512 or NVIDIA GPUs, with proofs.**

Paper: [PDF](https://github.com/claykrs/sbox-lut3/raw/main/paper/note.pdf) · [Zenodo, DOI 10.5281/zenodo.25560012](https://doi.org/10.5281/zenodo.25560012)

AVX-512 (`vpternlogq`) and NVIDIA GPUs (`lop3.b32`) each have one instruction that computes *any* Boolean
function of three inputs. Fast, constant-time cipher code (bitslicing) evaluates an S-box as a chain of
these instructions instead of a table lookup, which also avoids cache-timing leaks. Instruction count alone does not determine throughput.

This repo gives the **exact minimum** number of such instructions for 225 published 4-bit S-boxes and the
5-bit Ascon S-box, found by SAT-based exact synthesis. For each one it gives a circuit that reaches it, a
lower bound by counting or checked SAT refutation, and ready-to-paste C/CUDA kernels.

## Results

| | |
|---|---|
| 4-bit S-boxes solved exactly | 225 / 225 (the list from Sovyn et al. 2023) |
| Minimum instruction counts | 4: 5 S-boxes · 5: 12 · 6: 16 · 7: 134 · 8: 58 |
| Best earlier circuits | Sovyn et al. (journal version, 2023): their heuristic already reached **all 225 minima**; this repo proves none can be shorter ([below](#comparison-with-published-counts)) |
| Optimal S-boxes that fit in 4 (all of them) | 7,667,712, in 52 classes, all in affine classes G0, G2 or G8 ([below](#what-this-means)) |
| Ascon (NIST SP 800-232) | **9** instructions; 8 is impossible; the AVX-512 code is also proved correct with Rattle ([rattle/](rattle/README.md)). Its inverse: **10** (proved\*) |
| Key fused into the S-box | GIFT: **8** instructions for S-box + round key, against 6 + 4 = 10 done apart (7 is impossible); SKINNY: no gain ([below](#key-fusion)) |
| Examples | PRESENT 7 · SKINNY 4 · GIFT 6 · PRINCE 7 · Midori Sb0 6 / Sb1 7 · Serpent S0 7 · Piccolo 4 |

Per-S-box results: [`data/circuits4.jsonl`](data/circuits4.jsonl). Proof status: [`data/proofs4.jsonl`](data/proofs4.jsonl).

**Status (2026-12-17):** all 225 4-bit minima have checked proofs. Serpent_type_S13 is also proved without
symmetry breaking (40 of 40 cubes checked), and so is Ascon (200 of 200 cubes checked). The depth results
cover all 226 ([latency](#latency)).

## Scope of the [paper](https://github.com/claykrs/sbox-lut3/raw/main/paper/note.pdf) ([source](paper/note.tex))

The main set contains 225 four-bit permutations and forward Ascon. The extended five-bit run has
verified minima for 4 of 10 targets as of 2026-12-26: Keccak χ 5 (counting), χ inverse 6, Ascon 9 and the
**Ascon inverse 10** (all 200 cubes of size 9 refuted with checked DRUP proofs, symmetry breaking; v1.0 listed 11,
a found circuit). Best circuits found for two more: PRIMATEs 15, gold5 19. All six with circuits:
[`data/five.jsonl`](data/five.jsonl); the Ascon-inverse cubes: [`data/cubes/Ascon_inv_k9_sym.jsonl`](data/cubes/Ascon_inv_k9_sym.jsonl).
The other four targets remain open. A timeout establishes no lower bound.

For [single-output four-input functions](data/npn4.jsonl), the 222 classes under input permutations
and input/output negations split into 14, 117 and 91 representatives at costs 1, 2 and 3.
The five-input class survey is incomplete and excluded.

## What this means

Each line is a consequence of a proved result, followed by what it does *not* say.

- **If an S-box's minimum is proved to be k, then no AVX-512 or LOP3 implementation can compute it in fewer
  than k logic instructions.** The kernels here are optimal for instruction count, and searching for shorter
  ones is pointless. Each kernel evaluates 512 S-boxes (AVX-512) or 32 S-boxes (one GPU thread) at once:
  PRESENT costs 7 instructions per 512 S-box lookups. *Not covered:* moving data into bitsliced form, and
  latency. A shortest circuit is not always the one with the shortest dependency chain ([latency](#latency)).
- **If an S-box is cryptographically optimal (a bijection with differential uniformity 4 and linearity 8),
  then it needs at least 4 instructions.** Each of its 4 output bits is a distinct nonlinear function, so
  each needs an instruction of its own. That bound is reached: SKINNY, Piccolo, PRoST, UDCIKMP11 and
  Piccolo-1 compute in 4. Of the 156 optimal S-boxes in the list, only those 5 do. Most need 7 or 8.
  A complete search of every 4-instruction circuit (`enum_cost4.c`, seconds) finds all optimal S-boxes of
  cost 4: exactly 7,667,712, in 52 classes of 147,456 each under permuting and negating inputs and outputs,
  which keeps the cost. One representative per class is in [`data/optimal_cost4.csv`](data/optimal_cost4.csv).
  They are not spread over the 16 affine classes of optimal S-boxes (Leander and Poschmann): 8 classes lie
  in G0, 8 in G2 and 36 in G8, the class of SKINNY and Piccolo. All have exactly 3 quadratic components and
  branch number 2, so **an optimal S-box from any other affine class, or with branch number 3, needs at
  least 5 instructions.** For example, no S-box in the affine class of PRESENT (G1) or PRINCE (G13) reaches 4.
  These two S-box metrics alone do not establish cipher security. `lut3.py` finds the exact cost of a 4-bit S-box in seconds, so it
  can serve as a filter when searching for new S-boxes.
- **Equivalent S-boxes can cost very different amounts.** Ascon's S-box is the Keccak χ map with linear
  layers before and after. χ alone takes 5 instructions (each output `a ^ (~b & c)` is one ternary op), but
  Ascon takes 9. The 4 extra instructions are the price of those linear layers. Standard design tools treat
  such S-boxes as equivalent; for this cost they are not.
- **The best heuristic was already optimal here, but only a proof shows it.** Counts alone moved between
  versions of the same work ([below](#comparison-with-published-counts)). This repo's proofs use the standard DRUP
  format, so anyone can check them with their own tools.
- **GPU code gets the same savings.** `lop3.b32` has the same semantics, so the same circuits are minimal
  for bitsliced CUDA ciphers and for GPU key search. *Not yet run on a GPU.*

Open questions this leaves:
- The same complete list for cost 5, which would give the cheapest S-box in every affine class.
- Exact minima for 6- and 8-bit S-boxes (DES, AES): this encoding does not reach them. For DES the gap
  is wide ([below](#des)).

## Latency

Depth is the number of instructions on the longest path from an input to an output; it bounds latency when
there is enough parallel hardware. `find_depth.py` finds, for each depth bound D, the fewest instructions
of a circuit of depth at most D, down to the smallest possible depth, and stops once the size minimum is
reached. Every "one instruction fewer is impossible at depth D" claim is a checked refutation with symmetry
breaking (proved\*, as below). Per-S-box results, with a circuit for every point: [`data/depth4.jsonl`](data/depth4.jsonl).

**Status (2026-12-17):** all 226 done, every point checked.

- Every S-box here can be computed at depth 2, the least possible: each has an output that depends on 4 or
  more inputs, which one 3-input instruction cannot compute.
- At depth 2, 63 of the 226 still reach their size minimum (SKINNY, Piccolo, Midori Sb0 and Sb1, Noekeon among
  them). 157 need one instruction more, 5 need two, and Piccolo-1 needs three (7 at depth 2, 5 at depth 3, 4 at depth 4).
- Reaching the size minimum can take a much deeper circuit: GOST_IETF_1 needs 8 instructions at every depth
  up to 6, and 7 only at depth 7. Minalpher needs 9 at depth 2, 8 at depth 3 and 7 at depth 6.

| S-box | Size minimum | Fewest instructions at depth 2, 3, ... (until the minimum) |
|---|---|---|
| PRESENT | 7 | 8, 7 |
| GIFT | 6 | 7, 6 |
| Serpent S0 | 7 | 8, 7 |
| PRINCE | 7 | 8, 8, 8, 7 |
| RECTANGLE | 6 | 7, 6 |
| Midori Sb0 | 6 | 6 |
| SKINNY | 4 | 4 |
| Ascon (5-bit) | 9 | 10, 9 |
| Minalpher | 7 | 9, 8, 8, 8, 7 |
| GOST_IETF_1 | 7 | 8, 8, 8, 8, 8, 7 |

So for a latency-bound implementation, one extra instruction usually buys the shortest dependency chain.

## DES

The 8 DES S-boxes (6 inputs, 4 outputs) are far beyond exact search. `des.py` writes their tables
([`data/des_sboxes.csv`](data/des_sboxes.csv)) and checks the widely used 2015 LOP3 circuits (hashcat,
DeepLearningJohnDoe) against them: [`data/des_circuits.jsonl`](data/des_circuits.jsonl).
`des_bounds.py` refutes k instructions for k = 4, 5, ... with checked proofs (proved\*):
[`data/des_bounds.jsonl`](data/des_bounds.jsonl).

| | S1 | S2 | S3 | S4 | S5 | S6 | S7 | S8 |
|---|---|---|---|---|---|---|---|---|
| 2015 circuit (hashcat), checked | 25 | 24 | 25 | 18 | 25 | 24 | 24 | 23 |
| Smallest we know of ([hackingotter/des-sboxes-lop3](https://github.com/hackingotter/des-sboxes-lop3), commit 9473a5a), checked | 22 | 18 | 20 | 15 | 21 | 21 | 21 | 18 |
| Checked lower bound | 8 | 8 | 8 | 8 | 8 | 8 | 8 | 8 |

All eight size-7 refutations passed. The size-8 attempts timed out, leaving the exact minima open.

## Cost model

Every instruction is an arbitrary 3-input Boolean function of earlier values (inputs or instruction results)
and costs 1. The outputs must be exactly the S-box bits; an output equal to an input bit costs 0. This is
exactly what one `vpternlogq` or `lop3.b32` computes, so inverters are absorbed for free.

## How strong is each claim

- **All 226 main minimum-size circuits passed hardware checks.** Each is compiled to AVX-512 C and compared with the S-box table
  on real hardware (`check_hw.py`, `kernels/test_avx512.c`). This check shares no code with the solver.
- **The 226 main minima have lower bounds.** "No circuit with one instruction fewer" is a SAT refutation whose DRUP proof
  is checked by our own checker (`rupcheck/`, Rust). The `method` field in `data/proofs4.jsonl` gives the strength:
  - `counting` (4 S-boxes): the trivial bound. Each distinct output needs its own instruction.
  - `sat+drup` (29): plain encoding, no assumptions beyond the encoding itself.
  - `sat+drup+sym` (the rest, Ascon's first proof, and every depth bound; marked proved\*): the encoding also has symmetry-breaking clauses
    (gate order, normalised inner gates, no unused gates). The large cases are split into cubes on the
    inputs of the first two gates. These proofs hold *given* that symmetry breaking keeps at least one
    minimum circuit. The argument is in `lut3.build`, and `test_encoding.py` tests it, but the checked
    certificate does not cover it. A rerun without symmetry breaking removes this assumption: done for
    Serpent_type_S13 and for Ascon (`data/cubes/ascon_k8.jsonl`, 200 of 200 cubes).
- **The 52 cost-4 classes are all of them.** `enum_cost4.c` walks every 4-instruction circuit; its only
  pruning drops partial circuits with a component that is unbalanced or has a Walsh coefficient above 8,
  which no optimal S-box has. Rerun without fixing the first instruction by symmetry (`-DNO_SYM`, about 5
  minutes) it gives the same 52 classes. `check_cost4.py` confirms each representative is optimal and has a
  4-instruction circuit found again by the SAT solver, and that among the 156 optimal S-boxes in the list
  exactly the 5 with a proved minimum of 4 fall in these classes. This is exhaustive search, not a
  checked certificate. The affine classes come from `affine_class.c`, a brute-force test over all 322,560
  affine input maps. `classify_cost4.py` checks that the 16 references in `data/affine_classes4.csv` are
  optimal and pairwise inequivalent, and that every listed optimal S-box falls in exactly one. Their
  G-numbering follows Leander and Poschmann's table as transcribed; it was not checked against the paper.
- **The encoding never rules out a real circuit.** `test_encoding.py` plants random circuits of k gates and
  requires the solver to find one at k, with and without symmetry breaking (440 circuits, 0 failures).

### Comparison with published counts

Sovyn et al. published this list twice in 2023. The minima here add up to 1578, the total in the journal version,
and they match all 225 circuit files released with it, one by one (checked 2026-12-23; every one of those circuits
also computes its S-box correctly). So that heuristic found a
shortest circuit every time.

The table in the earlier conference version (total 1582, the `sovyn2023` column in `data/`) differs in six places:

| S-box | Conference table | Minimum |
|---|---|---|
| Minalpher, SC2000_4, Khazad_P, GOST_IETF_1, Optimal_S7 | 8 | 7 |
| Serpent_type_S13 (`03586fa179e4bcd2`) | 7 | 8 |

The refutation of 7 for Serpent_type_S13 was also checked cube-split and *without* symmetry breaking (40 of 40 cubes,
[`data/cubes/Serpent_type_S13_k7.jsonl`](data/cubes)), so it does not depend on the symmetry-breaking argument.

**Correction (2026-12-23):** earlier versions of this README compared only with the conference table and claimed five
improvements over the best published counts. That was wrong: the journal version already had them.

## Use the kernels

```c
#include "kernels/sboxes_avx512.h"
__m512i x[4], y[4];          // x[i]: input bit i of 512 independent S-box inputs (bitsliced)
sbox_Present(x, y);          // y[j]: output bit j of all 512 results
```

- `kernels/sboxes_avx512.h`: one `static inline` function per S-box, `sbox_<name>(const __m512i x[n], __m512i y[m])`.
  Compile with `-mavx512f`. Tested on hardware.
- `kernels/sboxes_lop3.cuh`: the same circuits as `__device__` functions on `uint32_t` (32 lanes per thread).
  **Not yet run on a GPU.**
- Names follow `data/sboxes4.csv`, with non-alphanumeric characters replaced by `_`.

## Example: PRESENT on AVX-512

[`examples/present_bitsliced.c`](examples/present_bitsliced.c) encrypts 512 PRESENT-80 blocks at once with the
7-instruction S-box kernel and checks the published test vectors. On a Ryzen 7 7800X3D: 12.3 ns per block, against
141 ns for the usual byte-table code, which also indexes memory with secret data. Converting blocks into bitsliced
form with the naive loop in the example costs another 94 ns per block. CTR mode or a batched transpose avoids most of that.
A faster S-box circuit was already known here; what this repo adds is the proof that the 7 cannot be beaten.

```sh
zig cc -O2 -mavx512f -o build/present.exe examples/present_bitsliced.c && build/present.exe
```

## Key fusion

A bitsliced cipher with a fixed key XORs a round-key word into each S-box input or output. The key is known before
any data, so any function of the round key can be precomputed. [`keyfuse.py`](keyfuse.py) finds the smallest circuit
for the S-box and its key XOR together, where each gate may take one precomputed key word as an input (vpternlog has
one memory or broadcast operand). Done apart, the cost is the S-box minimum plus 4 XORs.

| Cipher (key after the S-box) | Apart | Fused |
|---|---:|---:|
| GIFT | 6 + 4 = 10 | **8** (7 refuted) |
| SKINNY | 4 + 4 = 8 | 8 (4 to 7 refuted): no gain |
| Serpent, PRESENT, PRINCE, Midori | 11 or 12 | at least 8 so far, search running |

The model restricts key words to XORs of key bits (`--keylin`); every refutation was re-solved with a DRUP proof and
checked. Rows: [`data/keyfuse.jsonl`](data/keyfuse.jsonl).

## Example: Ascon on AVX-512

[`examples/ascon_avx512.c`](examples/ascon_avx512.c) runs the Ascon permutation (NIST SP 800-232: Ascon-AEAD128,
Ascon-Hash256, Ascon-XOF128) with the 9-instruction S-box circuit, the proved minimum (the reference S-box takes
22 instructions). The linear layer is 2 `vprorq` and one 3-way XOR `vpternlogq` per word. Two shapes: one state
in 5 `xmm` registers (AVX-512VL), and 8 independent states in 5 `zmm` registers. The program first checks the S-box
table against the spec's round function, then both shapes against the reference on 1000 random states.

ns per 12-round permutation, median of 5 runs (gcc 15, Windows, one core of the PC this repo was made on):

| | gcc -O2 | gcc -O3 |
|---|---:|---:|
| reference opt64, 1 state (64-bit scalar) | 53.6 | 48.1 |
| this, 1 state (`xmm`) | 46.3 | 39.2 |
| reference with AND/XOR/NOT intrinsics, 8 states (`zmm`) | 21.0 | 8.6 |
| this, 8 states (`zmm`) | 7.6 | 7.3 |

So: about 1.2x on one state, and 1.2x to 2.8x on 8 states depending on how much of the reference the compiler
merges into `vpternlogq` itself (gcc -O3 merges most of it). The circuit's 9 instructions are a floor no compiler
can go under.

```
gcc -O2 -march=native -o build/ascon.exe examples/ascon_avx512.c && build/ascon.exe
```

## Reproduce

Needs Python 3.10+, Rust (for the proof checker), and a C compiler with AVX-512 support for the hardware
check (`zig cc` by default; set `CC` to use another).

```sh
pip install -r requirements.txt
cargo build --release --manifest-path rupcheck/Cargo.toml

python lut3.py c56b90ad3ef84712          # minimum circuit for one S-box (PRESENT): prints 7 and the circuit
python find_minima.py                    # minima for all 4-bit S-boxes        -> data/circuits4.jsonl
python check_hw.py data/circuits4.jsonl data/ascon.json   # run every circuit as AVX-512 code
python prove.py                          # plain checked proofs (fast ones)     -> data/proofs4.jsonl
python prove_cubes.py                    # cube-split proofs for the rest       -> data/proofs4.jsonl
python prove_sbox.py 4,b,1f,14,1a,15,9,2,1b,5,8,12,1d,3,6,1c,1e,13,7,e,0,d,11,18,10,c,1,19,16,a,f,17 \
       --k 8 --name ascon --sym          # Ascon: no 8-instruction circuit      -> data/cubes/
python test_encoding.py                  # soundness test of the encoding
python gen_kernels.py data/circuits4.jsonl data/ascon.json  # regenerate kernels/
cc -O2 -o build/enum_cost4 enum_cost4.c && build/enum_cost4 > data/optimal_cost4.csv   # all optimal S-boxes of cost 4
python check_cost4.py                    # check them against the SAT solver and data/circuits4.jsonl
python classify_cost4.py                 # add affine class and branch numbers to data/optimal_cost4.csv
python find_depth.py                     # fewest instructions per depth bound  -> data/depth4.jsonl
```

Every long-running script can be resumed: rerunning one skips work already in its output file. Proof files
go to `proofs/`, which is not committed: the full set is about 10 GB, and every proof can be regenerated
from its CNF.

## Layout

| Path | What it is |
|---|---|
| `lut3.py` | Core: the SAT encoding of "k LUT3 gates compute this S-box", plus solve, minimize and evaluate |
| `find_minima.py` | Exact minimum for every 4-bit S-box in the list |
| `prove.py`, `prove_cubes.py`, `prove_sbox.py` | Checked lower-bound proofs: plain; cube-split for the 4-bit batch; cube-split for any one S-box |
| `checker.py` | Shared: solve a CNF with a proof and check it with `rupcheck` |
| `rupcheck/` | Independent DRUP proof checker (Rust, about 130 lines) |
| `check_hw.py` | Runs every circuit as AVX-512 code against the S-box table |
| `test_encoding.py` | Planted-circuit soundness test |
| `gen_kernels.py` | Generates `kernels/` from the circuits |
| `enum_cost4.c`, `check_cost4.py` | Every optimal 4-bit S-box of cost 4, and its cross-check |
| `find_depth.py`, `data/depth4.jsonl` | Fewest instructions at each depth bound, with checked refutations |
| `des.py`, `des_bounds.py`, `des_improve.py` | DES: tables and baseline check; checked lower bounds; window resynthesis |
| `affine_class.c`, `classify_cost4.py` | Affine class (G0..G15) and branch numbers of each cost-4 class |
| `data/sboxes4.csv` | Input: name, S-box (hex), count from Sovyn et al. (conference version), count from sboxgates |
| `data/circuits4.jsonl`, `data/ascon.json` | Minimum and circuit per S-box (circuit format in `lut3.py`) |
| `data/five.jsonl`, `data/keyfuse.jsonl`, `keyfuse.py` | 5-bit results with circuits; key fusion (v1.1) |
| `rattle/` | The Ascon S-box AVX-512 code proved correct in Rattle (v1.1) |
| `examples/ascon_avx512.c` | Ascon permutation with the 9-instruction S-box, 1 and 8 states, checked against the reference, with a benchmark |
| `data/optimal_cost4.csv` | One representative per class of optimal S-boxes of cost 4: class size, affine class, quadratic components, branch numbers |
| `data/affine_classes4.csv` | One representative of each of the 16 affine classes of optimal 4-bit S-boxes |
| `data/proofs4.jsonl` | Proof method and verdict per S-box |
| `data/cubes/` | Per-cube proof logs: every cube's verdict and checker output |

## References

- Y. Sovyn, V. Khoma, I. Opirskyy, V. Kozachok. *Minimization of Bitsliced Representation of 4×4 S-Boxes
  based on Ternary Logic Instruction.* CPITS 2023, [CEUR-WS Vol-3421, paper 2](https://ceur-ws.org/Vol-3421/paper2.pdf). Source of the S-box list.
- Y. Sovyn, V. Khoma, I. Opirskyy. Journal version (in Ukrainian), Computer Systems and Networks 5(1), 2023,
  [doi:10.23939/csn2023.01.103](https://doi.org/10.23939/csn2023.01.103). Links the 225 circuit files.
- K. Stoffelen. *Optimizing S-box Implementations for Several Criteria using SAT Solvers.* FSE 2016,
  [ePrint 2016/198](https://eprint.iacr.org/2016/198). The closest earlier exact work, for gates with at most 2 inputs.
- F. Zhang, Z. Huang. *Optimizing S-box Implementations Using SAT Solvers: Revisited.* [ePrint 2023/1721](https://eprint.iacr.org/2023/1721).
- W. Haaswijk, M. Soeken, A. Mishchenko, G. De Micheli. *SAT-Based Exact Synthesis: Encodings, Topology Families, and
  Parallelism.* IEEE TCAD 39(4), 2020. The family of encodings used here.
- M. Dansarie. *sboxgates.* JOSS 6(62), 2021. https://github.com/dansarie/sboxgates
- N. Wetzler, M. Heule, W. Hunt. *DRAT-trim: Efficient checking and trimming using expressive clausal
  proofs.* SAT 2014. The DRUP/DRAT proof format.

## License

MIT, © 2026 claykrs.
