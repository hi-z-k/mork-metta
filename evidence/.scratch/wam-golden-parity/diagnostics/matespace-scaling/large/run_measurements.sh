#!/usr/bin/env bash
# Measure WAM matespace2 at K=10,20,40,80 using the existing baseline binary.
# Fresh process per case, 10s cap each.
set -euo pipefail

BASELINE="/home/hi-z-k/Projects/mork-metta/.scratch/wam-golden-parity/diagnostics/baseline-bin"
INPUTS_DIR="/home/hi-z-k/Projects/mork-metta/.scratch/wam-golden-parity/diagnostics/matespace-scaling/large/inputs"
OUTPUTS_DIR="/home/hi-z-k/Projects/mork-metta/.scratch/wam-golden-parity/diagnostics/matespace-scaling/large/outputs"
RAW_DIR="/home/hi-z-k/Projects/mork-metta/.scratch/wam-golden-parity/diagnostics/matespace-scaling/large/raw"

mkdir -p "$OUTPUTS_DIR" "$RAW_DIR"

# TSV header - peak_rss_kb is "unavailable" if not captured, never 0 as a measured value
echo -e "case\tbackend\texit\telapsed_ms\tpeak_rss_kb\tstdout\tstderr\tverdict" > "$OUTPUTS_DIR/results.tsv"

run_case() {
    local input_file="$1"
    local case_name="$2"

    local stdout_file="$RAW_DIR/${case_name}.stdout"
    local stderr_file="$RAW_DIR/${case_name}.stderr"

    local start_ns end_ns elapsed_ms
    local exit_code=0
    local peak_rss="unavailable"

    start_ns=$(date +%s%N)

    # Run in background so we can sample /proc/<pid>/status for RSS
    set +e
    timeout 10 "$BASELINE" --wam "$input_file" > "$stdout_file" 2> "$stderr_file" &
    local pid=$!
    local max_rss=0
    local rss_available=0

    # Poll /proc/<pid>/status for VmHWM while process is running
    while kill -0 "$pid" 2>/dev/null; do
        if [ -r "/proc/$pid/status" ]; then
            local rss_line
            rss_line=$(grep -E '^VmHWM:' "/proc/$pid/status" 2>/dev/null || true)
            if [ -n "$rss_line" ]; then
                local rss_val
                rss_val=$(echo "$rss_line" | awk '{print $2}')
                if [ -n "$rss_val" ] && [ "$rss_val" -gt "$max_rss" ] 2>/dev/null; then
                    max_rss=$rss_val
                    rss_available=1
                fi
            fi
        fi
        sleep 0.05
    done
    wait "$pid"
    exit_code=$?
    set -e

    end_ns=$(date +%s%N)
    elapsed_ms=$(( (end_ns - start_ns) / 1000000 ))

    if [ "$rss_available" -eq 1 ]; then
        peak_rss="$max_rss"
    fi

    # Extract count from stdout
    local stdout_content stderr_content
    stdout_content=$(cat "$stdout_file" 2>/dev/null || echo "")
    stderr_content=$(cat "$stderr_file" 2>/dev/null || echo "")

    local verdict="UNKNOWN"
    if [ $exit_code -eq 124 ]; then
        verdict="TIMEOUT"
    elif [ $exit_code -ne 0 ]; then
        verdict="ERROR"
    else
        # Extract the number from stdout (it's just a number like "11" or "[760]")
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
    stdout_escaped=$(printf '%s' "$stdout_content" | tr '\n' ' ' | tr '\t' ' ')
    stderr_escaped=$(printf '%s' "$stderr_content" | tr '\n' ' ' | tr '\t' ' ')

    echo -e "${case_name}\twam\t${exit_code}\t${elapsed_ms}\t${peak_rss}\t${stdout_escaped}\t${stderr_escaped}\t${verdict}" >> "$OUTPUTS_DIR/results.tsv"

    echo "  ${case_name}: exit=${exit_code} elapsed=${elapsed_ms}ms rss=${peak_rss} verdict=${verdict}"
}

# Run all cases
for k in 10 20 40 80; do
    run_case "$INPUTS_DIR/matespace2_K${k}.metta" "matespace2_K${k}"
done

echo ""
echo "=== RESULTS ==="
cat "$OUTPUTS_DIR/results.tsv"
