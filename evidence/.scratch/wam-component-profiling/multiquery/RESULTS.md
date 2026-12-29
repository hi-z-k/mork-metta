# Matched multi-answer probe results (historical WAM / current WAM / VM)

Date: 2026-12-10 (local run)
Scope: exploratory, small-sample process-level timing. NOT confirmatory.

## Goal / contract
- Probes selected from `.scratch/wam-component-profiling/COMPONENTS.md` multi-answer/unification rows (collapse/superpose, match multi-answer, empty, nested, two-query file).
- Before comparing, each probe was run on all three roles and exact answer count, ordering, and duplicates were checked independently.
- Only cases with semantically equivalent answers across all 3 roles were timed.
- Mismatched/unsupported-for-comparison cases are documented and excluded (no speed ratio).

## Binaries / roles (container-executed)
- historical_wam: `.scratch/wam-timeout-fixes/implementation-pass/logs/history-a-binary --wam`
  - sha256: see `artifacts/probe_results.json` / `artifacts_timed/run_meta.json`
- current_wam: `.scratch/wam-core/benchmark-63/bin/mork-metta --wam`
- vm: `.scratch/wam-core/benchmark-63/bin/mork-metta`
- Container: `localhost/mork-parity@sha256:794a6fce4f471efeafdfa5a1408b145f628fa1d5ad00b84b1b9c7c7027d9487f`
- Current WAM/VM binary cannot run on host directly (missing libpython3.13.so.1.0); all 3 roles executed in container for consistency.
- Pinned current_wam/vm provenance (verified from the build record, not guessed): the binary is built from application revision `eec065f` on branch `t3/fix-wam-load-temp-collisions`, with `wam-core 0.10.0` at `82d2901` and MORK at `47694d1a`. This is the **pinned stack branch**, not the workspace HEAD (`943eb5f`, branch `feat/wam-core`), whose `--wam` backend is a newer Scryer-lowering path and was **not** what these runs executed. See [PROTOCOL.md](../../wam-core/benchmark-63/PROTOCOL.md) and [provenance.json](artifacts-v2/probes-20261210T045146Z/provenance.json).

## Commands (repro)
Verification (all probes, raw outputs captured):
```sh
podman run --rm -v "$PWD:/project:ro" -w /project \
  localhost/mork-parity@sha256:794a6fce4f471efeafdfa5a1408b145f628fa1d5ad00b84b1b9c7c7027d9487f \
  python3 - <<'PY'  # see /tmp/run_mq.py pattern in session; emitted artifacts/probe_results.json
...
PY
```
Timed equivalent-only benchmark (1 warmup + 5 measured, fresh process per sample):
```sh
podman run --rm -v "$PWD:/project:ro" -v "$PWD/.scratch/wam-component-profiling/multiquery:/out" -w /project \
  localhost/mork-parity@sha256:794a6fce4f471efeafdfa5a1408b145f628fa1d5ad00b84b1b9c7c7027d9487f \
  python3 /project/.scratch/wam-component-profiling/multiquery/run.py --out /out/artifacts_timed --iterations 5 --warmup 1
```

## Artifacts
- Probes: `.scratch/wam-component-profiling/multiquery/probes/*.metta` (7 original + 2 nodup probes)
- Verification run (all probes): `.scratch/wam-component-profiling/multiquery/artifacts/probe_results.json`
- Verification check: `.scratch/wam-component-profiling/multiquery/artifacts/verification.json`
- Verification summary: `.scratch/wam-component-profiling/multiquery/artifacts/summary.json`
- Raw log: `.scratch/wam-component-profiling/multiquery/artifacts/run_log_raw.txt`
- Timed run (equivalent cases only): `.scratch/wam-component-profiling/multiquery/artifacts_timed/timing_results.json`
- Timed summary: `.scratch/wam-component-profiling/multiquery/artifacts_timed/timing_summary.json`
- Runner: `.scratch/wam-component-profiling/multiquery/run.py`

## Verification findings (before timing)

### Equivalent (used for timing) — exact lines matched expected per role
| case | semantic answers | historical_wam | current_wam | vm |
|---|---|---|---|---|
| 01_superpose_dup | [1,2,2,3] (order+dups) | `[(1 2 2 3)]` | `[(1 2 2 3)]` | `(1 2 2 3)` |
| 04_superpose_order | [z,a,z,m,a] (order+dups) | `[(z a z m a)]` | `[(z a z m a)]` | `(z a z m a)` |
| 05_empty | [] (1 collapsed empty) | `[()]` | `[()]` | `()` |
| 06_nested | [(r a),(r b)] | `[((r a) (r b))]` | `[((r a) (r b))]` | `((r a) (r b))` |
| 07_two_queries | [x,y] then [z] | `[(x y)]` / `[(z)]` | `[(x y)]` / `[(z)]` | `(x y)` / `(z)` |

All 21 checks passed (7 probes x 3 roles).

### NOT equivalent / excluded (documented, not timed)
| case | historical_wam | current_wam | vm | reason |
|---|---|---|---|---|
| 02 collapse(match) dup in space | `[(a b b c)]` (4, dup+order) | `[(a b c)]` (3) | `(a c b)` (3) | not equal; see verified semantics below |
| 03 match multi no-collapse dup | `[a, b, b, c]` (4 answers) | `[a, b, c]` (3) | `a` (only first answer) | count+format mismatch; VM bare match prints first only |
| 02b collapse(match) no-dup | `[(a b c)]` | `[(a b c)]` | `(a c b)` | not order-equal (see below) |
| 03b match multi no-collapse no-dup | `[a, b, c]` | `[a, b, c]` | `a` | VM bare match prints first only |

Probe 03 normalization (semantic): historical `[a,b,b,c]`, current_wam `[a,b,c]`, vm `[a]` — not comparable.

## Verified space-match semantics (duplicates and ordering)

The values below were independently re-checked against the recorded raw evidence (not inferred from the runner summary): [probe_results.json](artifacts/probe_results.json) (`results` + `extra_nodup_probes`, raw `lines`/exit per role), [verification.json](artifacts/verification.json) / [summary.json](artifacts/summary.json) (21 checks, 7 probes × 3 roles), [run_log_raw.txt](artifacts/run_log_raw.txt), and the separate exploratory run [exploratory-20261210/mq_all.jsonl](exploratory-20261210/mq_all.jsonl). The exploratory run agrees on the same 02/03 outputs.

Observed (duplicate space facts: `(= (p) a) (= (p) b) (= (p) b) (= (p) c)`):

- historical WAM: `[(a b b c)]` (collapse, probe 02) and `[a, b, b, c]` (bare match, probe 03) — duplicate plain facts are retained.
- pinned current WAM (`eec065f`, WAM-Core + MORK): `[(a b c)]` (collapse) and `[a, b, c]` (bare match) — the duplicate `b` is absent.
- VM (same `eec065f` binary, default backend): collapse prints `(a c b)`; bare match prints only `a`.

Observed (no-duplicate control: `(= (p) a) (= (p) b) (= (p) c)`, `extra_nodup_probes` in `probe_results.json`; outside the 21-check `verification.json`):

- historical/current WAM collapse: `[(a b c)]` (02b); bare match: `[a, b, c]` (03b).
- VM collapse: `(a c b)` (02b, reordered vs source); bare match: `a` (03b, first answer only).

What this does and does not mean:

- **Storage dedup, not a proven clause-evaluation difference.** The `a b b c` vs `a b c` difference is consistent with *space storage/dedup* behavior: the historical backend appends facts to its native store (`$sp_add`) and enumerates insertion order, so the two identical `(= (p) b)` facts both survive; the pinned current backend stores facts in a MORK trie, whose insert collapses identical atoms, so `b` appears once. The `match &self (= (p) $x) $x` probes read equations as data from space storage on both backends; they do **not** exercise the Prolog clause/generator path. Do not read the current result as "current WAM evaluates duplicate clauses differently".
- **VM bare CLI prints first; VM collapse enumerates.** The VM is the same pinned binary with the default (`non---wam`) evaluator. Bare `match` prints only the first answer (`a`) for both the dup and no-dup probes, while `collapse` over the same match enumerates multiple values (`(a c b)` for 02/02b, `(r a) (r b)` for 06). So "VM returns one answer" is a CLI bare-match answer-printing behavior, not evidence that the evaluator produced only one answer.
- **No proven order guarantee.** `a c b` is the observed VM collapse enumeration order; it is neither source order (`a b c`) nor sorted, and no probe here demonstrates a stable or specified order. Likewise the WAM `a b c` ordering is not established as a contract. These probes must not be used to claim a cross-role ordering guarantee.
- **Scope caveat.** These are tiny whole-process probes (0–5 answers, 1–2 queries) with exact-line oracles. They justify excluding mismatched cases from cross-role speed ratios; they do not define full MeTTa match/collapse semantics.

All 21 checks in [verification.json](artifacts/verification.json) passed (7 probes × 3 roles); equivalent probes for timing are the five with matching answer count/order/duplicates. The 02b/03b no-dup controls are recorded as raw evidence in `probe_results.json` but are not counted in that 21-check summary.

## Timed numerical findings (equivalent cases only, 5 measured runs, 1 warmup, fresh process each)
All measured runs correct (75/75 = 5 cases * 3 roles * 5 iters).

| case | historical_wam median (s) | current_wam median (s) | vm median (s) | min/max (h,c,v) |
|---|---:|---:|---:|---|
| superpose_dup_4 | 0.3756 | 0.3636 | 0.00842 | h 0.330-0.420 / c 0.351-0.384 / v 0.00767-0.01063 |
| superpose_order_dup_5 | 0.3373 | 0.3789 | 0.00818 | h 0.318-0.361 / c 0.356-0.411 / v 0.00803-0.01186 |
| collapse_empty | 0.3222 | 0.3625 | 0.00801 | h 0.315-0.390 / c 0.357-0.406 / v 0.00774-0.00979 |
| collapse_match_nested_2 | 0.3787 | 0.4093 | 0.01017 | h 0.328-0.460 / c 0.348-0.451 / v 0.00743-0.02236 |
| two_collapse_queries | 0.3652 | 0.3839 | 0.00867 | h 0.332-0.417 / c 0.346-0.461 / v 0.00744-0.02139 |

Observations (exploratory only): VM is ~40-45x faster than WAM roles on these tiny multi-answer probes; historical/current WAM are in same ~0.32-0.41s median range. These are whole-process cold-start timings dominated by startup/init (consistent with COMPONENTS.md / callgrind-02 evidence showing WAM init dominates small workloads). Do not interpret as eval-only speedup.

## Limitations
- Not confirmatory: 1 warmup + 5 measured samples, no CPU isolation/pinning, no load control, no balanced ordering beyond fixed loop.
- Whole-process wall time only (startup + load + eval + teardown). No phase isolation; WAM init known to dominate small cases.
- Container image same for all roles but build provenance differs: historical binary flags/features not fully recorded (COMPONENTS.md). Current binary is benchmark-63 binary (python/prolog-bridge capable) running in parity image.
- VM/current binaries require container (libpython3.13). Historical ran on host for initial smoke but verification/timing used container for all.
- Small answer sets (0-5 answers, 1-2 queries). No large-N multi-answer stress.
- `match` multi-answer semantics differ by role: current WAM drops duplicates in space-match results; VM returns only first answer for bare match and reorders collapsed match results. These were excluded, not "fixed".
- Did not run under herdr-heavy (runs were short podman invocations; ~90s total). No other jobs were started/killed; existing heavy jobs observed running (`podman build` callgrind-3way, baseline-run waiting on herdr-heavy lock) were not interfered with.
- No CPU affinity set, no hyperfine/criterion, no Callgrind/perf stat. For instruction-level attribution see existing `.scratch/wam-core/benchmark-63/callgrind-02/REPORT.md`.
