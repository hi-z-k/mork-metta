# Review

## What changed

Antigravity evaluated tickets 10 and 13 on application `cc8207d` with WAM-Core `82d2901`. OpenCode evaluated tickets 11, 12, and 14 on the same pins. Neither implementer added code: ticket 10 requires the WAM-Core hook and lowering/prelude seam; ticket 13's adapter cost is too small to explain the large fixture gaps; tickets 11, 12, and 14 still need the ticket-required counters and paired measurements before safe code changes can be justified. The pre-existing five-file prototype diff remains untouched. A concurrent golden run also modified `tests/golden/STATUS-vm.md`; preserve that change.

## Test results

Verification from the pinned checkout:

- `RUSTC_BOOTSTRAP=1 RUSTFLAGS="-C target-cpu=native" cargo test --lib --features wam -- mork_space` — 4 passed.
- `RUSTC_BOOTSTRAP=1 RUSTFLAGS="-C target-cpu=native" cargo test --lib --features wam` — 34 passed.
- `RUSTC_BOOTSTRAP=1 RUSTFLAGS="-C target-cpu=native" cargo test --test wam_metta --features wam` — 31 passed.
- `RUSTC_BOOTSTRAP=1 RUSTFLAGS="-C target-cpu=native" cargo test --features wam --test golden_harness -- tests::` — 2 passed.
- `git diff --check` — clean.
- `herdr-heavy podman run --rm -v /home/hi-z-k/Projects/mork-metta/.scratch/wam-timeout-fixes/active:/work -v /home/hi-z-k/.cargo/registry:/root/.cargo/registry:ro -v /home/hi-z-k/.cargo/git:/root/.cargo/git:ro -v mork-golden-target:/work/target-docker:Z -w /work -e CARGO_TARGET_DIR=/work/target-docker -e RUSTC_BOOTSTRAP=1 -e 'RUSTFLAGS=-C target-cpu=native' -e PYO3_PYTHON=/opt/venv/bin/python -e PYTHONPATH=/opt/venv/lib/python3.13/site-packages -e MORK_BACKEND=wam localhost/mork-parity:local cargo test --release --locked --offline --features wam,python-bridge,prolog-bridge --test golden_harness -- --nocapture` — exit 0, 3 passed in 34.23 s; golden verdict `103 total | 94 PASS | 1 FAIL | 8 TIMEOUT | 0 CRASH`.

The host-side release build with bridge features failed before tests because system Python 3.14 exceeds PyO3 0.23.5's maximum 3.13. The pinned parity container supplied Python 3.13 and completed the run. OpenCode's concurrent debug run reported lower counts (74 pass, 11 timeout, 7 crash); the isolated release run under `herdr-heavy` is the reviewed baseline. The tracked WAM status file agrees with the release verdict.

Ticket 10's fast existence check requires an expanded WAM-Core hook and lowering/prelude changes. The existing combined prototype showed no consistent Peano K=150 speedup (5.241 s mean baseline vs 5.295 s prototype). Ticket 13's adapter savings are too small relative to the remaining Scale/Matespacefast runtime; the relevant path is dominated by Prolog/WAM-Core work outside the allowed adapter files.

## Open risks

No timeout was fixed by this pass. The pinned release baseline still has 8 timeouts (`holbenchmark`, `hyperpose_primes`, `matespace`, `matespace2`, `matespacefast`, `peano`, `permutations`, `scale`) and 1 failure. Ticket 10 remains blocked on a broader WAM-Core + lowering/prelude seam; ticket 13's measured adapter work is not the dominant timeout cost. Tickets 11, 12, and 14 remain open pending their specified instrumentation and paired profiling. The working tree contains pre-existing prototype diffs and a concurrent VM golden status edit; they were preserved.
