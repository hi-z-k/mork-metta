#!/bin/sh
set -eu
out=/trial/implementation-pass
cd "$out/repo"
printf 'sample\tfixture\trun\texit\twall_ns\n' > "$out/logs/paired.tsv"
for run in 1 2; do
  for fixture in peano_K150 permutations_K6 scale-100000-load; do
    for sample in baseline prototype; do
      bin=/trial/peano-results/baseline
      if [ "$sample" = prototype ]; then bin="$out/logs/prototype-binary"; fi
      prefix="$out/logs/$fixture-$run-$sample"
      start=$(date +%s%N)
      rc=0
      timeout 10 "$bin" --wam "$out/fixtures/$fixture.metta" > "$prefix.stdout" 2> "$prefix.stderr" || rc=$?
      printf '%s\t%s\t%s\t%s\t%s\n' "$sample" "$fixture" "$run" "$rc" "$(($(date +%s%N)-start))" >> "$out/logs/paired.tsv"
    done
    cmp "$out/logs/$fixture-$run-baseline.stdout" "$out/logs/$fixture-$run-prototype.stdout"
    case "$fixture" in
      scale-100000-load) test "$(cat "$out/logs/$fixture-$run-prototype.stdout")" = '[done]' ;;
      *) test "$(cat "$out/logs/$fixture-$run-prototype.stdout")" = '[true]' ;;
    esac
  done
done
cat "$out/logs/paired.tsv"
bench=/trial/diagnostics/holbenchmark-stages
printf 'fixture\texit\twall_ns\n' > "$out/logs/holbenchmark.tsv"
for fixture in combined holbenchmark-map-full holbenchmark-fold-full holbenchmark-apply-full holbenchmark-poly-full; do
  prefix="$out/logs/$fixture"
  start=$(date +%s%N)
  rc=0
  timeout 10 /trial/peano-results/baseline --wam "$bench/$fixture.metta" > "$prefix.stdout" 2> "$prefix.stderr" || rc=$?
  printf '%s\t%s\t%s\n' "$fixture" "$rc" "$(($(date +%s%N)-start))" >> "$out/logs/holbenchmark.tsv"
  if [ "$fixture" != combined ]; then
    test "$rc" = 0
    test "$(cat "$prefix.stdout")" = '[true]'
  fi
done
cat "$out/logs/holbenchmark.tsv"
