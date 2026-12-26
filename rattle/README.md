# The Ascon S-box, proved correct as machine code with Rattle

`ascon_sbox/` is a [Rattle](https://github.com/anthropics/rattle) crate. Its specs give the 9-instruction AVX-512
circuit (`data/ascon.json`) as x86 instructions (`vpternlogq`), and its proofs show, in Rattle's x86 model, that the
code computes the five output bit-columns of the Ascon S-box table. The input words hold every S-box input (bit `x`
of word `i` is bit `i` of input `x mod 32`), and `vpternlogq` acts on each bit position alone, so this covers all 32
inputs; that last step is our argument, not part of Rattle's check.

Together with the SAT proof that 8 instructions are impossible, the S-box layer is both minimal and proved correct
down to the instructions. Checked 2026-12-26: `bazel build` passes; changing one gate's truth table (54 to 55) makes
it fail with the wrong output word; `bazel test` passes on the CPU.

Run (x86-64 Linux, Rattle built as its README says): copy `ascon_sbox` to `rattle/tests/programs/assembly/`, then
`bazel build //tests/programs/assembly/ascon_sbox && bazel test //tests/programs/assembly/ascon_sbox:all`.
