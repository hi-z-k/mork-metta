# Historical WAM compatible Callgrind profile

Status: **completed scoped measurement** (exploratory, one process per case/backend). This continues HANDOFF item 2 only. It does not restart `baseline-run/`, does not regenerate the current VM/WAM profiles, and does not touch `multiquery/`.

## Pins and environment

| Role | Revisions | Compatible executable |
|---|---|---|
| Historical WAM (H) | app `f1207fcd5150d234ca38ba09b9928198e29b96cd`; vendored Scryer `47f2c4e7cf9232137e2d43c7190c5504eb1a0045` + the 7 patches in `history-a/patches/scryer/` | `mork-metta-historical-compatible`, SHA256 `c2afad70ec4c1fb6db0819c2b346196587fdafa595580374b09e5dd1084b76f2` |
| Current WAM (W) and VM (V) | app `eec065fe5f473517fd6dd8c9466b2ebdcd11fac1`; WAM-Core `82d2901fbfd72a4cdb905237edfa822bfff82127` | `46c0ef2d7bfab5bb60c3d1e4d687de14335fee8fa92f343f553345e207224244` (existing profiles reused) |

- Build/run image: `localhost/mork-parity-valgrind:local`, ID `7fbab6c08f415c13ed392f03d2cac046b97a9136301b6549398d25fd07cff185`, cargo/rustc 1.98.0, Valgrind/Callgrind 3.19.0. The host has no Valgrind; all builds and profiles ran in this image.
- Historical build flags: `--release --locked --offline --features wam,python-bridge,prolog-bridge`, `RUSTFLAGS=-C target-feature=+aes,+sse2`, `CARGO_TARGET_DIR` outside the source tree. Feature set matches the current compatible build. This replaces the earlier native-CPU historical build, which raised SIGILL under Valgrind.
- Inputs, frozen in `../wam-core/benchmark-63/inputs/`:
  - `comp_c1_startup_empty.metta` `92acbd15a3b741304aa99c0289a6acee73882485bf4fe5be5d9a134eda2360d8`
  - `comp_c3_direct_loop_5000.metta` `ec4dadbdd19f03f94280afeb542a287ebdb911cddeee5cb89d519a354a0392c2`
  - `comp_c5_space_exact_5000.metta` `a35c95b3eee7fd0e60a8a5d5710b65c4932bce11b7bc7d569dc8486c0813cb46`
- Host kernel `7.2.15-1-omarchy`; no CPU affinity was applied and host load was not recorded for these runs. Heavy jobs were serialized with `herdr-heavy`.

## What was produced

New artifacts live in `historical-compatible/`:

- `build-historical-compatible-01.log` — successful release build (8m33s).
- `mork-metta-historical-compatible` — the profiled executable.
- `<case>.historical.callgrind` — three raw Callgrind profiles (exit 0).
- `<case>.historical.callgrind.tree.txt` — `callgrind_annotate --inclusive=yes --tree=both --auto=no --threshold=98`.
- `<case>.historical.callgrind.txt` — `callgrind_annotate --auto=no --threshold=90`.
- `<case>.historical.stdout` / `.stderr`, `native-<case>.std{out,err}` — Callgrind-run and uninstrumented sanity outputs.
- `summary.json` — extracted counts and ratios.
- `SHA256SUMS` — hashes of the artifacts above.

The old `callgrind-3way/historical.callgrind` (181 KB, exit 132, SIGILL on unhandled instruction bytes reported by VEX; see `historical.stderr`) is preserved unchanged and remains **invalid**.

## Validation before interpreting counts

1. **Source integrity (independently reverified).** All 63 tracked files under `src/`, `vendor/`, plus `Cargo.toml` and `Cargo.lock` in `history-a/` match `f1207fc` byte-for-byte (combined manifest SHA256 `feac10719cd4833a7068754e1ce74d11e9fcb55a58990bcdd7e164b651314e9d`).
2. **Patch stack (independently reverified; base pin recorded).** All seven Scryer patches reverse-apply cleanly in reverse order to the vendored tree; patched vendor manifest SHA256 `44ad2907d3428a2813e321a7576c7b7d1ee4c2d0c833ba3d83ad61a65c24f585`. The base commit `47f2c4e` is the Scryer pin recorded by prior provenance work; it was not re-fetched in this pass.
3. **Correctness.** The compatible binary, run uninstrumented, produced exactly the pilot oracle outputs: empty, `[5000]`, `[(0)]`, exit 0. The Callgrind runs produced the same stdout and exit 0. Expected answers were observed in all profiled runs.
4. **Current-side reuse (recorded provenance, not independently reverified here).** The VM and current-WAM profiles are the existing `compatible.*` files in `../wam-core/benchmark-63/callgrind-01/`, with binary hash recorded as `46c0ef2d...`. Their stderr records the same inputs but different command/output paths and does not by itself prove the same image; image/binary provenance for those runs is recorded only. They were not regenerated, to avoid a duplicate run.

## Instruction counts (single process per case)

Counts are Callgrind `Ir` totals. Ratios are instruction-count ratios, not speed.

| Case | VM | Current WAM | Historical WAM | Current/VM | Historical/VM | Historical/Current |
|---|---:|---:|---:|---:|---:|---:|
| Empty startup | 6,687,948 | 936,096,265 | 851,388,986 | 139.97 | 127.30 | 0.910 |
| Direct loop 5000 | 115,398,864 | 967,194,684 | 870,514,674 | 8.381 | 7.544 | 0.900 |
| Exact space 5000 | 50,036,048 | 1,521,254,627 | 1,042,449,816 | 30.403 | 20.834 | 0.685 |

Phase boundaries within each WAM integration (inclusive counts from the call tree):

| Case | Historical `Wam::new` | Historical `Wam::load` | Historical `Wam::eval` | Current `Wam::new` | Current `load_from_dir` | Current `Wam::eval` |
|---|---:|---:|---:|---:|---:|---:|
| Empty startup | 845,057,698 (99.26%) | 1,411 | — | 929,695,329 (99.32%) | 1,627 | — |
| Direct loop 5000 | 845,040,321 (97.07%) | 397,674 (0.05%) | 18,704,357 (2.15%) | 929,643,856 (96.12%) | 526,183 (0.05%) | 30,573,879 (3.16%) |
| Exact space 5000 | 846,378,549 (81.19%) | 140,212,247 (13.45%) | 26,480,240 (2.54%) | 929,635,470 (61.11%) | 570,034,937 (37.47%) | 520,287 (0.03%) |

`Wam::new` and `Wam::eval` are sibling calls in `run_source`; `load`/`load_from_dir` sits between them. Percentages are of each integration's own process total. Nested inclusive counts are not additive. The VM side has no equivalent phase split in this profile, so no VM phase shares are claimed.

## Findings

1. **Historical WAM executes fewer instructions than current WAM in all three cases.** The gap is about 9% on empty startup and the direct loop, and about 31.5% on the 5000-fact space case. These are complete-integration differences: historical uses patched Scryer storage, current uses WAM-Core with MORK space hooks, and the two also differ in lowering and Scryer revision. This does not isolate WAM-Core.
2. **The space case is dominated by different storage paths.** Current WAM spends 570.0M instructions (37.5%) loading 5000 facts through `load_from_dir` and only 0.52M evaluating the match; historical spends 140.2M (13.4%) in `Wam::load` and 26.5M (2.5%) in `Wam::eval`. That is roughly 4x the per-fact insertion instructions and about 1/50th the query instructions for the current MORK-backed path in this case. This is a candidate for the space-component probe, not a wall-time result, and the stored representations/semantics differ (historical duplicate-preservation behavior is documented in `multiquery/RESULTS.md`).
3. **Startup is large in both WAM integrations.** Both spend nearly all instructions before any query: `MachineBuilder::build` is 742.2M (H) vs 741.3M (W). Current's `Wam::new` wrapper minus `MachineBuilder::build` is 188.38M instructions (hook/prelude setup in the lib-machine `Wam::new` frame); historical adds 102.8M in `consult_module_string`. Net historical startup is about 85M instructions lower. Startup sharing/reduction remains the largest candidate, consistent with the earlier `callgrind-01` report.
4. **Direct-loop dispatch.** `dispatch_loop` self cost is 87.9M (10.10% of process) historical vs 102.4M (10.59%) current; both include initialization. Inlining splits related code across many entries, so this is not a steady-state share.
5. **VM stays far below both WAM integrations in instructions**, by 127x on empty startup, 7.5–8.4x on the direct loop, and 21–30x on the space case. This is consistent in direction with the native pilot, but instruction counts under Valgrind are not elapsed time.

## Limitations

- One process per case/backend. No repetitions, dispersion, interleaving or paired analysis; these are exploratory profiles.
- Instruction counts are not native wall-time shares. Do not convert them to speedups or subtract cross-integration phases.
- H and W are different integrations (engine revision, lowering, storage, feature use, sources). H/W differences cannot be attributed to WAM-Core alone.
- The `compatible` binaries use `-C target-feature=+aes,+sse2` instead of the benchmark's native CPU flags, and run in a derived image with a different glibc. They are not the primary-experiment binaries.
- VM/current-WAM profiles reuse the earlier `callgrind-01` run; inputs and binary hash are recorded as matching, but stderr paths differ and do not by themselves prove the same image. They were not collected in the same session as the historical run.
- No CPU affinity and no host-load telemetry for these Callgrind runs; `herdr-heavy` only prevented concurrent heavy jobs.
- Historical vendor-base identity relies on the prior recorded Scryer pin plus the clean reverse patch stack; the base commit was not re-fetched.
- The historical binary's earlier native build (`implementation-pass/logs/history-a-binary`) and the invalid SIGILL profile were not used.
- Native pilot medians (`pilot-3way/results.json`) come from different binaries and are not paired with these profiles.

## Reproduction

Build (8m33s here):

```sh
herdr-heavy podman run --rm \
  -v "$HIST:/work:ro" \
  -v "$HIST/registry:/root/.cargo/registry:ro" \
  -v "$HOME/.cargo/git:/root/.cargo/git:ro" \
  -v "$OUT/target-compatible:/build:Z" \
  -w /work -e CARGO_TARGET_DIR=/build \
  -e 'RUSTFLAGS=-C target-feature=+aes,+sse2' \
  -e MORK_BACKEND=wam \
  -e PYO3_PYTHON=/opt/venv/bin/python \
  -e PYTHONPATH=/opt/venv/lib/python3.13/site-packages \
  localhost/mork-parity-valgrind:local \
  cargo build --release --locked --offline --features wam,python-bridge,prolog-bridge
```

Profile each of the three inputs (180 s cap):

```sh
herdr-heavy podman run --rm \
  -v "$OUT:/hist:Z" \
  -v "$ROOT/.scratch/wam-core/benchmark-63/inputs:/bench:ro" \
  -e PYO3_PYTHON=/opt/venv/bin/python \
  -e PYTHONPATH=/opt/venv/lib/python3.13/site-packages \
  localhost/mork-parity-valgrind:local \
  timeout 180 valgrind --tool=callgrind \
    --callgrind-out-file=/hist/CASE.historical.callgrind \
    /hist/mork-metta-historical-compatible --wam /bench/CASE.metta
```

Annotate:

```sh
callgrind_annotate --inclusive=yes --tree=both --auto=no --threshold=98 FILE.callgrind > FILE.callgrind.tree.txt
callgrind_annotate --auto=no --threshold=90 FILE.callgrind > FILE.callgrind.txt
```

## Next actions

- Build a balanced, oracle-checked native three-backend run using these same three inputs so limited native wall-time evidence sits beside the profiles.
- Extract a comparable VM initialization/evaluation boundary, or record explicitly that the VM public CLI has no such split.
- Continue the component probes for space insertion/query and startup sharing; do not treat the c5 insertion/eval instruction split as a wall-time share.
- `baseline-run/` remains paused (its `run.log` contains only the heavy-lock wait line) and was not resumed here.
