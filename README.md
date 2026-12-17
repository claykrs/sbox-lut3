# sbox-lut3

**The fewest instructions needed to compute a crypto S-box on AVX-512 or NVIDIA GPUs, with proofs.**

AVX-512 (`vpternlogq`) and NVIDIA GPUs (`lop3.b32`) each have one instruction that computes *any* Boolean
function of three inputs. Fast, constant-time cipher code (bitslicing) evaluates an S-box as a chain of
these instructions instead of a table lookup, which also avoids cache-timing leaks. Fewer instructions means
a faster cipher.

This repo gives the **exact minimum** number of such instructions for 225 published 4-bit S-boxes and the
5-bit Ascon S-box, found by SAT-based exact synthesis. For each one it gives a circuit that reaches it, a
machine-checked proof that one instruction fewer is impossible, and ready-to-paste C/CUDA kernels.

## Results

| | |
|---|---|
| 4-bit S-boxes solved exactly | 225 / 225 (the list from Sovyn et al. 2023) |
| Minimum instruction counts | 4: 5 S-boxes · 5: 12 · 6: 16 · 7: 134 · 8: 58 |
| Better than the best published count | Minalpher, SC2000_4, Khazad_P, GOST_IETF_1, Optimal_S7 (8 → 7 each) |
| Published count contradicted | Serpent_type_S13: published 7, minimum is 8 ([below](#serpent_type_s13)) |
| Optimal S-boxes that fit in 4 (all of them) | 7,667,712, in 52 classes, all in affine classes G0, G2 or G8 ([below](#what-this-means)) |
| Ascon (NIST SP 800-232) | **9** instructions; 8 is impossible |
| Examples | PRESENT 7 · SKINNY 4 · GIFT 6 · PRINCE 7 · Midori Sb0 6 / Sb1 7 · Serpent S0 7 · Piccolo 4 |

Per-S-box results: [`data/circuits4.jsonl`](data/circuits4.jsonl). Proof status: [`data/proofs4.jsonl`](data/proofs4.jsonl).

**Status (2026-12-16):** 223 of 225 4-bit minima have checked proofs (Optimal_S14 and Kuznyechik_nu0 are
running). Also running: a second, independent check of Serpent_type_S13 and an Ascon proof without symmetry
breaking. This line is updated when they finish.

## What this means

Each line is a consequence of a proved result, followed by what it does *not* say.

- **If an S-box's minimum is proved to be k, then no AVX-512 or LOP3 implementation can compute it in fewer
  than k logic instructions.** The kernels here are optimal for instruction count, and searching for shorter
  ones is pointless. Each kernel evaluates 512 S-boxes (AVX-512) or 32 S-boxes (one GPU thread) at once:
  PRESENT costs 7 instructions per 512 S-box lookups. *Not covered:* moving data into bitsliced form, and
  latency. A shortest circuit is not always the one with the shortest dependency chain.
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
  least 5 instructions.** PRESENT (G1) and PRINCE (G13) could not have been made cheaper by the choice of
  S-box within their class.
  **So a cipher designer can have best-possible security and the lowest possible cost at the same time,
  but it has to be chosen on purpose.** `lut3.py` finds the exact cost of a 4-bit S-box in seconds, so it
  can serve as a filter when searching for new S-boxes.
- **Equivalent S-boxes can cost very different amounts.** Ascon's S-box is the Keccak χ map with linear
  layers before and after. χ alone takes 5 instructions (each output `a ^ (~b & c)` is one ternary op), but
  Ascon takes 9. The 4 extra instructions are the price of those linear layers. Standard design tools treat
  such S-boxes as equivalent; for this cost they are not.
- **Heuristic counts in the literature can be wrong in both directions.** Here 5 published counts were
  beaten and 1 is too low. A count that matters should come with a certificate. This repo's proofs use the
  standard DRUP format, so anyone can check them with their own tools.
- **GPU code gets the same savings.** `lop3.b32` has the same semantics, so the same circuits are minimal
  for bitsliced CUDA ciphers and for GPU key search. *Not yet run on a GPU.*

Open questions this leaves:
- The same complete list for cost 5, which would give the cheapest S-box in every affine class.
- Exact minima for 6- and 8-bit S-boxes (DES, AES): this encoding does not reach them, and their lower
  bounds are open.
- A depth-optimal version, for latency-bound code.

## Cost model

Every instruction is an arbitrary 3-input Boolean function of earlier values (inputs or instruction results)
and costs 1. The outputs must be exactly the S-box bits; an output equal to an input bit costs 0. This is
exactly what one `vpternlogq` or `lop3.b32` computes, so inverters are absorbed for free. Sovyn et al. count
under a stricter model, in which counts can only be higher or equal, so every improvement above also holds in theirs.

## How strong is each claim

- **Every circuit is correct (all 226).** Each is compiled to AVX-512 C and compared with the S-box table
  on real hardware (`check_hw.py`, `kernels/test_avx512.c`). This check shares no code with the solver.
- **Every minimum is proved.** "No circuit with one instruction fewer" is a SAT refutation whose DRUP proof
  is checked by our own checker (`rupcheck/`, Rust). The `method` field in `data/proofs4.jsonl` gives the strength:
  - `counting` (4 S-boxes): the trivial bound. Each distinct output needs its own instruction.
  - `sat+drup` (29): plain encoding, no assumptions beyond the encoding itself.
  - `sat+drup+sym` (the rest, and Ascon; marked proved\*): the encoding also has symmetry-breaking clauses
    (gate order, normalised inner gates, no unused gates). The large cases are split into cubes on the
    inputs of the first two gates. These proofs hold *given* that symmetry breaking keeps at least one
    minimum circuit. The argument is in `lut3.build`, and `test_encoding.py` tests it, but the checked
    certificate does not cover it. The Ascon rerun without symmetry breaking removes this assumption for Ascon.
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

### Serpent_type_S13

Sovyn et al. list 7 ternary instructions for `03586fa179e4bcd2` (Serpent-type S13), and their output vectors
(`7668_6d34_9572_53a6`) match ours. Our exact search refutes every 7-instruction circuit, under a cost model
at least as permissive as theirs. So unless both our search and our checker are wrong, the minimum is 8. A
second check, cube-split and with symmetry breaking, is in [`data/cubes/Serpent_type_S13_k7.jsonl`](data/cubes).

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
| `affine_class.c`, `classify_cost4.py` | Affine class (G0..G15) and branch numbers of each cost-4 class |
| `data/sboxes4.csv` | Input: name, S-box (hex), count from Sovyn et al. 2023, count from sboxgates |
| `data/circuits4.jsonl`, `data/ascon.json` | Minimum and circuit per S-box (circuit format in `lut3.py`) |
| `data/optimal_cost4.csv` | One representative per class of optimal S-boxes of cost 4: class size, affine class, quadratic components, branch numbers |
| `data/affine_classes4.csv` | One representative of each of the 16 affine classes of optimal 4-bit S-boxes |
| `data/proofs4.jsonl` | Proof method and verdict per S-box |
| `data/cubes/` | Per-cube proof logs: every cube's verdict and checker output |

## References

- O. Sovyn, O. Khoma, V. Opirskyy, V. Kozachok. *Minimization of Bitsliced Representation of 4×4 S-Boxes
  based on Ternary Logic Instruction.* CPITS 2023, CEUR-WS Vol-3421, paper 2. Source of the S-box list.
- M. Dansarie. *sboxgates.* https://github.com/dansarie/sboxgates
- N. Wetzler, M. Heule, W. Hunt. *DRAT-trim: Efficient checking and trimming using expressive clausal
  proofs.* SAT 2014. The DRUP/DRAT proof format.

## License

MIT, © 2026 claykrs.
