#!/usr/bin/env bash
set -u
root="$(cd "$(dirname "$0")/.." && pwd)"
logs="$root/implementation-pass/logs"
container() {
  local repo="$1" registry="$2"
  shift 2
  podman run --rm -v "$repo:/work" -v "$registry:/root/.cargo/registry" \
    -v /home/hi-z-k/.cargo/git:/root/.cargo/git:ro \
    -v mork-golden-target:/work/target-docker:Z \
    -v "$logs:/result" -v "$root/diagnostics/divisor-smoke:/probe:ro" \
    -w /work -e CARGO_TARGET_DIR=/work/target-docker -e RUSTC_BOOTSTRAP=1 \
    -e 'RUSTFLAGS=-C target-cpu=native' -e MORK_BACKEND=wam \
    -e PYO3_PYTHON=/opt/venv/bin/python -e PYTHONPATH=/opt/venv/lib/python3.13/site-packages \
    localhost/mork-parity:local "$@"
}
rc=0
container "$root/implementation-pass/repo" "$root/layer-verify/cargo-registry" \
    cargo test --release --locked --offline --features wam,python-bridge,prolog-bridge \
    > "$logs/prototypes.log" 2>&1 || rc=$?
printf 'prototype suite\t%s\n' "$rc" | tee "$logs/status.tsv"
if [ "$rc" != 0 ]; then tail -n 24 "$logs/prototypes.log"; fi
hist=0
container "$root/history-a" "$root/history-a/registry" sh -ec '
  cargo build --release --locked --offline --features wam
  cp /work/target-docker/release/mork-metta /result/history-a-binary
  for run in 1 2; do
    start=$(date +%s%N)
    timeout 10 /result/history-a-binary --wam /probe/divisor.metta > "/result/history-a-$run.stdout"
    end=$(date +%s%N)
    test "$(cat "/result/history-a-$run.stdout")" = "[true]"
    printf "%s\t%s\n" "$run" "$((end-start))"
  done
' > "$logs/history-a.log" 2>&1 || hist=$?
printf 'historical executable\t%s\n' "$hist" | tee -a "$logs/status.tsv"
if [ "$hist" != 0 ]; then tail -n 24 "$logs/history-a.log"; fi
exit $((rc != 0 || hist != 0))
