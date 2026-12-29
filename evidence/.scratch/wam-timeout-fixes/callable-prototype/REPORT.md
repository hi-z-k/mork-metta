# Ticket 17 Evaluation Report — Callable Target Specialization Prototype

## Isolation and Provenance

- **Isolated checkout**: `/home/hi-z-k/Projects/mork-metta/.scratch/wam-timeout-fixes/callable-prototype-repo` (clean detached worktree of app `cc8207d99963e7df27ca7601e67c9ee8a59efa97`, tree `2381b92b2a6a0dd186f10411d71f4cdd764fcd8c`, WAM-Core `82d2901fbfd72a4cdb905237edfa822bfff82127`). Pre-existing edits in `active/` and files in `diagnostics/full-profile/` were left untouched.
- **Container image**: `localhost/mork-parity:local` (`bd7e7bc9ead05606fc0b066684904e836f6b963ac2fce7ecb4bbb7a5b5e020b7`)
- **Toolchain & flags**: `rustc 1.98.0 (88d9e12ae 2026-08-18)`, `RUSTC_BOOTSTRAP=1`, `RUSTFLAGS=-C target-cpu=native`, `--release --locked --offline`
- **CPU**: `11th Gen Intel(R) Core(TM) i5-1145G7 @ 2.60GHz` (`x86_64`)
- **Baseline binary (`--features wam`)**: `callable-prototype/bin/baseline-mork-metta` (SHA-256 `230cd75c538745c9f1c5a16483a3b876db6a5c442b63878a50624f2df0e5fe09`)
- **Candidate binary (`--features wam`)**: `callable-prototype/bin/candidate-mork-metta` (SHA-256 `ea50a78aa5e49af260c10f4de8b904642925146f47b5579199b65f8e1fb11bdf`)
- **Source diff**: `callable-prototype/candidate.patch` (SHA-256 `0c457626ec6707c86534b0b00e54e9e08abb3daac6cdf6acf8b0acd8c410260b`; `src/wam/lower.rs`, `src/wam/mod.rs`; `src/wam/prelude.pl` unchanged)

## Implementation Summary

- Added `CallableTarget` (`BinaryOp(op)` for arity 2 and `PartialBinaryOp(op, c)` for 1-arg small-integer partial calls across pure total arithmetic builtins `+`, `-`, `*`, `min`, `max` when not redefined/imported/dynamic/macro-expanded).
- In `Lowerer::body`:
  - Inline calls whose head is a statically proven `CallableTarget` (including `$f` parameters bound inside a specialized rule and direct forms like `((+ 1) 41)`) with matching arity and non-`Atom` head lower directly through `Lowerer::body` (reusing `b_arith`).
  - Calls to static user-defined functions `(h e_0 ... e_{k-1})` check for one statically proven `CallableTarget` argument slot whose parameter variable across all equations of `(h, k)` is linear, unquoted, never shadowed/escaped/captured in quoted forms, only invoked at `target.expected_arity()`, and passed unchanged in self-recursive calls to `h`. When proven, `ensure_callable_spec` emits `{h}$call_{id}` dropping the specialized slot and rewrites matching calls (including self-recursion) to `{h}$call_{id}`.
- Runtime targets, dynamic definitions (`add-atom`/`remove-atom`), `Atom`-typed parameters, uncertain arity, and shadowed/escaping variables remain on generic `apply_p` dispatch.

## Verification

- **Unit & WAM integration tests** (`cargo test --release --locked --offline --features wam --lib wam` + `--test wam_smoke --test wam_install --test wam_metta`):
  - `wam` lib tests: 35 passed, 0 failed (includes `specializes_holbenchmark_callable_targets_and_preserves_results` and `keeps_generic_dispatch_when_target_or_arity_uncertain`).
  - `wam_install`: 2 passed; `wam_metta`: 31 passed; `wam_smoke`: 2 passed.
- **Full golden harness** (`MORK_BACKEND=wam MORK_GOLDEN_TIMEOUT_S=10 cargo test --release --locked --offline --features wam --test golden_harness -- --nocapture` with `--features wam,python-bridge,prolog-bridge`):
  - `total=103 PASS=95 FAIL=1 TIMEOUT=7 CRASH=0` (baseline `cc8207d` was `PASS=94 FAIL=1 TIMEOUT=8 CRASH=0`; `holbenchmark` moved `TIMEOUT -> PASS` with zero regressions).

## Evaluation Matrix (`callable-prototype/eval-run-1/results.tsv`)

Measured in `localhost/mork-parity:local` under `herdr-heavy` after a warmup pair using `os.wait4` (single process per sample, alternating baseline/candidate order across 3 pairs):

| Fixture | Cap | Role | Wall samples (s) | Median wall (s) | Median CPU (s) | Median peak RSS (KiB) | Verdicts |
|---|---:|---|---|---:|---:|---:|---|
| `examples/holbenchmark.metta` | 10 s | baseline | 10.040, 10.037, 10.039 | 10.039 | 9.994 | 312,336 | 3/3 TIMEOUT |
| `examples/holbenchmark.metta` | 10 s | candidate | 7.061, 7.055, 7.029 | 7.055 | 7.022 | 368,248 | 3/3 PASS |
| `examples/holbenchmark.metta` | 40 s | baseline | 19.664 | 19.664 | 19.575 | 448,872 | 1/1 PASS |
| `examples/holbenchmark.metta` | 40 s | candidate | 7.021 | 7.021 | 6.988 | 368,372 | 1/1 PASS |
| `map-generic.metta` | 10 s | baseline | 2.042, 2.035, 2.063 | 2.042 | 2.030 | 96,872 | 3/3 PASS |
| `map-generic.metta` | 10 s | candidate | 0.914, 0.903, 0.920 | 0.914 | 0.908 | 111,300 | 3/3 PASS |
| `fold-generic.metta` | 10 s | baseline | 1.691, 1.658, 1.664 | 1.664 | 1.656 | 58,616 | 3/3 PASS |
| `fold-generic.metta` | 10 s | candidate | 1.043, 1.096, 1.033 | 1.043 | 1.037 | 30,392 | 3/3 PASS |
| `apply-generic.metta` | 10 s | baseline | 1.073, 0.987, 0.974 | 0.987 | 0.980 | 32,400 | 3/3 PASS |
| `apply-generic.metta` | 10 s | candidate | 0.499, 0.473, 0.478 | 0.478 | 0.474 | 21,628 | 3/3 PASS |
| `poly-generic.metta` | 10 s | baseline | 2.055, 2.060, 2.098 | 2.060 | 2.050 | 121,884 | 3/3 PASS |
| `poly-generic.metta` | 10 s | candidate | 0.856, 0.875, 0.903 | 0.875 | 0.869 | 103,420 | 3/3 PASS |

- **Output & error parity**: Candidate stdout matched baseline (`[true]\n[true]\n[true]\n[true]` on `holbenchmark.metta` 40 s and `[true]` on all 4 probes) with empty stderr on every completed run.
- **Note on Ticket 15 runner (`diagnostics/full-profile/run.py`)**: Tested `diagnostics/full-profile/run.py` separately (`callable-prototype/ticket15-check/{plain,candidate}`) and observed `plain exit=124 wall=10052ms` and `candidate exit=0 wall=7966ms` on `holbenchmark.metta` (`[true]\n[true]\n[true]\n[true]`). Because `diagnostics/full-profile/run.py` currently supports only single `--plain`/`--instrumented` invocations (no manifest/alternating-pair mode) and records `user_time_ms: 0`, `sys_time_ms: 0`, and `peak_rss_kib: 0` inside `localhost/mork-parity:local` (where `/usr/bin/time` is absent), the 3-pair alternating matrix was captured via `callable-prototype/eval.py` using `os.wait4`.
