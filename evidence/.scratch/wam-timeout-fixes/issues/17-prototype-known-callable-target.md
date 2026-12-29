# 17 — Prototype dispatch for statically known callable targets
Status: complete (timeout gate met)

Use an isolated app checkout. In src/wam/lower.rs, inspect the callable lowering path and specialize one statically proven target and arity used by Holbenchmark. Use the existing direct call path where it preserves argument evaluation and recursion. Keep generic dispatch for runtime targets, uncertain arity, and cases where error or effect ordering is unclear. Change src/wam/prelude.pl only if the prototype needs an internal dispatch helper.

The historical source rewrite reduced Holbenchmark from 26.297 s to 9.353 s and had mixed results at the 10 s cap. That warrants a prototype on the original input. Use ticket 15 to capture three alternating baseline/candidate pairs for unchanged Holbenchmark and the four callable probes. Check ordered outputs and errors against baseline. Report RSS, elapsed time and 10 s verdicts. Require three successful original-fixture runs under the cap with matching outputs before calling this a timeout fix. Record the result even if the prototype misses the gate.

## Prototype result (2026-12-06)

- Isolated clean checkout of app `cc8207d` with WAM-Core `82d2901` in `../callable-prototype-repo/` (pre-existing edits in `../active/` and files in `../diagnostics/full-profile/` preserved untouched).
- Specialized statically proven pure arithmetic callable targets (`BinaryOp` arity 2 such as `+`, and `PartialBinaryOp` arity 1 with small int constant such as `(+ 1)`) in `src/wam/lower.rs` and `src/wam/mod.rs` (`src/wam/prelude.pl` unchanged). Generic `apply_p` dispatch is preserved for runtime targets, dynamic definitions, `Atom`-typed arguments, uncertain arity, and escaping/shadowed variables.
- Unchanged `examples/holbenchmark.metta` passed **3/3 runs under the 10 s cap** (`7.061 s`, `7.055 s`, `7.029 s` wall; median `7.055 s`, median peak RSS `368,248 KiB`), compared against 3/3 baseline `TIMEOUT` at 10 s and `19.664 s` (`448,872 KiB` RSS) at 40 s, with matching `[true]`×4 outputs.
- All four callable probes (`map-generic`, `fold-generic`, `apply-generic`, `poly-generic`) passed 3/3 alternating pairs with matching `[true]` outputs and 1.58×–2.37× median wall speedup (`0.914 s`, `1.043 s`, `0.478 s`, `0.875 s`).
- Full golden suite (`MORK_BACKEND=wam MORK_GOLDEN_TIMEOUT_S=10`, features `wam,python-bridge,prolog-bridge`): `PASS=95 FAIL=1 TIMEOUT=7 CRASH=0` (up from `94/1/8/0`; `holbenchmark` moved `TIMEOUT -> PASS`).
- Full provenance, alternating raw telemetry, and patch: [REPORT.md](../callable-prototype/REPORT.md), [results.tsv](../callable-prototype/eval-run-1/results.tsv), [candidate.patch](../callable-prototype/candidate.patch).
- Note: `diagnostics/full-profile/run.py` was verified on single `--plain`/`--instrumented` runs of `holbenchmark.metta` (`exit=124 wall=10052ms` vs `exit=0 wall=7966ms`), while `callable-prototype/eval.py` captured the 3-pair alternating matrix with `os.wait4` wall/user/sys/RSS metrics because `diagnostics/full-profile/run.py` lacks manifest/alternating-pair mode and reports `user_time_ms=0`, `sys_time_ms=0`, `peak_rss_kib=0` inside `localhost/mork-parity:local`.

## Implementation handoff

The isolated candidate met the timing gate. Use the measured patch above as the starting point for implementation review. The deliverable touches lower.rs and mod.rs because specialization state crosses install and eval. Review those two files before integrating. Verify generic fallback for runtime and uncertain arity calls, redefinitions across installs, Rule atom changes, and evaluation order and errors. Re-run focused WAM tests and the 10 s golden harness on the integration checkout. Retain the three-run gate on unchanged Holbenchmark. The recorded result establishes prototype performance. Production integration and independent review remain open.
