#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

podman build -f "$ROOT/docker/golden.Dockerfile" -t mork-golden - < /dev/null

if [ "${MORK_BACKEND:-vm}" = "wam" ]; then
    FEATURES="python-bridge,wam"
else
    FEATURES="python-bridge"
fi

podman run --rm \
    -v "$ROOT:/work:Z" \
    -v mork-golden-target:/target-docker:Z \
    -e CARGO_TARGET_DIR=/target-docker \
    -e RUSTFLAGS="-C target-cpu=native" \
    -e MORK_BACKEND="${MORK_BACKEND:-vm}" \
    -w /work \
    mork-golden \
    cargo test --release --features "$FEATURES" --test golden_harness
