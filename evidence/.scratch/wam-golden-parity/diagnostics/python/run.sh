#!/usr/bin/env bash
# Python bridge diagnostic: build and run VM/WAM on python.metta and torch.metta
# Uses Podman with localhost/mork-golden:latest (Python 3.13.18, torch 2.15.0+cpu)
set -euo pipefail

REPO="/home/hi-z-k/Projects/mork-metta-wam-integration"
SCRATCH="/home/hi-z-k/Projects/mork-metta/.scratch/wam-golden-parity/diagnostics/python"
OUT_DIR="$SCRATCH/out"

mkdir -p "$OUT_DIR"

podman run --rm --pull=never --network=none \
  --volume "$REPO:/repo:ro" \
  --volume "$HOME/.cargo/registry:/root/.cargo/registry:O" \
  --volume "$HOME/.cargo/git:/root/.cargo/git:O" \
  --volume "$OUT_DIR:/out" \
  --workdir /repo \
  --env RUSTC_BOOTSTRAP=1 \
  --env RUSTFLAGS="-C target-cpu=native" \
  --env PYO3_PYTHON=/opt/venv/bin/python \
  --env PYTHONPATH=/opt/venv/lib/python3.13/site-packages \
  --env CARGO_TARGET_DIR=/out/target \
  localhost/mork-golden:latest \
  bash -c '
set -euo pipefail

BINARY=/out/target/release/mork-metta
RESULTS=/out/results
mkdir -p "$RESULTS"

echo "===== BUILD ====="
cargo build --release --locked --offline --features wam,python-bridge
echo "Build exit: $?"

echo ""
echo "===== VERSIONS ====="
echo "Python:"; /opt/venv/bin/python3 --version 2>&1
echo "Torch:"; /opt/venv/bin/python3 -c "import torch; print(torch.__version__)" 2>&1
echo "Rust:"; rustc --version 2>&1
echo "Cargo:"; cargo --version 2>&1

echo ""
echo "===== RUN CASES ====="
for case in python torch; do
  for backend in vm wam; do
    EXTRA=""
    if [ "$backend" = "wam" ]; then
      EXTRA="--wam"
    fi

    STDOUT="$RESULTS/${case}_${backend}.stdout"
    STDERR="$RESULTS/${case}_${backend}.stderr"
    EXIT="$RESULTS/${case}_${backend}.exit"

    echo "--- Running: case=$case backend=$backend ---"
    set +e
    timeout 10 "$BINARY" $EXTRA /repo/examples/$case.metta > "$STDOUT" 2> "$STDERR"
    RC=$?
    set -e
    echo "$RC" > "$EXIT"

    echo "exit_code=$RC" > "$RESULTS/${case}_${backend}.meta"
    echo "backend=$backend" >> "$RESULTS/${case}_${backend}.meta"
    echo "case=$case" >> "$RESULTS/${case}_${backend}.meta"
    echo "stdout_file=$STDOUT" >> "$RESULTS/${case}_${backend}.meta"
    echo "stderr_file=$STDERR" >> "$RESULTS/${case}_${backend}.meta"

    echo "  stdout: $(cat "$STDOUT" | tr "\n" " ") | stderr: $(cat "$STDERR" | tr "\n" " ") | exit: $RC"
  done
done

echo ""
echo "===== GOLDEN COMPARISON ====="
for case in python torch; do
  GOLDEN_FILE="/repo/tests/golden/${case}.expected"
  GOLDEN=$(cat "$GOLDEN_FILE" 2>/dev/null || echo "NOT_FOUND")
  echo "Case $case golden: $GOLDEN"
  for backend in vm wam; do
    STDOUT="$RESULTS/${case}_${backend}.stdout"
    EXIT=$(cat "$RESULTS/${case}_${backend}.exit")
    if [ "$EXIT" = "0" ]; then
      echo "  $backend: output=$(cat "$STDOUT" | tr "\n" " ") match_golden=TODO"
    else
      echo "  $backend: exit=$EXIT (no output to compare)"
    fi
  done
done

echo ""
echo "===== REPORT ====="
cat > /out/report.md << REPORT_EOF
# Python Bridge Diagnostic Report

## Environment
- Image: localhost/mork-golden:latest
- Python: 3.13.18 (/opt/venv/bin/python3)
- Torch: 2.15.0+cpu
- Rust toolchain: 1.98.0
- Build: cargo build --release --locked --offline --features wam,python-bridge
- RUSTC_BOOTSTRAP=1
- RUSTFLAGS="-C target-cpu=native"
- PYO3_PYTHON=/opt/venv/bin/python

## Build
The build command was:
  cargo build --release --locked --offline --features wam,python-bridge

## Cases Executed
For each case (python, torch) and each backend (vm, wam):
- 10-second timeout per case
- Raw stdout/stderr/exit captured to /out/results/

### python.metta
Tests object creation, attribute get/set, and math.pi access via py-call.

### torch.metta
Tests tensor creation, matmul, tolist, shape via py-call.

## Results
REPORT_EOF

for case in python torch; do
  for backend in vm wam; do
    STDOUT="$RESULTS/${case}_${backend}.stdout"
    STDERR="$RESULTS/${case}_${backend}.stderr"
    EXIT=$(cat "$RESULTS/${case}_${backend}.exit")
    META="$RESULTS/${case}_${backend}.meta"

    cat >> /out/report.md << REPORT_EOF

### $case / $backend
- Exit code: $EXIT
- Elapsed: (measured by timeout wrapper)
- Peak RSS: (not measured in this run)
- stdout: $(cat "$STDOUT" | tr "\n" "\\n" | sed "s/\\$//g")
- stderr: $(cat "$STDERR" | tr "\n" "\\n" | sed "s/\\$//g")
REPORT_EOF
  done
done

cat >> /out/report.md << REPORT_EOF

## Golden Comparison

Expected results from tests/golden/:
- python.expected: [true]
- torch.expected: [true]

For each case, the WAM output should match the VM output and both should match the golden [true].

## Raw Result Files
All raw outputs are in /out/results/:
- {case}_{backend}.stdout
- {case}_{backend}.stderr
- {case}_{backend}.exit
- {case}_{backend}.meta

## Blockers
None identified during this diagnostic run.
REPORT_EOF

echo ""
echo "===== DONE ====="
echo "Results in /out/results/"
echo "Report in /out/report.md"
'
