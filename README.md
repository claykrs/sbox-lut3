# sbox-lut3: minimum 3-input-instruction circuits for crypto S-boxes

AVX-512 (`vpternlog`) and NVIDIA GPUs (`LOP3`) have one instruction that computes **any** Boolean function of three inputs.
Bitsliced, constant-time cipher code can compute an S-box as a short chain of these instructions instead of a table lookup.
This repo gives the **fewest such instructions** for 225 published 4-bit S-boxes and for the 5-bit Ascon S-box, found by SAT-based exact synthesis,
together with lower-bound proofs and drop-in kernels.

## Results

| | |
|---|---|
| 4-bit S-boxes solved exactly | 225 / 225 (list from Sovyn et al. 2023) |
| Minimum counts | 4 instr.: 5 S-boxes · 5: 12 · 6: 16 · 7: 134 · 8: 58 |
| Better than the best published count | Minalpher, SC2000_4, Khazad_P, GOST_IETF_1, Optimal_S7 (8 → 7 each) |
| Published count contradicted | Serpent_type_S13: published 7, minimum is 8 (see below) |
| Ascon (NIST SP 800-232) | **9** instructions; 8 is impossible |
| Examples | PRESENT 7 · SKINNY 4 · GIFT 6 · PRINCE 7 · Midori Sb0 6 / Sb1 7 · Serpent S0 7 · Piccolo 4 |

Per-S-box numbers and circuits: [`data/min4.jsonl`](data/min4.jsonl); proofs: [`data/proofs4.jsonl`](data/proofs4.jsonl) (per-cube logs in `data/*_cubes.jsonl`).

**Status (2026-12-16):** checked lower-bound proofs exist for 221 of the 225 4-bit S-boxes; the last 4 are running, along with a second check of Serpent_type_S13 and an Ascon proof without symmetry breaking. This README is updated when they finish.

### Cost model

Every instruction is an arbitrary 3-input Boolean function of earlier values (inputs or instruction results) and costs 1.
Outputs must be exactly the S-box bits; an output equal to an input bit costs 0. This is exactly what one `vpternlogq` or `lop3.b32` computes,
so inverters are absorbed for free. Sovyn et al. count with a stricter model (their counts can only be higher or equal), so every improvement above holds in theirs too.

### How strong is each claim

- **Circuit correct (all 226):** every circuit is compiled to AVX-512 C and run against the S-box table (`hwcheck.py`, `kernels/test_avx512.c`). This check shares no code with the solver.
- **Minimum proved:** "no circuit with one instruction fewer" is a SAT refutation whose DRUP proof is checked by our own checker (`rupcheck/`, Rust).
  - `sat+drup`: plain encoding (29 S-boxes), and `counting` (4): trivial bound.
  - `sat+drup+sym` (the rest, and Ascon): the encoding also has symmetry-breaking clauses (gate order, normalised inner gates, no unused gates),
    and the large cases are split into cubes on the first two gates' inputs. These proofs are correct *given* that the symmetry breaking keeps at least one minimum circuit.
    The argument is in `lut3.build`; `planted.py` tests it on 440 random circuits of known size (0 failures). It is not part of the checked certificate.
- The SAT encoding's UNSAT side is tested by `planted.py`: random circuits of k gates must never be reported impossible at k.

### Serpent_type_S13

Sovyn et al. list 7 ternary instructions for `03586fa179e4bcd2` (Serpent-type S13). Their output vectors (`7668_6d34_9572_53a6`) match ours.
Our exact search refutes every 7-instruction circuit, under a cost model at least as permissive as theirs. Unless both our checks are wrong, 8 is the minimum.

## Use the kernels

- `kernels/sbox4_avx512.h`: `sbox_<name>(const __m512i x[n], __m512i y[m])`, where `x[i]` holds input bit *i* of 512 lanes. Tested on this CPU.
- `kernels/sbox4_lop3.cuh`: the same circuits with `lop3.b32`. Same operand order as AVX-512; **not yet run on a GPU**.

## Reproduce

Python 3.12 with `python-sat`, Rust (for `rupcheck`), and `zig` (or any C compiler with AVX-512) for the hardware check.

```
pip install python-sat
cargo build --release --manifest-path rupcheck/Cargo.toml
python batch4.py                      # exact minima for all 4-bit S-boxes -> data/min4.jsonl
python hwcheck.py data/min4.jsonl     # run every circuit as AVX-512 code
python prove.py data/min4.jsonl       # plain DRUP lower-bound proofs (slow for the 8-instruction ones)
python prove4cubes.py                 # cube-split proofs with symmetry breaking
python lut3.py 4,b,1f,14,1a,15,9,2,1b,5,8,12,1d,3,6,1c,1e,13,7,e,0,d,11,18,10,c,1,19,16,a,f,17 --n 5   # Ascon
python cubeprove.py data/ascon_min.json --k 8 --sym
python planted.py                     # encoding soundness test
python emit.py data/min4.jsonl data/ascon_min.json   # regenerate kernels/
```

## References

- O. Sovyn, O. Khoma, V. Opirskyy, V. Kozachok. *Minimization of Bitsliced Representation of 4×4 S-Boxes based on Ternary Logic Instruction.* CPITS 2023, CEUR-WS Vol-3421, paper 2. Source of the S-box list (`data/sovyn2023_ternary.csv`: name, table, their count, sboxgates count).
- M. Dansarie, *sboxgates*, https://github.com/dansarie/sboxgates.

## License

MIT, © 2026 claykrs.
