#!/usr/bin/env bash
set -eu

repo=$1
stage=$2
evidence=$3
cd "$stage"

export CARGO_BUILD_JOBS=3
export CARGO_TARGET_DIR="$repo/target"
export RUSTC_BOOTSTRAP=1
export RUSTFLAGS='-C target-cpu=native'
export PYO3_PYTHON=/opt/miniconda3/bin/python3.13
export LD_LIBRARY_PATH=/opt/miniconda3/lib
export PYTHONHOME=/opt/miniconda3
export PYTHONPATH="$repo/.scratch/native-wam-core/run/python-support"
export SWI_HOME_DIR="$HOME/.local/swipl/swipl"
export MORK_METTA_LIBSWIPL="$SWI_HOME_DIR/lib/x86_64-linux/libswipl.so.10"

herdr-heavy cargo build --locked --release --features wam --message-format=json \
    > "$evidence/pinned-build.jsonl" 2> "$evidence/pinned-build.log"
cp --reflink=auto "$CARGO_TARGET_DIR/release/mork-metta" "$evidence/candidate-cli"
herdr-heavy env MORK_BACKEND=wam cargo test --locked --release --all-features \
    -- --test-threads=2 --nocapture > "$evidence/pinned-all-features.log" 2>&1
