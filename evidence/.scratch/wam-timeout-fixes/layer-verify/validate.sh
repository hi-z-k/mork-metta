#!/usr/bin/env bash
set -u
trial_root="$(cd "$(dirname "$0")/.." && pwd)"
out="$trial_root/layer-verify/logs"
run_layer() {
  local label="$1" work="$2"
  shift 2
  local rc=0
  podman run --rm \
    -v "$work:/work" \
    -v /home/hi-z-k/.cargo/registry:/root/.cargo/registry:ro \
    -v /home/hi-z-k/.cargo/git:/root/.cargo/git:ro \
    -v mork-golden-target:/work/target-docker:Z \
    -w /work \
    -e CARGO_TARGET_DIR=/work/target-docker \
    -e RUSTC_BOOTSTRAP=1 -e 'RUSTFLAGS=-C target-cpu=native' \
    -e PYO3_PYTHON=/opt/venv/bin/python \
    -e PYTHONPATH=/opt/venv/lib/python3.13/site-packages \
    -e MORK_BACKEND=wam \
    localhost/mork-parity:local "$@" > "$out/$label.log" 2>&1 || rc=$?
  printf '%s\t%s\n' "$label" "$rc" | tee -a "$out/results.tsv"
  if (( rc != 0 )); then tail -n 16 "$out/$label.log"; fi
}
printf 'layer\texit\n' > "$out/results.tsv"
run_layer 01-golden-foundation "$trial_root/layer-verify/badadc8" \
  cargo test --release --locked --offline --test parser_roundtrip
run_layer 02-wam-mork-foundation "$trial_root/layer-verify/0d57d9f" \
  cargo test --release --locked --offline --features wam --test wam_smoke --test wam_install --test wam_metta
run_layer 03-04-parity "$trial_root/layer-verify/parity" \
  cargo test --release --locked --offline --features wam,python-bridge,prolog-bridge
awk -F '\t' 'NR>1 && $2 != 0 { bad=1 } END { exit bad }' "$out/results.tsv"
