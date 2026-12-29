#!/bin/sh
set -u
for pass in 1 2; do
  for name in cheap mixed; do
    start=$(date +%s%N)
    timeout 10 /trial/peano-results/baseline --wam "$name.metta" > "$name-$pass.stdout" 2> "$name-$pass.stderr"
    rc=$?
    end=$(date +%s%N)
    printf '%s\t%s\t%s\t%s\t' "$name" "$pass" "$rc" "$((end-start))"
    cat "$name-$pass.stdout"
  done
done
