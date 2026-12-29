# Review and validation

Starting revision: integration `0d57d9f79fa3a27649780e55afa2f803d5b52891`, WAM-Core `36974932a0918a55357917d7b70326918d509667`.

Prior cutover gate: release suite passed; WAM golden 92/103, 3 failures, 8 timeouts, no crashes. All five benchmark outputs agreed with VM. Detailed evidence: `.scratch/wam-core-build/REVIEW.md` and `T10-benchmark.tsv`.

The serial 10-second baseline completed with `herdr-heavy python3 .scratch/wam-golden-parity/measure_baseline.py` and reproduced all 11 WAM outcomes. See `.scratch/wam-golden-parity/baseline.tsv` for the 22 rows and raw artifacts. VM `peano` passed in 8.21 s, `permutations` in 7.21 s; both WAM cases timed out. VM Python cases require the optional feature. `matespace_small` returned false on WAM and timed out on VM.

Peano growth measurements in `.scratch/wam-golden-parity/peano/report.md` show WAM K=100 at about 1.8 s and K=200 timing out twice at 10 s; VM K=200 completed in about 2.6 s. The measurements do not identify the root cause. In particular, MORK has an exact ground lookup path, so the report's full-scan hypothesis remains unverified.

## Post-cutover diagnosis

The golden harness recorded 92 WAM passes after the move to WAM-Core and MORK spaces. The isolated follow-up run reproduced three wrong results and eight timeouts. These probes test where the backends differ and where they spend time. The golden files, the 10-second limit, and the 92-pass baseline serve as the acceptance criteria for a later fix.

### 01. Release build and baseline

The original [22-run table](../../.scratch/wam-golden-parity/baseline.tsv) uses the release executable from the [cutover check](../../.scratch/wam-core-build/REVIEW.md). That check built the integration worktree with `--release --locked --features wam`, `RUSTC_BOOTSTRAP=1`, and `RUSTFLAGS="-C target-cpu=native"`. The source revision was `0d57d9f79fa3a27649780e55afa2f803d5b52891`, with WAM-Core pinned at `36974932a0918a55357917d7b70326918d509667`. The executable still contains the integration worktree path. We saved a copy before the new probes and recorded its SHA-256 and ELF build ID in [provenance.txt](../../.scratch/wam-golden-parity/diagnostics/provenance.txt). The original table predates the hash, so the historical build log and the current artifact supply different parts of the provenance.

The two VM Python exits in that table carry the harness verdict `CRASH`. Both errors report that `python-bridge` was disabled. Use the feature-enabled container run to assess Python behavior.

### 02. Matespace

| Probe | VM backend | WAM backend |
|---|---|---|
| `matespace_small`, K=1 | 4 results, order C, Z, W, M | 4 results, order C, M, W, Z |
| `matespace_small`, K=2 | Timeout | 23 results, including repeated atoms |
| `matespace_small`, K=3 | Timeout | 56 results, against the test's expected 15 |
| `matespace`, K=3 | 154 results | 133 results |
| `matespace`, K=10 | Timeout | Timeout |
| `matespace2`, K=1 | Timeout | 11 results |
| `matespacefast`, K=12 | 12,286 results in 0.384 s | 12,286 results in 1.627 s |

Separate top-level probes show the first match-order difference after `expand`. Starting from `Z`, both backends add `(M Z)` and `(W Z)`. The next match returns them in a different order. A separate `mate` probe seeded with the same three atoms adds `(C Z)` on both backends. The WAM backend also returns `()` from `add-atom` where the VM returns `true`. These probes establish observable differences and show repeated results across WAM branches at K=2. They leave open which change to evaluation order, if any, would produce 15. Ticket 46 records that 15 came from PeTTa and that the previous decision accepted the difference. A new semantics decision needs an explicit target for branch-local side effects and result multiplicity. [Reduced inputs and raw results](../../.scratch/wam-golden-parity/diagnostics/probes/matespace/results.tsv) · [Historical decision](../../.scratch/wam-core/issues/46-matespace-small-golden.md)

### 03. Space performance

`permutations` tests a conjunction of space matches. We ran the same query under `once` to request its first result and under `length (collapse ...)` to count all results. We also generated smaller inputs with the same distinctness constraints. At seven variables the VM returned a first result in 1.178 s and counted all 40,320 results in 1.211 s. WAM did not return even one result within 10 s. The original eight-variable query showed the same pattern. The VM took 8.130 s for the first result and 7.891 s for the count, with about 1 GiB peak RSS in both runs.

The compiled WAM path calls `space_match_all_`, which collects all conjunction bindings with `findall` before it yields a binding. This explains why applying `once` outside `match` does not remove the work of enumerating the conjunction. The first-result timing includes that work. A later fix should measure the work of finding bindings and of retaining them, while preserving the snapshot that prevents the template from changing the remaining matches. [Permutation fixtures and measurements](../../.scratch/wam-golden-parity/diagnostics/probes/space/results.tsv)

### 04. Compute and indexing performance

We ran each `scale` query in a fresh process after the same insert workload. All query shapes passed at 1,000 and 10,000 atoms. At 100,000 atoms, loading alone took 1.611 s on the VM backend and 4.092 s on WAM. Loading and collecting all matches took 2.275 s on VM and 5.390 s on WAM. The measured WAM query with a bound relation name took 4.122 s, while the bound-first-field query took 4.247 s. These are end-to-end timings from separate processes. They show that the insert workload already accounts for most of the time at this size. Diagnose the insert path before selecting an indexing change. [Phase measurements](../../.scratch/wam-golden-parity/diagnostics/probes/compute/results.tsv)

Peano boundary counters from a scratch instrumented build at K=150 recorded 11,476 match calls, including 11,325 ground lookups. Ground lookup and encoding took 0.071 s in total. Input conversion took 0.299 s, matching 0.441 s, and output conversion 0.448 s. The instrumented process took 4.714 s. Matching includes ground lookup, so these measurements overlap. The remaining elapsed time is outside those measured boundaries. The counters add overhead and do not identify the remaining cost. [Counter output](../../.scratch/wam-golden-parity/diagnostics/probes/peano-instrumented/peano-150-wam.stderr)

The four full-size `holbenchmark` checks passed separately on WAM in 7.8 s, 6.0 s, 1.0 s and 7.4 s. Their combined original example exceeded 10 s. A reduced `hyperpose` probe returned the cheap branch on WAM in 0.39 s while the expensive branch alone exceeded 10 s. [Corrected holbenchmark measurements](../../.scratch/wam-golden-parity/diagnostics/probes/holbenchmark/results.tsv) · [Hyperpose measurements](../../.scratch/wam-golden-parity/diagnostics/probes/hyperpose-confirm/results.tsv)

### 05. Python bridge

The existing Podman image has Python 3.13 and CPU torch. With both features enabled, the VM Python example passed. The VM torch example reached Python and failed when resolving the leading-dot method `.tolist`. Both examples returned `[false]` on WAM. The container had no NumPy and torch emitted a warning, but torch imported successfully. [Container results](../../.scratch/wam-golden-parity/diagnostics/python/out/report.md)

WAM-Core README verification: `CARGO_TARGET_DIR=/home/hi-z-k/Projects/scryer-prolog/target herdr-heavy cargo test --locked --offline --test embedding --test space_hooks` passed, with 1 embedding and 4 space-hook tests. The README remains an uncommitted draft and the full cleanup and integration gates are pending.

A source-level [VM feature inventory](../../.scratch/wam-core/vm-feature-inventory.md) was collected for the Prolog bridge and other VM capabilities. Its proposed gaps require behavioral verification.

Container verification of the current integration worktree: an isolated copy with the uncommitted Python and WAM bridge changes ran `cargo test --release --locked --offline --features wam,python-bridge,prolog-bridge --test golden_harness -- --nocapture` under `MORK_BACKEND=wam`. Result: 103 total, 92 pass, 3 fail, 8 timeout, 0 crash. Raw output is in [golden.log](../../.scratch/wam-golden-parity/verification/golden.log); the isolated [status file](../../.scratch/wam-golden-parity/verification/repo/tests/golden/STATUS-wam.md) records each case.

Feature-enabled VM/WAM comparison in the container found that the VM accepts `callPredicate not_a_predicate` as a goal and raises a Prolog existence error, while WAM raises a predicate type error. The combined probe also produced different output counts for the false `succeedsPredicate` case. These need focused follow-up before bridge parity is accepted. The same container runs the VM Python and torch examples successfully; both WAM examples still return `[false]`. [Comparison output](../../.scratch/wam-golden-parity/verification/comparison.log).

### Container and Python bridge follow-up

WAM-Core published the generic host-call API at `5a87a5c5525f77fe66385784bf067b2b6b417369`. The integration `Cargo.toml` and lockfile now point to this revision instead of `36974932a0918a55357917d7b70326918d509667`. In `localhost/mork-golden:latest`, `cargo test --release --locked --offline --features wam,python-bridge --test python_method_parity` passed (5/5). With `wam,python-bridge,prolog-bridge` enabled, `python.metta` and `torch.metta` returned `[true]` on both VM and WAM. The WAM golden harness passed its 92-case baseline gate and recorded 94/103 pass, 1 failure (`matespace_small`), 8 timeouts, and 0 crashes. The new failures/timeouts are unchanged; Python and torch moved from failures to passes. Results: [Python bridge command log](../../.scratch/wam-golden-parity/diagnostics/python-verification.log) and [per-case WAM status](../../.scratch/wam-golden-parity/diagnostics/python/out/repo/tests/golden/STATUS-wam.md).

### WAM Prolog bridge stage

The WAM now supports `assertzPredicate/1` and `retractPredicate/1` for facts and rules. Three lifecycle, missing-clause, and multi-clause tests passed; all 16 WAM lowerer tests passed, and a feature-off build check passed. These operations use Scryer's embedded Prolog database. VM error parity, `import_prolog_function`, `add-translator-rule!`, and the full `translatePredicate` surface remain open under WAM-Core ticket 55.

### WAM-Core cleanup

After review and user approval, cleanup commit `73b023c9` was pushed to `origin/wam-core`. It removes unused upstream examples, diagram tools, the WAM book, Nix packaging, a WiX installer, and typo config. CLI sources and fixtures, CI, Docker packaging, documentation generation, and clippy config remain because WAM-Core tests or workflows use them. `cargo fmt --all -- --check` and host `cargo test --locked --offline` passed (127 tests across unit, embedding, host-call, CLI and space-hook suites). The container's 11 filesystem-operation failures were environment-specific; those tests passed on the host.


The post-format focused WAM lowerer tests passed (16/16) and Python parity tests passed (5/5). The feature-off check passed. The full WAM release harness result of 94/103 passes (1 failure, 8 timeouts, 0 crashes) exceeds the unchanged 92-case ratchet; Python and torch pass on both backends. Ticket 06 validation is complete. Tickets 02 and 03 remain open pending semantics/root-cost isolation. Ticket 04 retains measured scale, benchmark and hyperpose blockers; no timeout or expected-output changes were made.

Fresh instrumented peano runs (two each at K=25, 50, 100, 150, 200) are recorded in [ticket 03](../../.scratch/wam-golden-parity/issues/03-space-performance.md). At K=150 the run took 4.67–4.80 s; matching hooks accounted for 0.44–0.45 s, confirming the dominant remaining cost is outside measured MORK matching. Both K=200 runs timed out at 10 s. The instrumentation stayed in a disposable copy.

### Post-fix verification (2026-12-04)

The safe multi-match aggregation optimization passed its three focused lowerer tests. It selects `space_match_each_` only for simple direct collapse/once templates and retains snapshot-backed matching for effectful or uncertain templates. The existing release golden case `permutations` still times out, so the performance ticket stays open.

WAM-Core commit `82d2901fbfd72a4cdb905237edfa822bfff82127` fixes recursive destruction of deep temporary match-result ASTs. It passed the full Core suite (128 tests), formatting, clippy, and an independent structural review. The integration Cargo files now pin that revision. In the Python 3.13/CPU Torch Docker image, the full WAM golden harness completed with 94/103 passes, 1 failure (`matespace_small`), 8 timeouts, and 0 crashes; Python and torch pass. The 250,000-row `q-all` stack reproducer returned `[done]` and `[true]` in 11.635 seconds including command startup. Scale's 1,000,000-row golden still exceeds the unchanged 10-second limit, but the deep-match stack crash is no longer reproduced at 250,000 rows.

The clean container dependency build initially exposed a pre-existing MORK visibility issue (`WriteResourceRequest` was crate-private while public interfaces exposed it). This machine already has a one-line local Cargo-checkout fix, dated 2026-10-14; the successful Docker verification mounted that existing Cargo cache. No MORK dependency source or repository file was changed for this workaround. Full golden log: [golden-82d2901.log](../../.scratch/wam-golden-parity/diagnostics/golden-82d2901.log); final status: [STATUS-wam-82d2901.md](../../.scratch/wam-golden-parity/diagnostics/STATUS-wam-82d2901.md); stack probe: [q-all-250000-82d2901.log](../../.scratch/wam-golden-parity/diagnostics/scale-stack/q-all-250000-82d2901.log).

Ticket 055 now has generic callable `translatePredicate` support in WAM. The lowerer preserves arithmetic forms and routes other literal-head goals through Scryer's existing `prolog_goal_term_` converter. Focused tests passed for ordered `member/2` variable bindings, failure, `append/3`, and the arithmetic example; the final Docker golden stayed at 94/103 PASS, 1 FAIL, 8 TIMEOUT, 0 CRASH. `import_prolog_function` and `add-translator-rule!` remain open pending the runtime dispatch audit.

The 1,000,000-row direct `q-all` reproducer also passes after the WAM-Core iterative-drop change: `[done]`, `[true]`, exit 0 in 41.488s. Peak RSS was not measured. This confirms the original stack crash is fixed at 1M, while the standard `scale` case remains over the 10-second gate.

Ticket 055 now also supports literal-name `import_prolog_function` for predicates already present in Scryer's runtime database. WAM pre-scans imports so statically lowered calls can invoke the predicate with an output argument; focused tests cover asserted clauses, ordered multiple solutions, string/symbol names, missing predicates, and invalid argument errors. File consultation and dynamic nonliteral import names are still unsupported, and `add-translator-rule!` remains open. The final full Docker suite passed 191 tests with 7 ignored; its golden case tally remained 94/103 PASS, 1 FAIL, 8 TIMEOUT, 0 CRASH.

### Follow-up validation: translator-rule bridge

WAM now recognizes `(add-translator-rule! NAME)` during load/eval and expands registered source equations before ordinary call lowering. Structural matching supports repeated variables and nested lists; a depth limit returns `WamError` for recursive expansion. The focused test covers nested `for` expansion inside `collapse`, result order, unregistered calls remaining data, structural matching, invalid names, and recursion. It passed 1/1; scoped rustfmt and `git diff --check` passed.

The full release suite then passed inside `localhost/mork-parity:local` with `wam,python-bridge,prolog-bridge`: 192 passed, 7 ignored, 0 failed. The golden harness reports 94/103 (1 fail, 8 timeouts, 0 crashes), with Python and torch passing. Full log: [integration-full-add-translator.log](../../.scratch/wam-golden-parity/diagnostics/integration-full-add-translator.log). The separate parity image verified Python 3.13, CPU torch, NumPy, and SWI-Prolog; no user-owned Docker files were changed.

### Prolog file and MeTTa library import parity (2026-12-04)

WAM now handles literal MeTTa library/direct `.metta` imports and the Prolog library example's file bridge. `callPredicate` maps Scryer's `loader:consult/1` and `loader:use_module/1` while converting MeTTa string paths to atoms. The shared `lib_zar.pl` checks SWI's argv flag and falls back to Scryer's `os:argv/1`; WAM loads `library(os)` at initialization.

The focused import/consult test passed 1/1. In the parity container, `examples/prolog_lib_zar.metta` returned `[True]`, `[True, True]`, `[true]` on WAM (import, two imported functions, count assertion) and `true`, `true` on VM. The final Docker release suite passed 194 tests, 7 ignored, 0 failed; the WAM golden ratchet remained 94/103 pass, 1 fail, 8 timeouts, 0 crashes. Exact logs: [focused test](../../.scratch/wam-golden-parity/diagnostics/wam-prolog-import-focused.log), [example run](../../.scratch/wam-golden-parity/diagnostics/prolog-lib-zar-e2e.log), and [full suite](../../.scratch/wam-golden-parity/diagnostics/integration-final-prolog-import.log).

The follow-up Peano profile is now recorded in [ticket 03](../../.scratch/wam-golden-parity/issues/03-space-performance.md). At K=150, input conversion, MORK matching, and output conversion totaled about 1.38 s of 5.50 s wall time; roughly 4.13 s remained in WAM/Scryer execution outside the storage hook. The unary match path does not use `space_match_all_`. With reduced permutations growth and this Peano residual measured, the performance ticket's measurement phase is complete; no safe semantics-preserving optimization was established by these measurements.
