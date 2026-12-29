#!/usr/bin/env bash
set -euo pipefail
ROOT="${1:-/project}"
IMAGE="${IMAGE:-localhost/mork-parity@sha256:794a6fce4f471efeafdfa5a1408b145f628fa1d5ad00b84b1b9c7c7027d9487f}"
SRC="${2:-$ROOT/.scratch/wam-component-profiling/phase-instrumentation/src-eec065f-instrumented}"
TARGET_DIR="${3:-$ROOT/.scratch/wam-component-profiling/phase-instrumentation/target-instrumented}"
podman run --rm \
  -v "$ROOT:/project:Z" \
  -w "$SRC" \
  -e RUSTC_BOOTSTRAP=1 \
  -e RUSTFLAGS="-C target-cpu=native" \
  -e CARGO_TARGET_DIR="$TARGET_DIR" \
  "$IMAGE" \
  cargo build --release --features wam,phase_profile
