#!/usr/bin/env bash
# Peano performance instrumentation runner (disposable copy only).
# Modifies nothing in the source tree; all output goes to /out/diagnostics/.
set -euo pipefail

OUT_DIR="/out/diagnostics"
mkdir -p "$OUT_DIR"

BINARY="/out/target/release/mork-metta"

# Write results.tsv header
printf 'K\trun\texit_code\telapsed_s\tmatch_calls\tmatch_atoms_ns\tcandidate_paths\tdecoded\treturned_rows\tstatus\n' > "$OUT_DIR/results.tsv"

for K in 25 50 100 150 200; do
  for run in 1 2; do
    METTA_FILE="/repo/examples/peano_K${K}.metta"
    STDOUT_FILE="$OUT_DIR/K${K}_run${run}.stdout"
    STDERR_FILE="$OUT_DIR/K${K}_run${run}.stderr"

    echo "--- Running: K=$K run=$run ---"

    START_NS=$(date +%s%N)
    set +e
    MORK_SPACE_STATS=1 timeout 10 "$BINARY" --wam "$METTA_FILE" > "$STDOUT_FILE" 2> "$STDERR_FILE"
    RC=$?
    set -e
    END_NS=$(date +%s%N)

    # Compute elapsed seconds with 4 decimal places using awk
    ELAPSED_S=$(awk -v s="$START_NS" -v e="$END_NS" 'BEGIN { printf "%.4f", (e - s) / 1000000000 }')

    STATUS="PASS"
    if [ "$RC" -eq 124 ]; then
      STATUS="TIMEOUT"
    elif [ "$RC" -ne 0 ]; then
      STATUS="FAIL"
    fi

    # Extract aggregate stats from stderr (last MORK_STATS_TOTAL line = cumulative totals)
    STATS_LINE=$(grep 'MORK_STATS_TOTAL' "$STDERR_FILE" | tail -1 || true)
    MATCH_CALLS=$(echo "$STATS_LINE" | sed 's/.*matches=\([0-9]*\).*/\1/' || echo "0")
    MATCH_NS=$(echo "$STATS_LINE" | sed 's/.*match_atoms_ns=\([0-9]*\).*/\1/' || echo "0")
    CANDIDATES=$(echo "$STATS_LINE" | sed 's/.*candidates=\([0-9]*\).*/\1/' || echo "0")
    DECODED=$(echo "$STATS_LINE" | sed 's/.*decoded=\([0-9]*\).*/\1/' || echo "0")
    RETURNED=$(echo "$STATS_LINE" | sed 's/.*returned=\([0-9]*\).*/\1/' || echo "0")

    # Default to 0 if extraction failed or stats line missing (e.g. timeout)
    if [ -z "$STATS_LINE" ]; then
      MATCH_CALLS=0
      MATCH_NS=0
      CANDIDATES=0
      DECODED=0
      RETURNED=0
    fi

    printf '%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\n' \
      "$K" "$run" "$RC" "$ELAPSED_S" "$MATCH_CALLS" "$MATCH_NS" "$CANDIDATES" "$DECODED" "$RETURNED" "$STATUS" >> "$OUT_DIR/results.tsv"

    echo "  K=$K run=$run: exit=$RC elapsed=${ELAPSED_S}s status=$STATUS matches=${MATCH_CALLS} candidates=${CANDIDATES}"
  done
done

echo ""
echo "===== RESULTS ====="
cat "$OUT_DIR/results.tsv"
