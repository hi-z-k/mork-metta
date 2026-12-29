#!/usr/bin/env bash
set -u
cd /home/hi-z-k/Projects/mork-metta-wam-integration || exit 1
results=/home/hi-z-k/Projects/mork-metta/.scratch/wam-core-build
export CARGO_TARGET_DIR=/home/hi-z-k/Projects/mork-metta/target
export RUSTC_BOOTSTRAP=1
export RUSTFLAGS="-C target-cpu=native"
MORK_BACKEND=wam cargo test --release --locked --offline --features wam --test golden_harness     >"$results/T04-wam.stdout" 2>"$results/T04-wam.stderr"
wam_code=$?
awk 'NR==3 {print "WAM", $0}' tests/golden/STATUS-wam.md
if (( wam_code != 0 )); then
    tail -16 "$results/T04-wam.stdout" >&2
    exit "$wam_code"
fi
python "$results/benchmark-release.py" "$CARGO_TARGET_DIR/release/mork-metta" "$PWD" >"$results/T04-benchmark.tsv"
benchmark_code=$?
cat "$results/T04-benchmark.tsv"
exit "$benchmark_code"
