#!/bin/sh
set -eu
cd /trial/peano-integration
out=/trial/peano-results
printf 'binary\tK\trun\texit\twall_ns\n' > "$out/results.tsv"
for run in 1 2; do
  for k in 100 150 300; do
    for sample in baseline prototype; do
      input="$out/peano_K$k.metta"
      if [ "$k" = 300 ]; then input=examples/peano.metta; fi
      prefix="$out/${sample}_K${k}_${run}"
      start=$(date +%s%N)
      rc=0
      timeout 10 "$out/$sample" --wam "$input" > "$prefix.stdout" 2> "$prefix.stderr" || rc=$?
      elapsed=$(($(date +%s%N) - start))
      printf '%s\t%s\t%s\t%s\t%s\n' "$sample" "$k" "$run" "$rc" "$elapsed" >> "$out/results.tsv"
      if [ "$rc" = 0 ]; then
        test "$(cat "$prefix.stdout")" = '[true]'
      elif [ "$rc" != 124 ] || [ "$k" != 300 ]; then
        cat "$prefix.stderr" >&2
        exit "$rc"
      fi
    done
  done
done
cat "$out/results.tsv"
cargo test --release --locked --offline --features wam --test peano_core_space_hooks --test wam_metta > "$out/prototype-tests.log" 2>&1 || {
  tail -n 35 "$out/prototype-tests.log" >&2
  exit 1
}
