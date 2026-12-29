# Ticket 21 Independent Four-Way Benchmark Report

- **Pinned bases**: App `cc8207d99963e7df27ca7601e67c9ee8a59efa97`, WAM-Core `82d2901fbfd72a4cdb905237edfa822bfff82127` (`/home/hi-z-k/.cargo/git/checkouts/wam-core-03516ece8f005bd6/82d2901`).
- **Isolation & originals**: All four configurations were reconstructed and built in `/tmp/t21-bench-work` (subsequently cleaned after artifact collection). `.scratch/wam-timeout-fixes/active`, `.scratch/wam-timeout-fixes/peano-integration`, and `.scratch/wam-timeout-fixes/peano-core` were not modified (`active-before.txt` == `active-after.txt`; source hashes of `peano-core` and `peano-integration` match `ticket21/verification-evidence.md`).
- **Container & toolchain**: `localhost/mork-parity:local`, `rustc 1.98.0 (88d9e12ae 2026-08-18)`, `cargo 1.98.0 (797e8a9bc 2026-08-05)`, `RUSTC_BOOTSTRAP=1`, `RUSTFLAGS="-C target-cpu=native"`, CPU `11th Gen Intel(R) Core(TM) i5-1145G7 @ 2.60GHz` (`x86_64`). All builds, alternating benchmark pairs, and the full golden run were executed serially under `herdr-heavy`.

## 1. Verdict Summary

- **Timeout gate (`examples/peano.metta` at 10 s cap) — NOT FIXED**:
  - Unchanged `examples/peano.metta` (`K=300`) **timed out 3/3 (`exit=124`) at 10 s on all four configurations** (`baseline`, `a_only`, `b_only`, `a_plus_b`).
  - At the 90 s diagnostic cap, all four configurations completed `K=300` with `exit=0` and exact output `[true]`:
    - `baseline`: `32.996–33.119 s` median wall (`~43.7–44.0 s` CPU)
    - `a_only` (Stage A exact membership): `26.241 s` median wall (**1.257x** vs paired baseline `32.996 s`, `-6.755 s`)
    - `b_only` (Stage B direct heap writer): `24.517 s` median wall (**1.343x** vs paired baseline `32.930 s`, `-8.413 s`)
    - `a_plus_b` (Stage A + B combined): `20.866 s` median wall (**1.587x** vs paired baseline `33.119 s`, `-12.253 s`, `31.634 s` CPU)
- **Correctness & parity — PASS (0 mismatches across 170 runs + 0 diffs on 103 golden examples)**:
  - All completed alternating pairs across all 3 candidates (`a_only`, `b_only`, `a_plus_b`) matched `baseline` `exit_code`, `stdout` SHA-256, and `stderr` SHA-256 byte-for-byte (`mismatches = 0`).
  - Full WAM golden harness on `a_plus_b` (`--features wam,python-bridge,prolog-bridge`, `MORK_BACKEND=wam`, `MORK_GOLDEN_TIMEOUT_S=10`) completed `total=103 PASS=94 FAIL=1 TIMEOUT=8 CRASH=0` with **zero diff** (`golden/status-diff.patch` and `golden/passing-diff.patch` empty) relative to `cc8207d`.
- **Stage-attribution insight from probes**:
  - `peano-var-snapshot` (`(match &self (num $t) $t)`): `a_only` is unchanged vs baseline (`3.437 s` vs `3.466 s`, `1.009x`), while `b_only` (`2.129 s` vs `3.515 s`, `1.651x`) and `a_plus_b` (`2.181 s` vs `3.469 s`, `1.590x`) capture the snapshot heap-writer speedup.
  - `peano-ground-hit` and `probe-runtime150` use `(once (match &self (num $x) $x))` (pattern `(num $x)` differs from template `$x`), whereas Stage A (`try_lower_once_exact_match` in `src/wam/lower.rs`) only lowers `(once (match SPACE $Var $Var))` with identical `$Var` pattern/template (as in `examples/peano.metta`). Consequently, `a_only` is `1.011x` / `1.001x` on those two probes while `b_only` is `1.182x` / `1.182x` (avoiding AST conversion for the returned single hit row).
  - `peano-ground-miss` returns 0 rows from `sp_hmatch`, so `a_only` (`0.995x`), `b_only` (`1.004x`), and `a_plus_b` (`1.022x`) are all near baseline (`~2.22–2.29 s`).

## 2. Reconstructed Configurations, Source Patches, and Hashes

Each configuration was constructed from clean `git archive cc8207d` + `ticket21/peano-integration-baseline-vs-cc8207d.patch` (path dep `../peano-core`) and clean `82d2901` (`~/.cargo/git/checkouts/wam-core-03516ece8f005bd6/82d2901`), applying the saved `ticket21/*.patch` files:

- `baseline`: `cc8207d` + path dep; `82d2901` unmodified (`core_changed_vs_82d2901 = {}`).
- `a_only`: `baseline` app + `ticket21/peano-integration-stage-a.patch` (app `src/` 0 diff vs `peano-integration/src/`); `82d2901` + `ticket21/peano-core-stage-a-only.patch`.
- `b_only`: `baseline` app (0 diff vs `baseline/app`); `82d2901` + `ticket21/stage-b-writer-peano-core.patch`.
- `a_plus_b`: `baseline` app + `ticket21/peano-integration-stage-a.patch` (app `src/` 0 diff vs `peano-integration/src/`); `82d2901` + `stage-b-writer-peano-core.patch` + `peano-core-stage-a-only.patch` (0 diff vs `peano-core`).

Full generated patches live in `ticket21/benchmark/patches/` and full file hashes in `ticket21/benchmark/source-manifest.json`.

| Config | App tree digest | Core tree digest | Built binary (`bin/mork-metta-*`) SHA-256 |
|---|---|---|---|
| `baseline` | `01aeb8572999163e03bfc0cb4f9e3e3b91227236e5b6eac1eca55d371ef95d3b` | `870de654e5f3fff806d7f71b7a00e12167ee67f0e891d3133bfd9049fe9eb947` | `74876701e60bacd45efceae80e55e364d0b42ab3e24fd47c7f0192f2468ae77c` |
| `a_only` | `481e3808d0fa0ccce4d1e3447b060aa9ac02bae780747ff77d68253450d736bb` | `3f3ac61bd190c4bf9b9d6160124de4b761a2fa9ca84a4410de686a5ec3d58493` | `f97da13a78afbe1cfdbcda30fb426294238cfe93e437dfddc82b3f7ba2cc0e47` |
| `b_only` | `01aeb8572999163e03bfc0cb4f9e3e3b91227236e5b6eac1eca55d371ef95d3b` | `b4f75a186bb4f3349600331c64a9e748af04b34501ee128a0bf641bc3ae2bf34` | `c5e62907f8e3099d1c648b82db4e8d6497d76e763ef910fa76f17163bc184e38` |
| `a_plus_b` | `481e3808d0fa0ccce4d1e3447b060aa9ac02bae780747ff77d68253450d736bb` | `f2fbd620cd3b0a3adcbcd934e13b5a8d521d586135cbfe15092f3a23b1239869` | `219a40168d853605e768d4d39995a3d30d6615e9910a44b2e97229832a4eea48` |

## 3. Alternating Pair Results (`results.tsv`, `results.json`, `summary.json`)

Warmup (`startup-probe.metta`, excluded from pair stats) passed 1/1 on all four binaries (`0.365–0.370 s` wall, identical `[true]` stdout `3f0d1cd20974...`, empty stderr).
Sanity check on `peano-residual/ground-probe/ground.metta` (`fixtures/probe-ground-literal.metta`) exited `1` with identical `Error: CompilationError(ExceededMaxArity)` (`stderr` SHA-256 `54b28c58472c...`) across all four binaries.

Note: In `results.tsv`, `run_benchmark.py` recorded `verdict=FAIL` on `peano-ground-hit`, `peano-ground-miss`, and `peano-var-snapshot` only because the runner compared `stdout_lines` against `["[done]"]` instead of `["[()]", "[done]"]` (since `!(seed-peano 150)` prints `[()]` first); all 54 runs exited `0` with identical `[()]|[done]` stdout (`6654fe3c4587...`) and empty stderr (`e3b0c44298fc...`).

### A. Candidate `a_only` (Stage A Exact Membership) vs `baseline` (3 alternating pairs)

| Fixture | Cap | Base Med Wall (Range) | A-only Med Wall (Range) | Speedup | Base Med CPU / RSS | A-only Med CPU / RSS | Parity |
|---|---:|---|---|---:|---|---|---|
| `peano-k150` | 90s | 4.714s (4.686–4.773) | 3.671s (3.664–3.689) | **1.284x** | 6.006s / 66,836 KiB | 4.969s / 67,196 KiB | 3/3 EQ (`[true]`) |
| `peano-k300-90s` | 90s | 32.996s (32.640–33.021) | 26.241s (25.808–26.781) | **1.257x** | 43.777s / 365,064 KiB | 36.792s / 363,052 KiB | 3/3 EQ (`[true]`) |
| `peano-k300-10s` | 10s | 10.027s (10.027–10.027) | 10.027s (10.027–10.030) | 1.000x | 18.023s / 200,920 KiB | 18.223s / 208,804 KiB | 3/3 TIMEOUT |
| `peano-ground-hit` | 60s | 3.454s (3.449–3.521) | 3.416s (3.405–3.434) | 1.011x | 3.436s / 56,576 KiB | 3.397s / 56,796 KiB | 3/3 EQ (`[()]\|[done]`) |
| `peano-ground-miss` | 60s | 2.261s (2.251–2.281) | 2.273s (2.255–2.289) | 0.995x | 2.251s / 21,568 KiB | 2.260s / 21,492 KiB | 3/3 EQ (`[()]\|[done]`) |
| `peano-var-snapshot` | 60s | 3.466s (3.457–3.474) | 3.437s (3.416–3.457) | 1.009x | 6.008s / 109,520 KiB | 5.997s / 111,528 KiB | 3/3 EQ (`[()]\|[done]`) |
| `probe-runtime` | 30s | 0.346s (0.345–0.351) | 0.349s (0.349–0.356) | 0.992x | 0.344s / 20,688 KiB | 0.346s / 20,996 KiB | 3/3 EQ (`[true]\|[true]\|[done]`) |
| `probe-runtime150` | 60s | 7.156s (7.154–7.236) | 7.147s (7.117–9.298) | 1.001x | 7.121s / 87,624 KiB | 7.112s / 87,412 KiB | 3/3 EQ (`[true]\|[true]\|[done]`) |
| `probe-loop150` | 30s | 0.541s (0.535–0.543) | 0.551s (0.540–0.551) | 0.983x | 0.537s / 23,200 KiB | 0.547s / 23,336 KiB | 3/3 EQ (`[true]\|[true]\|[done]`) |

### B. Candidate `b_only` (Stage B Direct Heap Writer) vs `baseline` (3 alternating pairs)

| Fixture | Cap | Base Med Wall (Range) | B-only Med Wall (Range) | Speedup | Base Med CPU / RSS | B-only Med CPU / RSS | Parity |
|---|---:|---|---|---:|---|---|---|
| `peano-k150` | 90s | 4.714s (4.689–4.731) | 3.888s (3.870–3.915) | **1.212x** | 6.021s / 66,960 KiB | 5.173s / 62,196 KiB | 3/3 EQ (`[true]`) |
| `peano-k300-90s` | 90s | 32.930s (32.902–33.227) | 24.517s (24.417–24.523) | **1.343x** | 43.700s / 346,284 KiB | 35.276s / 339,740 KiB | 3/3 EQ (`[true]`) |
| `peano-k300-10s` | 10s | 10.025s (10.022–10.027) | 10.023s (10.022–10.024) | 1.000x | 17.987s / 205,972 KiB | 20.668s / 341,308 KiB | 3/3 TIMEOUT |
| `peano-ground-hit` | 60s | 3.486s (3.484–3.534) | 2.950s (2.946–2.963) | **1.182x** | 3.467s / 56,572 KiB | 2.935s / 56,440 KiB | 3/3 EQ (`[()]\|[done]`) |
| `peano-ground-miss` | 60s | 2.288s (2.279–2.302) | 2.278s (2.272–2.291) | 1.004x | 2.275s / 21,380 KiB | 2.266s / 21,428 KiB | 3/3 EQ (`[()]\|[done]`) |
| `peano-var-snapshot` | 60s | 3.515s (3.475–3.541) | 2.129s (2.122–2.135) | **1.651x** | 6.043s / 105,176 KiB | 4.688s / 96,088 KiB | 3/3 EQ (`[()]\|[done]`) |
| `probe-runtime` | 30s | 0.347s (0.345–0.350) | 0.347s (0.347–0.370) | 1.000x | 0.345s / 20,800 KiB | 0.345s / 20,656 KiB | 3/3 EQ (`[true]\|[true]\|[done]`) |
| `probe-runtime150` | 60s | 7.162s (7.150–7.363) | 6.061s (6.051–6.110) | **1.182x** | 7.128s / 87,816 KiB | 6.030s / 87,880 KiB | 3/3 EQ (`[true]\|[true]\|[done]`) |
| `probe-loop150` | 30s | 0.540s (0.531–0.552) | 0.540s (0.536–0.548) | 1.001x | 0.537s / 22,916 KiB | 0.536s / 22,944 KiB | 3/3 EQ (`[true]\|[true]\|[done]`) |

### C. Candidate `a_plus_b` (Combined Stage A + B) vs `baseline` (3 alternating pairs)

| Fixture | Cap | Base Med Wall (Range) | A+B Med Wall (Range) | Speedup | Base Med CPU / RSS | A+B Med CPU / RSS | Parity |
|---|---:|---|---|---:|---|---|---|
| `peano-k150` | 90s | 4.773s (4.672–4.834) | 3.262s (3.247–3.365) | **1.463x** | 6.066s / 66,912 KiB | 4.562s / 62,080 KiB | 3/3 EQ (`[true]`) |
| `peano-k300-90s` | 90s | 33.119s (33.022–33.188) | 20.866s (20.797–20.933) | **1.587x** | 44.004s / 343,848 KiB | 31.634s / 342,572 KiB | 3/3 EQ (`[true]`) |
| `peano-k300-10s` | 10s | 10.024s (10.023–10.025) | 10.024s (10.023–10.025) | 1.000x | 18.080s / 205,956 KiB | 20.881s / 338,264 KiB | 3/3 TIMEOUT |
| `peano-ground-hit` | 60s | 3.458s (3.454–3.468) | 2.980s (2.946–3.007) | **1.160x** | 3.441s / 56,588 KiB | 2.963s / 56,680 KiB | 3/3 EQ (`[()]\|[done]`) |
| `peano-ground-miss` | 60s | 2.272s (2.255–2.318) | 2.223s (2.214–2.248) | 1.022x | 2.259s / 21,384 KiB | 2.212s / 21,456 KiB | 3/3 EQ (`[()]\|[done]`) |
| `peano-var-snapshot` | 60s | 3.469s (3.464–3.486) | 2.181s (2.114–2.259) | **1.590x** | 6.060s / 109,492 KiB | 4.630s / 105,284 KiB | 3/3 EQ (`[()]\|[done]`) |
| `probe-runtime` | 30s | 0.351s (0.351–0.354) | 0.353s (0.350–0.359) | 0.995x | 0.349s / 20,704 KiB | 0.351s / 20,800 KiB | 3/3 EQ (`[true]\|[true]\|[done]`) |
| `probe-runtime150` | 60s | 7.240s (7.182–7.388) | 6.098s (6.051–6.106) | **1.187x** | 7.203s / 87,792 KiB | 6.069s / 88,176 KiB | 3/3 EQ (`[true]\|[true]\|[done]`) |
| `probe-loop150` | 30s | 0.539s (0.532–0.542) | 0.545s (0.541–0.550) | 0.990x | 0.536s / 23,200 KiB | 0.541s / 23,156 KiB | 3/3 EQ (`[true]\|[true]\|[done]`) |

## 4. Full WAM Golden Suite on Combined (`a_plus_b`) Copy

- Command: `MORK_BACKEND=wam MORK_GOLDEN_TIMEOUT_S=10 cargo test --release --locked --offline --features wam,python-bridge,prolog-bridge --test golden_harness -- --nocapture`
- Result: `golden[wam] total=103 PASS=94 FAIL=1 TIMEOUT=8 CRASH=0` (`test golden ... ok`, `34.19s`).
- Diff vs `cc8207d` (`golden/status-diff.patch`, `golden/passing-diff.patch`): **empty (0 changes across all 103 examples)**.
- Non-PASS examples (identical to `cc8207d`): `matespace_small` (`FAIL`: `exp [true] act [false]`), and `TIMEOUT` (8): `holbenchmark`, `hyperpose_primes`, `matespace`, `matespace2`, `matespacefast`, `peano`, `permutations`, `scale`.
