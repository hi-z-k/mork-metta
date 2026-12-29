#!/bin/sh
set -eu

out=/work/out/diagnostics/followup
mkdir -p "$out"
printf 'K\trun\texit_code\telapsed_s\tmatch_calls\tinput_ns\tmatch_atoms_ns\toutput_ns\thook_returned\tcandidates\tdecoded\tstatus\n' > "$out/results.tsv"

for k in 100 150; do
    for run in 1 2; do
        f="$out/K${k}_run${run}"
        start=$(date +%s%N)
        set +e
        timeout 10 /work/out/target/release/mork-metta --wam "/work/examples/peano_K${k}.metta" > "$f.stdout" 2> "$f.stderr"
        rc=$?
        set -e
        end=$(date +%s%N)
        wall=$(awk -v s="$start" -v e="$end" 'BEGIN { printf "%.4f", (e-s)/1000000000 }')
        stats=$(grep MORK_STATS_TOTAL "$f.stderr" | tail -1 || true)
        stat() { printf '%s' "$stats" | sed -n "s/.*$1=\([0-9]*\).*/\1/p"; }
        calls=$(stat matches)
        input=$(stat input_ns)
        match=$(stat match_atoms_ns)
        output=$(stat output_ns)
        hook_returned=$(stat hook_returned)
        candidates=$(stat candidates)
        decoded=$(stat decoded)
        status=PASS
        if [ "$rc" -eq 124 ]; then status=TIMEOUT; elif [ "$rc" -ne 0 ]; then status=FAIL; fi
        printf '%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\n' \
            "$k" "$run" "$rc" "$wall" "$calls" "$input" "$match" "$output" \
            "$hook_returned" "$candidates" "$decoded" "$status" >> "$out/results.tsv"
    done
done

cat "$out/results.tsv"
