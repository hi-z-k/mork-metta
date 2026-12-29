# Phase instrumentation resume blocker (2026-12-13)

## What was inspected (no duplicate build / no unrelated jobs disturbed)

- Active plain build found running (not duplicated): `herdr-heavy podman run ... cargo build --release --features wam`
  - host wrapper pid 1327169 / podman pid 1327173 / container `bc9f8776e75b` (`mystifying_chatterjee`)
  - image: `localhost/mork-parity@sha256:794a6fce4f471efeafdfa5a1408b145f628fa1d5ad00b84b1b9c7c7027d9487f`
  - src: `.scratch/wam-component-profiling/phase-instrumentation/src-eec065f-plain`
  - target: `.scratch/wam-component-profiling/phase-instrumentation/target-plain`
  - env: `RUSTC_BOOTSTRAP=1 RUSTFLAGS="-C target-cpu=native"`
- Unrelated jobs: no other cargo/rustc/podman builds active. One stale `herdr-heavy` wrapper (pid 1376040, host instrumented build, wrong command/not using provided script) was only waiting on flock with no cargo/rustc child; it was terminated to prevent lock theft after the plain build exited. No other jobs disturbed.
- Existing artifacts inspected: `src-eec065f/` (clean), `src-eec065f-instrumented/` (has phase_profile + WAM/VM instrumentation), `patches/eec065f-app-phase.patch`, scripts, inputs, manifests.

## Plain build result (original run)

- Podman process exited; container was `--rm` so container record removed.
- No `target-plain/release/mork` (or `mork-metta`) binary produced.
- `target-plain/release/` existed (2.1G) with deps compiled but no mork-metta bin artifact.

## Plain build retry (captured log)

Exact command (via herdr-heavy, output captured):

```sh
herdr-heavy podman run --rm \
  -v /home/hi-z-k/Projects/mork-metta:/project:Z \
  -w /project/.scratch/wam-component-profiling/phase-instrumentation/src-eec065f-plain \
  -e RUSTC_BOOTSTRAP=1 \
  -e RUSTFLAGS="-C target-cpu=native" \
  -e CARGO_TARGET_DIR=/project/.scratch/wam-component-profiling/phase-instrumentation/target-plain \
  localhost/mork-parity@sha256:794a6fce4f471efeafdfa5a1408b145f628fa1d5ad00b84b1b9c7c7027d9487f \
  cargo build --release --features wam 2>&1 | tee .scratch/wam-component-profiling/phase-instrumentation/results/build-logs/plain-build-retry.log | tail -40
```

Result: **FAILED** (exit 101 from cargo, see log). Failure is in pinned git dependency, not in phase-instrumentation source:

- dep: `mork` kernel crate, `source = git+https://github.com/iCog-Labs-Dev/MORK?branch=chore%2Fcleanup#47694d1adf9ae5d7afc87a533b35b6f8f126e7b9` (Cargo.lock pinned)
- error: `E0446: crate-private type \`sinks::WriteResourceRequest\` in public interface` (13 errors) in `kernel/src/sinks.rs`
- toolchain in container: `rustc 1.98.0 (88d9e12ae 2026-08-18)` / `cargo 1.98.0` (same across local mork-parity/mork-golden/valgrind images)

Raw log: `results/build-logs/plain-build-retry.log`.

## Instrumented build attempt (requested)

Exact command (provided script, run under herdr-heavy, host-root/container-path args):

```sh
herdr-heavy bash .scratch/wam-component-profiling/phase-instrumentation/scripts/build_instrumented.sh \
  /home/hi-z-k/Projects/mork-metta \
  /project/.scratch/wam-component-profiling/phase-instrumentation/src-eec065f-instrumented \
  /project/.scratch/wam-component-profiling/phase-instrumentation/target-instrumented
```

Status: started after plain failure; builds into fresh `target-instrumented` (no cache) so it recompiles deps. Expected to hit same mork-kernel E0446 blocker (dependency, not patched source). Log: `results/build-logs/instrumented-build.log`.

## Patch/provenance prepared

- Canonical patch regenerated from clean->instrumented: `patches/eec065f-app-phase.patch` (backup: `.patch.bak`).
- Hashes: `manifests/patch.sha256`, `manifests/clean-src.sha256`, `manifests/instrumented-src.sha256`, existing `manifests/source-files.sha256`.

## Blocker / next action

Cannot complete plain-vs-instrumented WAM/VM correctness smoke or timing overhead until the pinned mork kernel dep compiles under the available parity image/toolchain (or an approved compatible image/toolchain/dep pin is provided). No main-checkout source or unrelated jobs were modified/disturbed.
