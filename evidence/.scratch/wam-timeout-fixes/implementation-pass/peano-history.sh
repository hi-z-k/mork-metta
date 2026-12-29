#!/bin/sh
set -eu
out=/trial/implementation-pass
cd "$out/repo"
printf 'binary\trun\texit\twall_ns\tverdict\n' > "$out/logs/peano-history.tsv"
for run in 1 2; do
  for name in historical current; do
    bin=/trial/peano-results/baseline
    if [ "$name" = historical ]; then bin="$out/logs/history-a-binary"; fi
    prefix="$out/logs/peano-history-$name-$run"
    start=$(date +%s%N)
    rc=0
    timeout 10 "$bin" --wam "$out/fixtures/peano_K150.metta" > "$prefix.stdout" 2> "$prefix.stderr" || rc=$?
    outcome=unexpected
    if [ "$rc" = 0 ] && [ "$(cat "$prefix.stdout")" = '[true]' ]; then outcome=pass; fi
    printf '%s\t%s\t%s\t%s\t%s\n' "$name" "$run" "$rc" "$(($(date +%s%N)-start))" "$outcome" >> "$out/logs/peano-history.tsv"
  done
done
cat "$out/logs/peano-history.tsv"
