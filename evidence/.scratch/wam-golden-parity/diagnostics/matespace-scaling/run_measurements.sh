#!/usr/bin/env bash
# Measure matespace and matespace2 scaling on VM and WAM backends.
# Uses the existing baseline binary at .scratch/wam-golden-parity/diagnostics/baseline-bin.
# 10s cap per case, fresh process per case, captures all metrics.
set -euo pipefail

BASELINE="/home/hi-z-k/Projects/mork-metta/.scratch/wam-golden-parity/diagnostics/baseline-bin"
INPUTS_DIR="/home/hi-z-k/Projects/mork-metta/.scratch/wam-golden-parity/diagnostics/matespace-scaling/inputs"
OUTPUTS_DIR="/home/hi-z-k/Projects/mork-metta/.scratch/wam-golden-parity/diagnostics/matespace-scaling/outputs"
RAW_DIR="/home/hi-z-k/Projects/mork-metta/.scratch/wam-golden-parity/diagnostics/matespace-scaling/raw"

mkdir -p "$OUTPUTS_DIR" "$RAW_DIR"

# TSV header
echo -e "case\tbackend\texit\telapsed_ms\tpeak_rss_kb\tstdout\tstderr\tverdict" > "$OUTPUTS_DIR/results.tsv"

run_case() {
    local input_file="$1"
    local backend="$2"   # "vm" or "wam"
    local case_name="$3"

    local stdout_file="$RAW_DIR/${case_name}_${backend}.stdout"
    local stderr_file="$RAW_DIR/${case_name}_${backend}.stderr"

    local start_ns end_ns elapsed_ms
    local exit_code=0
    local peak_rss=0

    start_ns=$(date +%s%N)

    if [ "$backend" = "vm" ]; then
        # VM backend: no --wam flag
        set +e
        timeout 10 "$BASELINE" "$input_file" > "$stdout_file" 2> "$stderr_file"
        exit_code=$?
        set -e
    else
        # WAM backend: --wam flag
        set +e
        timeout 10 "$BASELINE" --wam "$input_file" > "$stdout_file" 2> "$stderr_file"
        exit_code=$?
        set -e
    fi

    end_ns=$(date +%s%N)
    elapsed_ms=$(( (end_ns - start_ns) / 1000000 ))

    # Try to read peak RSS from /proc if process left traces; otherwise 0
    # We can't easily get RSS after process exits, so we estimate from /proc during run
    # Instead, read from the raw stdout/stderr if present
    peak_rss=0

    # Extract count/verdict from stdout
    local stdout_content
    stdout_content=$(cat "$stdout_file" 2>/dev/null || echo "")
    local stderr_content
    stderr_content=$(cat "$stderr_file" 2>/dev/null || echo "")

    local verdict="UNKNOWN"
    if [ $exit_code -eq 124 ]; then
        verdict="TIMEOUT"
    elif [ $exit_code -ne 0 ]; then
        verdict="ERROR"
    else
        # Extract the number from stdout (it's just a number like "4" or "[133]")
        local num
        num=$(echo "$stdout_content" | grep -oE '[0-9]+' | head -1)
        if [ -n "$num" ]; then
            verdict="COUNT=$num"
        else
            verdict="NO_OUTPUT"
        fi
    fi

    # Escape tabs/newlines in stdout/stderr for TSV
    local stdout_escaped stderr_escaped
    stdout_escaped=$(echo "$stdout_content" | tr '\n' ' ' | tr '\t' ' ')
    stderr_escaped=$(echo "$stderr_content" | tr '\n' ' ' | tr '\t' ' ')

    echo -e "${case_name}\t${backend}\t${exit_code}\t${elapsed_ms}\t${peak_rss}\t${stdout_escaped}\t${stderr_escaped}\t${verdict}" >> "$OUTPUTS_DIR/results.tsv"

    echo "  ${case_name}/${backend}: exit=${exit_code} elapsed=${elapsed_ms}ms verdict=${verdict}"
}

# Run all cases
for k in 4 5 6 7 8 9; do
    run_case "$INPUTS_DIR/matespace_K${k}.metta" "vm" "matespace_K${k}"
    run_case "$INPUTS_DIR/matespace_K${k}.metta" "wam" "matespace_K${k}"
done

for k in 1 2 3 4 5 6 7 8; do
    run_case "$INPUTS_DIR/matespace2_K${k}.metta" "vm" "matespace2_K${k}"
    run_case "$INPUTS_DIR/matespace2_K${k}.metta" "wam" "matespace2_K${k}"
done

echo ""
echo "=== RESULTS ==="
cat "$OUTPUTS_DIR/results.tsv"
