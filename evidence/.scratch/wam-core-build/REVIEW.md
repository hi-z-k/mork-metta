# Standalone WAM-Core library review

Worktree: `/home/hi-z-k/Projects/WAM-Core`, branch `wam-core` at upstream base `47f2c4e7` plus local changes.

The Cargo package is `wam-core`. A host imports `wam_core`. The existing builder, callback, and query APIs provide the first embedding path. The CLI and Debian package retain the `scryer-prolog` name.

Checks passed:

- `cargo fmt --all -- --check`
- `git diff --check`
- `CARGO_TARGET_DIR=../scryer-prolog/target herdr-heavy cargo test --locked --offline --test embedding`
- `CARGO_TARGET_DIR=../scryer-prolog/target herdr-heavy cargo clippy --locked --offline --all-targets --all-features -- -D warnings`
- Herdr OpenCode helper independently verified the diff and Cargo target names with `cargo metadata --locked --offline --no-deps --format-version 1`.
- `CARGO_TARGET_DIR=../scryer-prolog/target herdr-heavy cargo doc --locked --offline --no-deps`
- `CARGO_TARGET_DIR=../scryer-prolog/target herdr-heavy cargo test --locked --offline` — 114 passed, 0 failed.

## Typed space hooks

- Existing compatibility hooks passed both tests. Herdr applied the typed API and both hook tests passed again with `CARGO_TARGET_DIR=/home/hi-z-k/Projects/scryer-prolog/target herdr-heavy cargo test --locked --offline --test space_hooks`.
- The implementer reported `CARGO_TARGET_DIR=/home/hi-z-k/Projects/scryer-prolog/target herdr-heavy cargo test --locked --offline` exited 0 with 122 passed and 0 failed after typed hooks; no test process remained when checked. This predates the pending error-propagation fix.
- Lead review found that `sp_hadd` and `sp_hmatch` discard callback errors as ordinary failure. Fix and regression tests are pending before cutover.
- Decimal parity fails: `target/release/mork-metta .scratch/wam-core-build/decimal-parity.metta` returned `(1.234567890123456789)`, while the same command with `--wam` returned `[(1.2345678901234567)]` (both exit 0). The file stores `(p 1.234567890123456789)` and matches its value. WAM conversion through f64 loses precision; fix and regression coverage are pending.
- The hook exception fix passed the complete standalone gate: `CARGO_TARGET_DIR=/home/hi-z-k/Projects/scryer-prolog/target herdr-heavy bash -c 'cargo fmt --all -- --check && git diff --check && git diff --cached --check && cargo clippy --locked --offline --all-targets --all-features -- -D warnings && cargo doc --locked --offline --no-deps && cargo test --locked --offline'`, exit 0, 124 tests passed. Published core commit `36974932a0918a55357917d7b70326918d509667`; remote `master`, `mork-hooks`, and `mork-metta-patches` were verified before cutover.
- Decimal representation fix passed `CARGO_TARGET_DIR=/home/hi-z-k/Projects/mork-metta/target RUSTC_BOOTSTRAP=1 RUSTFLAGS="-C target-cpu=native" herdr-heavy cargo test --release --locked --offline --features wam --test wam_metta`: 29 passed. Scientific notation review remains in progress.

- The Herdr OpenCode helper verified the backup commits `7fd9c12f` and `c56b673a`, and the legacy backend reference `f1207fcd`. Both the minimum pass count and the per-file ratchet have 92 entries.

## MORK adapter

- Herdr verified the same ordered bindings `((1 plum) (2 pear))` as the VM, using `CARGO_TARGET_DIR=/home/hi-z-k/Projects/mork-metta/target RUSTC_BOOTSTRAP=1 RUSTFLAGS="-C target-cpu=native" herdr-heavy cargo test --release --locked --offline --features wam --test wam_metta mork_match_keeps_vm_binding_order`. The patched backend returned the reverse order for the same input.

## Parity

The OpenCode helper ran the release WAM suite after adding the parity test. It reported 26 passes and one failure. The WAM returned only `(1)` after removing a conjunct's second answer during enumeration. The VM returned the full snapshot `(1 2)`. The implementer is applying the lead's fix to snapshot the whole conjunction before evaluating its template.

The Herdr implementer applied the fix. All 27 WAM tests passed with `CARGO_TARGET_DIR=/home/hi-z-k/Projects/mork-metta/target RUSTC_BOOTSTRAP=1 RUSTFLAGS="-C target-cpu=native" herdr-heavy cargo test --release --locked --offline --features wam --test wam_metta`.

## Release verification

- Final pinned revision: WAM-Core `36974932a0918a55357917d7b70326918d509667`; integration `0d57d9f79fa3a27649780e55afa2f803d5b52891`. Both branches were pushed and verified; WAM-Core default is `wam-core`, with `master`, `mork-hooks`, and `mork-metta-patches` preserved remotely.
- Final combined check: `herdr-heavy bash -c 'bash /home/hi-z-k/Projects/mork-metta/.scratch/wam-core-build/T05-check.sh && python /home/hi-z-k/Projects/mork-metta/.scratch/wam-core-build/benchmark-release.py /home/hi-z-k/Projects/mork-metta/target/release/mork-metta /home/hi-z-k/Projects/mork-metta-wam-integration > /home/hi-z-k/Projects/mork-metta/.scratch/wam-core-build/T10-benchmark.tsv && cat /home/hi-z-k/Projects/mork-metta/.scratch/wam-core-build/T10-benchmark.tsv'` exited 0. Release tests passed, including 31 WAM parity tests; golden 92 pass, 3 fail, 8 timeout, 0 crash. All five benchmark outputs matched; see `T10-benchmark.tsv`.
- The temporary Peano timeout was caused by evaluating a pattern subcall before constraining its output. Splitting number-binding and call goals restored the original ordering; `invertpeanoplus` passed within the existing timeout and the golden ratchet passed.

- The Herdr OpenCode helper ran `herdr-heavy bash .scratch/wam-core-build/T04-check.sh`. The WAM golden results matched the historical report exactly: 92 pass, 3 fail, 8 timeouts and zero crashes. All 92 required cases passed.
- See [benchmark measurements](T04-benchmark.tsv). One release executable, four Rayon threads, one warm-up and six measured runs per input and backend. Times are medians and RSS is the maximum of the measured peaks. All five outputs matched after normalizing the CLI solution wrappers.
