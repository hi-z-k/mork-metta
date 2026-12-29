# Ticket 16 — Full WAM Phase-Profiling Matrix Report (Tickets 10–14)

## 1. Provenance, Isolation, and Reproduction Commands

All builds and runs executed in isolated checkouts inside the parity container under `herdr-heavy`, leaving the main working checkout and `run.py` untouched.

- **Container image**: `localhost/mork-parity:local` (`bd7e7bc9ead05606fc0b066684904e836f6b963ac2fce7ecb4bbb7a5b5e020b7`)
- **Toolchain & flags**: `rustc 1.98.0 (88d9e12ae 2026-08-18)`, `RUSTC_BOOTSTRAP=1`, `RUSTFLAGS="-C target-cpu=native"`, `--release --features wam` (`--locked --offline` for plain; `--offline` for instrumented)
- **CPU / architecture**: `11th Gen Intel(R) Core(TM) i5-1145G7 @ 2.60GHz` (`x86_64`)
- **Pinned revisions**: app `cc8207d99963e7df27ca7601e67c9ee8a59efa97`, WAM-Core `82d2901fbfd72a4cdb905237edfa822bfff82127`
- **Plain binary**: [plain-mork-metta](file:///home/hi-z-k/Projects/mork-metta/.scratch/wam-timeout-fixes/diagnostics/full-profile/bin/plain-mork-metta) (SHA-256 `121bf836465628272c3c4831d7664a302c9954260ab5886a950c8fecad13229b`, build log [build-plain.log](file:///home/hi-z-k/Projects/mork-metta/.scratch/wam-timeout-fixes/diagnostics/full-profile/build-plain.log))
- **Instrumented binary**: [inst-mork-metta](file:///home/hi-z-k/Projects/mork-metta/.scratch/wam-timeout-fixes/diagnostics/full-profile/bin/inst-mork-metta) (SHA-256 `119d0530cc1799e968636bac02487b2abdd28eeb381027868959e41dbd4b5567`, build log [build-inst.log](file:///home/hi-z-k/Projects/mork-metta/.scratch/wam-timeout-fixes/diagnostics/full-profile/build-inst.log))
- **Source patches & provenance**:
  - [app-inst.patch](file:///home/hi-z-k/Projects/mork-metta/.scratch/wam-timeout-fixes/diagnostics/full-profile/patches/app-inst.patch) (SHA-256 `6c3a9d085024fd5e407ac1b4c6877f1474443e6a5e213770bbd4d613b403552d`)
  - [wam-core-inst.patch](file:///home/hi-z-k/Projects/mork-metta/.scratch/wam-timeout-fixes/diagnostics/full-profile/patches/wam-core-inst.patch) (SHA-256 `a7f18b290e257cb1f23869a13ce1be585a20a0fd0dbe1a5b1b2ae8faa4b15704`)
  - [provenance.json](file:///home/hi-z-k/Projects/mork-metta/.scratch/wam-timeout-fixes/diagnostics/full-profile/provenance.json)
- **Runner & manifests**:
  - [run-matrix.py](file:///home/hi-z-k/Projects/mork-metta/.scratch/wam-timeout-fixes/diagnostics/full-profile/run-matrix.py) (uses single-child `timeout` + `os.wait4`; [run.py](file:///home/hi-z-k/Projects/mork-metta/.scratch/wam-timeout-fixes/diagnostics/full-profile/run.py) was not modified)
  - [probe-manifest.json](file:///home/hi-z-k/Projects/mork-metta/.scratch/wam-timeout-fixes/diagnostics/full-profile/probe-manifest.json) (7 fixtures, 1 pair each)
  - [matrix-manifest.json](file:///home/hi-z-k/Projects/mork-metta/.scratch/wam-timeout-fixes/diagnostics/full-profile/matrix-manifest.json) (47 fixtures, 3 alternating pairs each + 2 warmup runs = 284 total child runs)
- **Raw run directories**:
  - Pre-fix failed probe (preserved): [probe-run-1/results.tsv](file:///home/hi-z-k/Projects/mork-metta/.scratch/wam-timeout-fixes/diagnostics/full-profile/probe-run-1/results.tsv) (failed `consult_module_string` on `prelude.pl:160` due to unparenthesized `F == '+'` operator atom)
  - Validated reduced probe: [probe-run-2/results.tsv](file:///home/hi-z-k/Projects/mork-metta/.scratch/wam-timeout-fixes/diagnostics/full-profile/probe-run-2/results.tsv), [probe-run-2/results.json](file:///home/hi-z-k/Projects/mork-metta/.scratch/wam-timeout-fixes/diagnostics/full-profile/probe-run-2/results.json), [probe-run-2/raw](file:///home/hi-z-k/Projects/mork-metta/.scratch/wam-timeout-fixes/diagnostics/full-profile/probe-run-2/raw)
  - Full profile matrix: [matrix-run-1/results.tsv](file:///home/hi-z-k/Projects/mork-metta/.scratch/wam-timeout-fixes/diagnostics/full-profile/matrix-run-1/results.tsv), [matrix-run-1/results.json](file:///home/hi-z-k/Projects/mork-metta/.scratch/wam-timeout-fixes/diagnostics/full-profile/matrix-run-1/results.json), [matrix-run-1/raw](file:///home/hi-z-k/Projects/mork-metta/.scratch/wam-timeout-fixes/diagnostics/full-profile/matrix-run-1/raw)

### Exact Reproduction Commands

**Instrumented build & WAM unit verification** (`33 passed; 0 failed`):
```bash
FP=/home/hi-z-k/Projects/mork-metta/.scratch/wam-timeout-fixes/diagnostics/full-profile
herdr-heavy podman run --rm \
  -v "$HOME/.cargo:/cargo" \
  -v "$FP/checkouts:/checkouts" \
  -v "$FP/target-inst:/target-inst" \
  -e CARGO_HOME=/cargo \
  -e CARGO_TARGET_DIR=/target-inst \
  -e RUSTFLAGS="-C target-cpu=native" \
  -w /checkouts/app-inst \
  localhost/mork-parity:local \
  cargo test --release --offline --features wam --lib wam

herdr-heavy podman run --rm \
  -v "$HOME/.cargo:/cargo" \
  -v "$FP/checkouts:/checkouts" \
  -v "$FP/target-inst:/target-inst" \
  -e CARGO_HOME=/cargo \
  -e CARGO_TARGET_DIR=/target-inst \
  -e RUSTFLAGS="-C target-cpu=native" \
  -w /checkouts/app-inst \
  localhost/mork-parity:local \
  cargo build --release --offline --features wam 2>&1 | tee "$FP/build-inst.log"
cp -f "$FP/target-inst/release/mork-metta" "$FP/bin/inst-mork-metta"
```

**Reduced probe (`probe-run-2`)**:
```bash
FP=/home/hi-z-k/Projects/mork-metta/.scratch/wam-timeout-fixes/diagnostics/full-profile
herdr-heavy podman run --rm \
  -v "$FP:$FP" \
  -e RUSTFLAGS="-C target-cpu=native" \
  -w "$FP" \
  localhost/mork-parity:local \
  python3 "$FP/run-matrix.py" \
    --plain "$FP/bin/plain-mork-metta" \
    --instrumented "$FP/bin/inst-mork-metta" \
    --manifest "$FP/probe-manifest.json" \
    --output-dir "$FP/probe-run-2" \
    --provenance "$FP/provenance.json"
```

**Full matrix (`matrix-run-1`)**:
```bash
FP=/home/hi-z-k/Projects/mork-metta/.scratch/wam-timeout-fixes/diagnostics/full-profile
herdr-heavy podman run --rm \
  -v "$FP:$FP" \
  -e RUSTFLAGS="-C target-cpu=native" \
  -w "$FP" \
  localhost/mork-parity:local \
  python3 "$FP/run-matrix.py" \
    --plain "$FP/bin/plain-mork-metta" \
    --instrumented "$FP/bin/inst-mork-metta" \
    --manifest "$FP/matrix-manifest.json" \
    --output-dir "$FP/matrix-run-1" \
    --provenance "$FP/provenance.json"
```

---

## 2. Full Matrix Summary, Output Parity, and Instrumentation Overhead

Across all 284 runs (2 warmups + 141 alternating pairs across 47 fixtures):
- **Failures**: `0` `FAIL` verdicts (`exit_code` was `0` on every completed run and `124` on every capped run).
- **Output parity**: `100%` byte-for-byte `stdout` equality (`stdout_equal == true`) on every pair where both roles completed (all 36 non-timeout fixtures, 108/108 pairs).
- **Snapshot coverage**: `100%` of instrumented runs emitted phase snapshots (`snap=final` on all completed runs; `snap=checkpoint` on all `exit=124` capped runs).

| Fixture | Group | Cap | Plain wall med (range) s | Inst wall med (range) s | Overhead | Plain CPU med (s) | Plain RSS med (KiB) | Inst RSS med (KiB) | Verdicts (P/I) | Parity |
|---|---|---:|---|---|---:|---:|---:|---:|---|---|
| `startup-probe` | startup | 10s | 0.383 (0.380–0.436) | 0.403 (0.400–0.481) | +5.1% | 0.379 | 21,000 | 21,128 | 3/3 PASS / 3/3 PASS | 3/3 eq |
| `peano-k300-10s` | ticket-10 | 10s | 10.036 (10.027–10.042) | 10.025 (10.025–10.027) | -0.1% | 17.194 | 200,260 | 192,172 | 3/3 TO / 3/3 TO | n/a (cap) |
| `peano-k300-120s` | ticket-10 | 120s | 36.152 (36.092–36.590) | 41.023 (40.722–41.339) | +13.5% | 46.367 | 358,764 | 351,496 | 3/3 PASS / 3/3 PASS | 3/3 eq |
| `peano-k150` | ticket-10 | 120s | 5.323 (5.314–5.548) | 5.941 (5.909–5.979) | +11.6% | 6.653 | 69,320 | 66,096 | 3/3 PASS / 3/3 PASS | 3/3 eq |
| `peano-ground-hit` | ticket-10 | 120s | 3.896 (3.888–4.092) | 4.523 (4.341–4.533) | +16.1% | 3.864 | 59,180 | 58,180 | 3/3 PASS / 3/3 PASS | 3/3 eq |
| `peano-ground-miss` | ticket-10 | 120s | 2.578 (2.560–2.635) | 2.965 (2.928–3.096) | +15.0% | 2.555 | 23,888 | 23,884 | 3/3 PASS / 3/3 PASS | 3/3 eq |
| `peano-var-snapshot` | ticket-10 | 120s | 3.994 (3.873–4.026) | 4.175 (4.140–4.306) | +4.5% | 6.537 | 112,452 | 100,716 | 3/3 PASS / 3/3 PASS | 3/3 eq |
| `permutations-k8-10s` | ticket-11 | 10s | 10.005 (10.005–10.006) | 10.005 (10.005–10.005) | -0.0% | 12.798 | 30,680 | 30,496 | 3/3 TO / 3/3 TO | n/a (cap) |
| `permutations-k7-exhaust` | ticket-11 | 120s | 16.601 (16.391–16.605) | 18.314 (18.091–18.470) | +10.3% | 21.489 | 36,624 | 36,196 | 3/3 PASS / 3/3 PASS | 3/3 eq |
| `permutations-k7-first` | ticket-11 | 120s | 0.425 (0.399–0.451) | 0.451 (0.422–0.508) | +6.3% | 0.425 | 24,344 | 24,780 | 3/3 PASS / 3/3 PASS | 3/3 eq |
| `permutations-k6-exhaust` | ticket-11 | 120s | 1.923 (1.706–1.947) | 2.161 (2.029–2.218) | +12.4% | 2.573 | 25,296 | 25,184 | 3/3 PASS / 3/3 PASS | 3/3 eq |
| `permutations-k6-first` | ticket-11 | 120s | 0.425 (0.385–0.429) | 0.414 (0.397–0.481) | -2.4% | 0.418 | 22,524 | 22,544 | 3/3 PASS / 3/3 PASS | 3/3 eq |
| `scale-1m-10s` | ticket-11 | 10s | 10.028 (10.027–10.028) | 10.025 (10.025–10.040) | -0.0% | 9.942 | 311,548 | 310,652 | 3/3 TO / 3/3 TO | n/a (cap) |
| `scale-100k-split` | ticket-11 | 120s | 4.911 (4.856–5.052) | 5.559 (5.532–5.812) | +13.2% | 5.443 | 242,512 | 244,324 | 3/3 PASS / 3/3 PASS | 3/3 eq |
| `scale-100k-load` | ticket-11 | 120s | 4.033 (3.936–4.682) | 4.429 (4.298–4.469) | +9.8% | 3.999 | 115,948 | 117,224 | 3/3 PASS / 3/3 PASS | 3/3 eq |
| `scale-100k-q-all` | ticket-11 | 120s | 4.941 (4.845–5.092) | 5.561 (5.533–5.710) | +12.5% | 5.196 | 238,000 | 241,708 | 3/3 PASS / 3/3 PASS | 3/3 eq |
| `scale-100k-q-first` | ticket-11 | 120s | 3.926 (3.878–4.025) | 4.414 (4.399–4.526) | +12.5% | 3.898 | 116,740 | 118,528 | 3/3 PASS / 3/3 PASS | 3/3 eq |
| `scale-100k-q-second` | ticket-11 | 120s | 4.060 (4.058–4.166) | 4.685 (4.606–4.686) | +15.4% | 4.290 | 129,396 | 128,804 | 3/3 PASS / 3/3 PASS | 3/3 eq |
| `scale-100k-q-both` | ticket-11 | 120s | 4.094 (3.909–4.101) | 4.409 (4.308–4.588) | +7.7% | 4.051 | 117,180 | 116,164 | 3/3 PASS / 3/3 PASS | 3/3 eq |
| `scale-100k-q-rel` | ticket-11 | 120s | 3.954 (3.880–3.955) | 4.457 (4.412–4.588) | +12.7% | 3.912 | 118,052 | 117,832 | 3/3 PASS / 3/3 PASS | 3/3 eq |
| `hyperpose-primes-10s` | ticket-12 | 10s | 10.005 (10.004–10.005) | 10.004 (10.004–10.005) | -0.0% | 9.926 | 23,020 | 25,452 | 3/3 TO / 3/3 TO | n/a (cap) |
| `hyperpose-primes-120s` | ticket-12 | 120s | 118.428 (115.363–119.763) | 120.026 (120.022–120.026) | +1.3% | 117.591 | 1,161,348 | 176,116 | 3/3 PASS / 3/3 TO | n/a (cap) |
| `hyperpose-full-search` | ticket-12 | 120s | 45.284 (43.863–45.436) | 97.818 (95.069–99.417) | +116.0% | 44.933 | 22,908 | 23,012 | 3/3 PASS / 3/3 PASS | 3/3 eq |
| `hyperpose-mixed-once` | ticket-12 | 120s | 84.354 (82.598–84.821) | 120.108 (120.102–120.120) | +42.4% | 83.693 | 1,163,324 | 670,268 | 3/3 PASS / 3/3 TO | n/a (cap) |
| `matespacefast-k19-10s` | ticket-13 | 10s | 10.016 (10.014–10.017) | 10.016 (10.016–10.016) | +0.0% | 9.921 | 165,888 | 160,544 | 3/3 TO / 3/3 TO | n/a (cap) |
| `scale-write-100k` | ticket-13 | 120s | 3.987 (3.984–4.001) | 4.463 (4.443–4.476) | +11.9% | 3.953 | 116,380 | 117,008 | 3/3 PASS / 3/3 PASS | 3/3 eq |
| `scale-control-100k` | ticket-13 | 120s | 0.663 (0.631–0.668) | 0.682 (0.647–0.696) | +2.7% | 0.656 | 64,840 | 64,616 | 3/3 PASS / 3/3 PASS | 3/3 eq |
| `scale-write-1m-10s` | ticket-13 | 10s | 10.042 (10.039–10.044) | 10.038 (10.035–10.058) | -0.0% | 9.966 | 355,076 | 354,304 | 3/3 TO / 3/3 TO | n/a (cap) |
| `scale-control-1m-10s` | ticket-13 | 10s | 2.824 (2.816–3.077) | 3.020 (2.974–3.052) | +7.0% | 2.801 | 363,880 | 363,492 | 3/3 PASS / 3/3 PASS | 3/3 eq |
| `scale-write-1m-120s` | ticket-13 | 120s | 37.241 (36.531–38.011) | 42.316 (42.284–42.432) | +13.6% | 36.949 | 1,364,288 | 1,363,872 | 3/3 PASS / 3/3 PASS | 3/3 eq |
| `scale-control-1m-120s` | ticket-13 | 120s | 2.952 (2.858–3.071) | 3.178 (2.951–3.188) | +7.7% | 2.929 | 363,296 | 363,604 | 3/3 PASS / 3/3 PASS | 3/3 eq |
| `matespacefast-write-k13` | ticket-13 | 120s | 2.057 (2.038–2.168) | 2.255 (2.240–2.265) | +9.7% | 2.035 | 42,988 | 43,760 | 3/3 PASS / 3/3 PASS | 3/3 eq |
| `matespacefast-control-k13` | ticket-13 | 120s | 0.651 (0.615–0.682) | 0.607 (0.598–0.631) | -6.7% | 0.643 | 23,468 | 23,640 | 3/3 PASS / 3/3 PASS | 3/3 eq |
| `matespacefast-write-k19-10s` | ticket-13 | 10s | 10.018 (10.017–10.020) | 10.016 (10.014–10.016) | -0.0% | 9.923 | 161,076 | 160,596 | 3/3 TO / 3/3 TO | n/a (cap) |
| `matespacefast-control-k19-10s` | ticket-13 | 10s | 10.011 (10.011–10.013) | 10.010 (10.010–10.011) | -0.0% | 9.938 | 91,328 | 91,524 | 3/3 TO / 3/3 TO | n/a (cap) |
| `matespacefast-write-k19-120s` | ticket-13 | 120s | 120.168 (120.163–120.180) | 120.148 (120.147–120.158) | -0.0% | 119.130 | 1,159,316 | 1,157,296 | 3/3 TO / 3/3 TO | n/a (cap) |
| `matespacefast-control-k19-120s` | ticket-13 | 120s | 11.786 (11.710–12.042) | 13.541 (13.423–13.771) | +14.9% | 11.712 | 91,452 | 91,476 | 3/3 PASS / 3/3 PASS | 3/3 eq |
| `holbenchmark-10s` | ticket-14 | 10s | 10.044 (10.042–10.044) | 10.040 (10.040–10.041) | -0.0% | 9.974 | 313,264 | 325,012 | 3/3 TO / 3/3 TO | n/a (cap) |
| `holbenchmark-120s` | ticket-14 | 120s | 20.815 (20.655–21.544) | 34.079 (33.278–34.180) | +63.7% | 20.645 | 450,076 | 465,316 | 3/3 PASS / 3/3 PASS | 3/3 eq |
| `map-generic` | ticket-14 | 120s | 2.243 (2.177–2.246) | 3.220 (3.188–3.308) | +43.5% | 2.228 | 98,116 | 98,696 | 3/3 PASS / 3/3 PASS | 3/3 eq |
| `map-static` | ticket-14 | 120s | 1.012 (0.993–1.035) | 1.068 (1.065–1.083) | +5.6% | 1.003 | 112,352 | 112,444 | 3/3 PASS / 3/3 PASS | 3/3 eq |
| `fold-generic` | ticket-14 | 120s | 1.825 (1.803–1.833) | 2.889 (2.805–2.989) | +58.3% | 1.812 | 59,536 | 60,260 | 3/3 PASS / 3/3 PASS | 3/3 eq |
| `fold-static` | ticket-14 | 120s | 1.136 (1.113–1.141) | 1.198 (1.181–1.204) | +5.5% | 1.125 | 31,264 | 31,336 | 3/3 PASS / 3/3 PASS | 3/3 eq |
| `apply-generic` | ticket-14 | 120s | 1.040 (1.019–1.081) | 1.476 (1.443–1.484) | +42.0% | 1.032 | 33,620 | 34,560 | 3/3 PASS / 3/3 PASS | 3/3 eq |
| `apply-static` | ticket-14 | 120s | 0.530 (0.528–0.551) | 0.548 (0.545–0.556) | +3.4% | 0.523 | 23,308 | 23,240 | 3/3 PASS / 3/3 PASS | 3/3 eq |
| `poly-generic` | ticket-14 | 120s | 2.219 (2.169–2.306) | 3.355 (3.274–3.423) | +51.2% | 2.203 | 123,468 | 124,156 | 3/3 PASS / 3/3 PASS | 3/3 eq |
| `poly-static` | ticket-14 | 120s | 0.955 (0.944–0.980) | 0.993 (0.990–1.039) | +4.0% | 0.947 | 104,832 | 105,088 | 3/3 PASS / 3/3 PASS | 3/3 eq |

### Cold Startup Floor (`startup-probe`)
- Plain wall median `0.383 s`, peak RSS `21,000 KiB`; instrumented `startup_new_ns = 391.65 ms` (constructing Scryer `Machine`, loading `library(lists)` and `library(os)`, consulting `prelude.pl`), `load_ns = 0.02 ms`, `eval_total_ns = 0.22 ms`.
- Every 10 s golden gate leaves **`~9.62 s`** of usable execution budget after cold startup.

---

## 3. Group-by-Group Phase Breakdown & Prototype/Defer Decisions

### Ticket 10 — Peano (`peano.metta` K=300, K=150, isolated probes)
- **Timeout gap**: Plain `peano-k300-120s` takes **`36.152 s`** (`-26.15 s` needed to reach 10 s). Under the 10 s gate, it times out after only `249` Var snapshots (`31,125` rows) and `248` ground-miss calls.
- **Completed K=300 breakdown (instrumented medians, `eval_run_ns = 40,596.22 ms`)**:
  - `44,850` ground-hit calls (`9,044,750` input nodes, `44,850` rows, `18,313,750` heap cells):
    - `core_hmatch_gh_input_ns`: `3,886.16 ms`
    - `core_hmatch_gh_hook_ns`: `8,169.82 ms` (inclusive of `mork_matches_gh_space_expr_ns = 2,563.72 ms`, `mork_space_gh_encode_ns = 462.47 ms`, `mork_space_gh_lookup_ns = 137.79 ms`, `mork_matches_gh_space_term_ns = 1,594.27 ms`, plus `~3.41 s` `Pattern::from_expr`/`match_atoms` wrapper allocation)
    - `core_hmatch_gh_out_list_ns`: `879.01 ms`
    - `core_hmatch_gh_heap_write_ns`: `2,661.79 ms`
    - `core_hmatch_gh_drop_ns`: `1,128.84 ms`
    - `core_hmatch_gh_unify_ns`: `17.43 ms`
    - Total `sp_hmatch` for GH: **`~16,743 ms`**.
  - `300` ground-miss calls (`90,600` input nodes): `180.6 ms` (`hook = 122.44 ms`, `input = 57.01 ms`; trie `lookup = 5.59 ms`).
  - `301` variable-snapshot calls (`45,451` rows returned, `18,453,407` heap cells):
    - `core_hmatch_var_hook_ns`: `4,579.76 ms` (`mork_space_var_verify_ns = 1,777.09 ms`, `mork_matches_var_space_term_ns = 2,796.81 ms`, `mork_space_var_traverse_ns = 12.57 ms`)
    - `core_hmatch_var_out_list_ns`: `1,813.60 ms`
    - `core_hmatch_var_heap_write_ns`: `4,780.63 ms`
    - `core_hmatch_var_drop_ns`: `1,304.08 ms`
    - Total `sp_hmatch` for Var: **`~12,482 ms`**.
  - `pl_space_match_hmatch_ns = 30,996.98 ms` (inclusive of `sp_hmatch` + `member` + `metta_unify_`), `pl_space_match_resolve_ns = 1,575.04 ms`, `core_findall_solutions = 90,302` copying `36,901,412` cells, `core_heap_cells_pushed = 123,591,084` (`14` heap grows to `540.5 MB`).
- **Isolated probes (`5,000` ground queries / `100` var snapshots over 151 `num` atoms)**:
  - `peano-ground-hit`: `3.896 s` plain (`4.523 s` inst). Inside `sp_hmatch` (`2,804 ms`), actual trie lookup `mork_space_gh_lookup_ns` is only **`16.54 ms` (`0.4%`)** and `encode_ns` is `76.43 ms` (`1.9%`). Output conversion + heap write + drop (`space_term = 260.58`, `out_list = 145.74`, `heap_write = 507.81`, `drop = 186.17`) costs `1,100 ms`, `space_hook_input` + `space_expr` + `Pattern::from_expr` costs `~1,609 ms`, and Prolog `space_match_` + `findall`/`metta_unify_` adds `~1,280 ms`.
  - `peano-ground-miss`: `2.578 s` plain (`2.965 s` inst) — skipping output materialization saves `1.32 s` per `5,000` calls, yet `input` (`633.8 ms`) + `space_expr` (`408.3 ms`) + Prolog `resolve` (`165.3 ms`) still cost `2.58 s` for `14.56 ms` of `btm.get_val_at`.
  - `peano-var-snapshot`: `3.994 s` plain (`4.175 s` inst) for `100` snapshots (`15,100` rows, `4.62 M` heap cells).
- **Removable cost & decision**:
  - An existence-only path for ground checks (skipping `space_term`, `out_list`, `heap_write`, `drop`, `findall` copy, and simplifying ground encoding) removes **`~10–14 s`** on K=300 (leaving `~22–26 s` plain, still `> 10 s` because `301` full-trie variable snapshots cost `12.5 s` and `findall`/`metta_unify_` across `45k` Peano terms costs `~10 s`).
  - **Decision: Prototype existence path only together with avoiding repeated full-snapshot materialization (or defer standalone existence optimization if the goal is clearing 10 s on K=300)** — existence fast-path is necessary (`~30–38%` of K=300) but insufficient alone to clear the 10 s gate.

### Ticket 11 — Permutations (`permutations.metta` K=6/7/8) & Scale (`scale.metta` 1M / 100k)
- **Permutations**:
  - `permutations-k8-10s` times out at 10 s (`99,288` `space_match_` calls, `19,116` findall solutions reached).
  - `permutations-k7-exhaust` (`35,280` answers): plain **`16.601 s`** (`cpu 21.489 s`, RSS `36,624 KiB`), inst **`18.314 s`** (`+10.3%`), `eval_run_ns = 17,807.75 ms` (`first_yield_ns == run_ns` because `collapse` uses `findall`).
    - `210,295` `space_match_` calls: `158,340` GH (`75.3%`), `38,262` GM (`18.2%`), `13,693` Var (`6.5%`).
    - `pl_space_match_resolve_ns = 6,001.05 ms` (includes `space_resolve_` + `space_reference_` `sub_atom` check + `$prof` overhead on `210k` calls), `pl_space_match_hmatch_ns = 4,626.18 ms` (inside `sp_hmatch`: Var hook `1,599.45 ms` with `1,210.21 ms` in `verify_ns`, GH `~1,720 ms`, GM `~371 ms`), plus `~7.0 s` in WAM conjunction backtracking and `findall` (`37.51 M` heap cells pushed, `917,286` copied cells).
    - `conj_depth` shows `25` active depths (`0..24`), with **`5,040` fallback full scans** (`246,960` fallback candidates) at `depth=23` and `8,653` prefix var scans (`51,954` prefix candidates) across depths `0,1,3,6,10,15`.
  - First-answer probes (`once`): `permutations-k7-first` passes in **`0.425 s`** plain (`eval_run_ns = 6.94 ms`, `64` `space_match_` calls) and `permutations-k6-first` passes in **`0.425 s`** (`5.16 ms` eval), vs `1.923 s` plain for `k6-exhaust`.
- **Scale 1M & 100k**:
  - `scale-1m-10s` times out at 10 s after only `209,829` `add-atom` insertions.
  - `scale-100k` query isolation (plain medians):
    - `scale-100k-load`: `4.033 s` (`115,948 KiB`)
    - `scale-100k-q-all`: `4.941 s` (`+0.91 s`; `eval_form 2 = 1,141.48 ms` inst, `100,000` rows, `800k` heap cells, RSS rises to `238,000 KiB`)
    - `scale-100k-q-first`: `3.926 s` (`eval_form 2 = 1.81 ms` inst, `116,740 KiB`)
    - `scale-100k-q-second`: `4.060 s` (`eval_form 2 = 157.45 ms` inst, `10,000` rows, `129,396 KiB`)
    - `scale-100k-q-both`: `4.094 s` (`eval_form 2 = 0.65 ms` inst, `1` ground hit, `117,180 KiB`)
    - `scale-100k-q-rel`: `3.954 s` (`eval_form 2 = 0.59 ms` inst, `1` ground hit, `118,052 KiB`)
    - `scale-100k-split` (within-process all 5 queries after load): `4.911 s` plain (`form 1 load = 3,845.5 ms`, `form 2 q-all = 1,093.3 ms`, `form 3 q-first = 0.56 ms`, `form 4 q-second = 149.77 ms`, `form 5 q-both = 0.70 ms`, `form 6 q-rel = 0.39 ms`).
- **Removable cost & decision**:
  - **Permutations K8**: K7 exhaust is `16.60 s`; K8 scales ~8–10× (~`130–160 s` plain). Eliminating all `sp_hmatch` + `space_reference_` cost (~`10–11 s` on K7, ~3× speedup) still leaves K8 around `45–55 s` (`> 10 s`). **Decision: Defer general WAM query execution overhaul** (clearing K8 under 10 s requires indexed join compilation / eliminating millions of `space_match_` + `findall` steps, not incremental hook tuning).
  - **Scale 1M**: All 5 queries take only `~1.24 s` at 100k; the 1M timeout is **`~90%` `add-atom` write overhead** (handled under Ticket 13).

### Ticket 12 — Hyperpose (`hyperpose_primes.metta`, full search, mixed once)
- **Timeout gap**: Unchanged `hyperpose_primes-10s` times out at 10 s; `hyperpose-primes-120s` finishes in **`118.428 s`** plain (`1,161,348 KiB` RSS; `-108.4 s` gap).
  - Note: Instrumented `hyperpose-primes-120s` and `hyperpose-mixed-once` hit the 120 s cap (`snap=checkpoint`) because `$prof_inc` inside `num_val_` ran `117.7 M` and `104.3 M` times (`+116%` overhead on `hyperpose-full-search`, `45.284 s` -> `97.818 s`).
- **Measured replay & branch trace**:
  - `hyperpose_primes-10s` (first 10 s): completed rounds 1–3 (`100k`, `400k`, `1.6M`) and 3/4 branches of round 4 (`6.4M`): `15` attempts, `15` restarts, `27.6 M` consumed, **`27.6 M` (`100%`) replayed inferences**, `0` results.
  - `hyperpose-full-search` (4 cheap primes, `collapse`): plain **`45.284 s`** (`22.9 MB` RSS). All 4 branches completed in round 6 (`102.4M` budget): `350,321,307` inferences consumed, **`136,400,000` (`38.9%`) wasted in replay** across rounds 1–5 (`4 × 34.1 M`).
  - `hyperpose-mixed-once` (1 cheap, 3 expensive primes, `once`): plain **`84.354 s`** (`1,163,324 KiB` RSS). Branch 3 (the cheap branch) completed in round 6 after `53,555,163` inferences (`15.48 s` inst), but rounds 1–5 wasted **`341.2 M`** replayed inferences (`86.4%` of `394.8 M` consumed up to 120 s) AND round 6 executed `102.4 M` on branches 1 and 2 before branch 3, and in plain executed branch 4 (`102.4 M`) *after* branch 3 finished because `hp_try_` completes the entire round before `member(Rs, Done)` yields!
- **Removable cost & decision**:
  - Removing 100% of scheduler replay (`38.9%` on full search) drops `hyperpose-full-search` from `45.28 s` to `~27.7 s` on 1 thread, and `hyperpose_primes` (two `hyperpose` calls) from `118.4 s` to `~59–72 s` — **still well above `10 s`** because the prime search itself takes `~53.5 M` inferences per cheap branch (~`6.9 s` plain per branch).
  - For `mixed-once`, early-yield / streaming + non-replaying or parallel scheduling can cut `84.35 s` down toward **`~7 s`** (under 10 s), while `hyperpose_primes.metta` requires both parallel/non-replaying scheduling **and** faster arithmetic/compiled branch execution to clear 10 s.
  - **Decision: Prototype early-yield / cooperative or parallel `hyperpose_` scheduling** (after verifying order/error/write isolation), while noting scheduler changes alone save `~18–45 s` (sufficient for `mixed-once`, insufficient by themselves for `hyperpose_primes.metta`).

### Ticket 13 — Mutation (`scale` 100k/1M writes & `matespacefast` K13/K19)
- **Scale writes vs control (plain medians)**:
  - `100k`: `scale-write-100k` `3.987 s` (`116.4 MB`) vs `scale-control-100k` `0.663 s` (`64.8 MB`) -> **`3.324 s` write cost** (`33.2 µs/write`).
  - `1M`: `scale-write-1m-120s` **`37.241 s`** (`1,364 MB`) vs `scale-control-1m-120s` **`2.952 s`** (`363 MB`) -> **`34.289 s` write cost** (`34.3 µs/write`).
  - Phase breakdown of `scale-write-1m-120s` (`eval_run_ns = 41,698 ms`, inst overhead `+5.08 s` total):
    - `pl_space_add_ns = 37,610.67 ms` (`1,000,000` calls; `pl_rule_add_calls = 1,000,000`, `0` rule hits)
    - `pl_space_resolve_ns = 768.79 ms`
    - `pl_space_put_ns = 33,799.00 ms`
    - Inside `sp_hadd`: `core_hadd_input_ns = 2,413.68 ms`, `core_hadd_hook_ns = 3,740.07 ms` (`mork_add_space_expr_ns = 1,143.85 ms`, `mork_add_store_ns = 2,219.11 ms`: `encode_ns = 956.22 ms`, `btm_insert_ns = 754.81 ms`).
    - **Key finding**: Ordinary atom conversion (`core_hadd_input_ns + mork_add_space_expr_ns`) is only **`3.56 s` (`9.5%`)** on Scale 1M; total `sp_hadd` is only **`6.15 s` (`14.5%`)**. Subtracting at most `5.08 s` instrumentation overhead, **`~22.6–28 s` (`~75%` of the write delta) is spent in Prolog `space_add_` / `space_put_` / `space_require_reference_` (`sub_atom('&self', 0, 1, _, '&')` × 1M) + `rule_add_` + WAM predicate/clause dispatch!**
- **Matespacefast K13 / K19**:
  - `matespacefast-write-k13`: `2.057 s` plain vs `matespacefast-control-k13` `0.651 s` (`24,574` writes; `1.41 s` write cost).
  - `matespacefast-control-k19-120s`: **`11.786 s` plain** (`91.5 MB`), `13.541 s` inst (`10,897.31 ms` in `pl_apply_ns` for `524,287` `apply_p` fallback calls!).
  - `matespacefast-write-k19-120s`: **BOTH plain and inst timed out at 120 s** (`1,374,799` writes completed in inst before cap = lower bound, `~87%` of K=19): `pl_space_add_ns = 100.48 s`, `pl_space_put_ns = 94.56 s`, `core_hadd_input_ns = 26.34 s` (`50.87 M` input nodes), `core_hadd_hook_ns = 25.71 s` (`space_expr = 15.60 s`, `store = 7.37 s`, `encode = 2.68 s`, `btm_insert = 3.66 s`), `pl_apply_ns = 13.00 s`.
- **Removable cost & decision**:
  - Removing ordinary atom conversion alone saves only **`~3.56 s`** on Scale 1M (leaving `~33.7 s` plain) and **`~41.9 s` (out of >137 s)** on `matespacefast` K19.
  - Bypassing Prolog `space_require_reference_` (`sub_atom` per write) / `rule_add_` dispatch + reducing `sp_hadd` conversion can plausibly remove **`~30–32 s`** from `scale-write-1m`, bringing **`scale.metta` down to `~5–7 s` (under the 10 s gate)**.
  - By contrast, `matespacefast-control-k19` **already takes `11.79 s` without any writes** (`10.9 s` in `apply_p` fallback), so `matespacefast` K19 cannot clear 10 s from write optimization alone.
  - **Decision: Prototype fast direct write path (`space_add_` / `sp_hadd`) targeting `scale.metta` 1M; defer `matespacefast` K19 10 s gate until `apply_p` fallback overhead is also addressed.**

### Ticket 14 — Callable Evaluation (`holbenchmark.metta` & generic/static probes)
- **Timeout gap**: Plain `holbenchmark-10s` times out at 10 s; `holbenchmark-120s` completes in **`20.815 s`** plain (`450,076 KiB` RSS), `34.079 s` inst (`+63.7%` overhead).
- **Holbenchmark breakdown (`holbenchmark-120s` inst medians)**:
  - `eval_forms` (4 forms): `11.56 s`, `9.62 s`, `1.08 s`, `11.36 s` (total `eval_run_ns = 33,626.94 ms`).
  - `pl_apply_calls = 3,100,000` (`pl_apply_ns = 24,881.99 ms`): `2,100,000` `compound_head` (arity 1, target `+`) and `1,000,000` `rt_value` (arity 2, target `+`).
  - `pl_rt_arith_calls = 3,100,000`, `pl_num_val_calls = 6,200,000`, `core_arith_guard_calls = 11,320,000` (`100%` ok), `core_heap_cells_pushed = 33,732,737`, `11` heap grows (`268.96 MB`).
- **Paired generic vs static probes (plain medians)**:
  - `map-generic` (`2.243 s`, `98.1 MB`) vs `map-static` (`1.012 s`, `112.4 MB`): removing `250k` `apply_p` calls saves **`1.231 s` (`2.22×`)**.
  - `fold-generic` (`1.825 s`, `59.5 MB`) vs `fold-static` (`1.136 s`, `31.3 MB`): removing `250k` `apply_p` calls saves **`0.689 s` (`1.61×`)** and `28.3 MB` RSS.
  - `apply-generic` (`1.040 s`, `33.6 MB`) vs `apply-static` (`0.530 s`, `23.3 MB`): removing `100k` `apply_p` calls saves **`0.510 s` (`1.96×`)** and `10.3 MB` RSS.
  - `poly-generic` (`2.219 s`, `123.5 MB`) vs `poly-static` (`0.955 s`, `104.8 MB`): removing `250k` `apply_p` calls saves **`1.264 s` (`2.32×`)** and `18.6 MB` RSS.
- **Ticket 17 compiler specialization prototype on unchanged `holbenchmark.metta`** (verified in [callable-prototype/REPORT.md](file:///home/hi-z-k/Projects/mork-metta/.scratch/wam-timeout-fixes/callable-prototype/REPORT.md) and [eval-run-1/results.tsv](file:///home/hi-z-k/Projects/mork-metta/.scratch/wam-timeout-fixes/callable-prototype/eval-run-1/results.tsv)):
  - `10 s` gate: baseline `10.039 s TIMEOUT (3/3)` -> candidate **`7.055 s PASS (3/3)`** (median CPU `7.022 s`, RSS `368,248 KiB`, stdout parity `[true] × 4`, golden harness `PASS=95 TIMEOUT=7` with 0 regressions).
  - `40 s` cap: baseline `19.664 s` -> candidate **`7.021 s`** (`-12.64 s` saved, `2.80×` speedup).
- **Decision: Integrate Ticket 17 callable specialization** (already proven to clear the 10 s gate on `holbenchmark.metta`).

---

## 4. Unavailable Metrics, Missing/Zero Counters, and Limitations

1. **No sampled native CPU stacks (`perf`)**: Neither the parity container nor this host provides a `perf` executable (`FULL-PROFILE-DESIGN.md`). All phase attribution relies on deterministic nanosecond timers and counters in `wam-core-inst` + `app-inst`.
2. **Inclusive vs disjoint timers**:
   - `eval_total_ns` wraps `eval_lower_ns + eval_compile_ns + eval_run_ns + eval_back_ns`.
   - `pl_space_add_ns` includes `pl_space_resolve_ns + pl_space_put_ns + pl_rule_add_ns`; `pl_space_put_ns` includes `space_require_reference_` + `sp_hadd` (`core_hadd_input_ns + core_hadd_hook_ns`); `core_hadd_hook_ns` includes `mork_add_space_expr_ns + mork_add_store_ns` (`mork_add_encode_ns + mork_add_btm_insert_ns`).
   - `pl_space_match_hmatch_ns` includes `sp_hmatch` + `member` + `metta_unify_`; `core_hmatch_*_hook_ns` includes `mork_matches_*_space_expr_ns + mork_space_* + mork_matches_*_space_term_ns`.
   - `pl_apply_ns` is inclusive of `apply_p_prof_` and nested `rt_`/`num_val_`/`eval_p`.
3. **16 zero-valued metrics out of 125 in `prof.rs`**:
   - Never triggered by the 47 matrix fixtures: `core_hadd_remove_calls` (no `remove-atom`), `pl_space_match_all_calls` (`permutations` invokes `space_match_each_` directly), `pl_rule_add_rule_hits` / `pl_rule_add_ns` (adds in matrix were data facts, not `=` rules), `core_copy_term_calls` / `core_copy_term_cells` (no Prolog `copy_term/2` executed in these fixtures; `findall` solution copying is separately captured by `core_findall_solutions` / `core_findall_copied_cells`), `core_arith_guard_fail` (all guards succeeded), and unexercised `apply_p` shapes (`pl_apply_var_head`, `pl_apply_lambda`, `pl_apply_partial`, `pl_apply_pred_call`, `pl_apply_under_sat`, `pl_apply_arity_3plus`, `pl_apply_target_sub`, `pl_apply_target_mul`, `pl_apply_target_partial_add`).
4. **Instrumentation distortion on tight Prolog arithmetic loops**:
   - `hyperpose-primes-120s` and `hyperpose-mixed-once` passed on `plain` (`118.428 s` and `84.354 s`) but hit the 120 s cap on `instrumented` due to `$prof_inc` inside `num_val_` (>104M calls). Their instrumented snapshots (`checkpoint`) therefore represent lower-bound progress up to 120 s (though `hyperpose-full-search` completed both roles cleanly and `mixed-once` captured round 6 branch 3 completion at `117.97 s` before timeout).
5. **Capped 120 s diagnostic fixture**:
   - `matespacefast-write-k19-120s` timed out at `120 s` in both `plain` and `instrumented` (`1,374,799` writes recorded at checkpoint), so its counters are a lower bound on full K=19 completion.
6. **Prelude syntax adjustment after `probe-run-1`**:
   - `probe-run-1` failed on all instrumented fixtures because `app-inst/src/wam/prelude.pl:160` had bare `F == '+'` before `->` (`syntax_error(incomplete_reduction)` in Scryer Prolog's parser). Changing `F == '+'` to `F == ('+')` resolved the error (`33/33` WAM lib tests passing), and `probe-run-2` + `matrix-run-1` used the rebuilt binary (`119d0530...`).

---

## 5. Decision Summary per Ticket

| Ticket | 10 s Gate Status | Plain Diagnostic Time | Primary Bottleneck | Plausible Savings | Decision |
|---|---|---|---|---|---|
| **10 (Peano)** | `TIMEOUT` | `36.152 s` (K=300) | `44.85k` GH (`16.7 s` `sp_hmatch`) + `301` Var snapshots (`12.5 s`) + `findall`/`metta_unify_` (`~10 s`) | `~10–14 s` (existence path alone -> `~22–26 s`) | **Prototype only if paired** with avoiding full-snapshot rebuilds; existence path alone cannot clear 10 s |
| **11 (Permutations / Scale)** | `TIMEOUT` | `16.601 s` (K=7 exhaust); `1.24 s` queries (Scale 100k) | `210k` `space_match_` (`6.0 s` resolve/`sub_atom`, `4.6 s` hmatch, `~7 s` WAM/`findall`); Scale 1M is write-bound | `~10–11 s` on K=7 (leaves K=8 `~45–55 s`) | **Defer** general WAM query overhaul for Permutations K=8; treat Scale via Ticket 13 |
| **12 (Hyperpose)** | `TIMEOUT` | `118.428 s` (`primes`), `45.284 s` (`full`), `84.354 s` (`mixed-once`) | `38.9%–86.4%` inference replay + whole-round blocking before `once` delivery | `~18 s` (`full`), `~77 s` (`mixed-once` with early yield) | **Prototype** non-replaying/early-yield scheduling (clears `mixed-once`; `primes` also needs compute/parallel speedup) |
| **13 (Mutation)** | `TIMEOUT` | `37.241 s` (Scale 1M), `>120 s` (`matespacefast` K19; control `11.786 s`) | Prolog `space_add_`/`space_put_`/`sub_atom` (`~22.6–28 s` on Scale 1M); atom conv is only `3.56 s` (`9.5%`) | `~30–32 s` on Scale 1M (`-> ~5–7 s`) | **Prototype** direct fast write path for `scale.metta`; **defer** `matespacefast` K19 until `apply_p` fallback (`11.8 s` control) is fixed |
| **14 (Callable)** | `TIMEOUT` -> **`PASS` (Ticket 17)** | `20.815 s` -> **`7.021 s`** (prototype) | `3.10 M` `apply_p` calls (`24.88 s` inst) + `6.20 M` `num_val_` calls | `~12.6–13.8 s` (`7.055 s` 10 s gate PASS) | **Adopt / integrate Ticket 17** callable-target specialization |
