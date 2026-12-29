#!/usr/bin/env bash
set -u
repo=$1
evidence=$2
export CARGO_BUILD_JOBS=3 CARGO_TARGET_DIR="$repo/target"
export RUSTC_BOOTSTRAP=1 RUSTFLAGS='-C target-cpu=native'
export PYO3_PYTHON=/opt/miniconda3/bin/python3.13 PYTHONHOME=/opt/miniconda3
export LD_LIBRARY_PATH=/opt/miniconda3/lib
export PYTHONPATH="$repo/.scratch/native-wam-core/run/python-support"
export SWI_HOME_DIR="$HOME/.local/swipl/swipl"
export MORK_METTA_LIBSWIPL="$SWI_HOME_DIR/lib/x86_64-linux/libswipl.so.10"
failed=0
verify() {
    local slug=$1
    shift
    local wt
    wt=$(cat "$evidence/$slug.worktree") || return 1
    local log="$evidence/${slug:0:2}-tests.log"
    (
        cd "$wt" &&
        herdr-heavy "$@"
    ) > "$log" 2>&1
    local code=$?
    printf '%s exit %s\n' "$slug" "$code"
    rg '^(error[:\[]|test result:|golden\[)' "$log" | tail -12
    if [ "$code" -ne 0 ]; then failed=1; fi
}
verify 02-prolog-bridge cargo test --locked --release --features wam,prolog-bridge --test wam_metta -- --test-threads=2
verify 03-python-bridge cargo test --locked --release --features wam,python-bridge --test python_method_parity --test wam_metta -- --test-threads=2
verify 04-query-execution cargo test --locked --release --features wam --test wam_smoke --test wam_install --test wam_bulk_load -- --test-threads=2
verify 05-startup-and-loading cargo test --locked --release --features wam --test wam_startup_correctness --test wam_bulk_load --test wam_ground_fact_install -- --test-threads=2
verify 06-golden-regressions env MORK_BACKEND=wam cargo test --locked --release --all-features --test golden_harness --test parser_roundtrip -- --nocapture --test-threads=2
exit "$failed"
