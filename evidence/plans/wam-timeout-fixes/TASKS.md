# Tasks

- [x] T10 + T13 (Antigravity): evaluated on pinned checkout `.scratch/wam-timeout-fixes/active`; no additional edits justified by evidence and allowed file scope. Existing candidate diffs preserved. Tests passed: lib 34, wam_metta 31, golden harness unit tests 2.
- [x] T11 + T12 + T14 (OpenCode Nemotron 3.5 Lightning Free): evaluated on the pinned checkout; no additional edits made because the required counter-based and paired measurements were not available to justify safe optimizations.
- [x] Lead integration: reviewed all pinned checkout diffs, verified no new agent edits, ran the pinned release golden harness in the parity container, and recorded remaining failures/timeouts in `REVIEW.md`.
- [x] Profiling research (OpenCode Nemotron 3.5 Lightning Free): recorded ticket 10–14 timings, prior probe evidence, limits, and next measurement decisions in `.scratch/wam-timeout-fixes/PROFILING-10-14.md`. Review found that the samples describe the pre-existing dirty candidate worktree, not a clean pinned baseline; exact shell invocations/raw outputs for the new runs were not retained.
- [ ] Lead integration: review diffs, check no unrelated files changed, run applicable verification, and complete `REVIEW.md`.

The completed timing survey is preliminary. Full profiling remains open.

- [ ] Ticket 15: repair the capture harness and verify actual success and timeout samples.
- [ ] Ticket 16: phase instrumentation and full matrix, with an independent capture path.
- [x] Ticket 17: isolated known callable target prototype met the timing gate (3/3, median 7.055 s).
- [ ] Review the ticket 17 patch and verify on the integration checkout.
