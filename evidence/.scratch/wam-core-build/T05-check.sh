#!/usr/bin/env bash
set -eu
cd /home/hi-z-k/Projects/mork-metta-wam-integration
output=/home/hi-z-k/Projects/mork-metta/.scratch/wam-core-build
export CARGO_TARGET_DIR=/home/hi-z-k/Projects/mork-metta/target
export CARGO_NET_GIT_FETCH_WITH_CLI=true
export GIT_TERMINAL_PROMPT=0
export RUSTC_BOOTSTRAP=1
export RUSTFLAGS="-C target-cpu=native"
export MORK_BACKEND=wam
if cargo test --release --locked --features wam --tests >"$output/T05.stdout" 2>"$output/T05.stderr"; then
    awk '/test result:/ { print }' "$output/T05.stdout"
    awk 'NR==3 { print "WAM", $0 }' tests/golden/STATUS-wam.md
else
    code=$?
    awk '/^error/{report=1} report' "$output/T05.stderr" | head -15 >&2
    tail -15 "$output/T05.stdout" >&2
    exit "$code"
fi
