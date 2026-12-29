#!/bin/sh
set -eu
out=/trial/implementation-pass
bench=/trial/diagnostics/holbenchmark-stages
cd "$out/repo"
printf 'fixture\texit\twall_ns\tverdict\n' > "$out/logs/holbenchmark-retry.tsv"
for name in map fold apply poly; do
  fixture=holbenchmark-$name-full
  prefix="$out/logs/$fixture-retry"
  start=$(date +%s%N)
  rc=0
  timeout 10 /trial/peano-results/baseline --wam "$bench/$fixture.metta" > "$prefix.stdout" 2> "$prefix.stderr" || rc=$?
  outcome=unexpected
  if [ "$rc" = 0 ] && [ "$(cat "$prefix.stdout")" = '[true]' ]; then outcome=pass; fi
  printf '%s\t%s\t%s\t%s\n' "$fixture" "$rc" "$(($(date +%s%N)-start))" "$outcome" >> "$out/logs/holbenchmark-retry.tsv"
done
cat "$out/logs/holbenchmark-retry.tsv"
