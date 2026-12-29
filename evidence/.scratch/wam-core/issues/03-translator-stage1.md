# 03: `--wam` runs MeTTa programs via text translation

**What to build:** `mork-metta --wam file.metta` translates the file to Prolog text (function clauses, space facts, queries), consults it, and prints results in Hyperon form. Covers functions, if, let/let*, arithmetic, comparisons, superpose, collapse, case, quote, match, add-atom, remove-atom.

**Blocked by:** 01, 02

**Status:** wontfix (2026-11-25: user wants the WAM to run MeTTa directly, no Prolog text)

- [ ] wam_basic cases pass (fib 10 = 55, superpose, collapse, let, quote, string, match)
- [ ] MORK_BACKEND=wam golden harness runs; baseline-wam.txt written
