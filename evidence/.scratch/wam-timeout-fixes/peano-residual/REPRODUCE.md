# Peano time to result

Reuse both release binaries from [the paired prototype build](../peano-results/REPRODUCE.md). From the repository root, run Podman with `-v "$PWD/.scratch/wam-timeout-fixes:/trial" -w /trial/peano-integration localhost/mork-parity:local`. In the container run:

```sh
out=/trial/peano-residual
sed 's/(demo-peano 300))) 301)/(demo-peano 200))) 201)/' examples/peano.metta > "$out/K200.metta"
for sample in prototype baseline; do
  for k in 200 300; do
    input="$out/K200.metta"
    if [ "$k" = 300 ]; then input=examples/peano.metta; fi
    start=$(date +%s%N)
    rc=0
    timeout 60 "/trial/peano-results/$sample" --wam "$input" \
      > "$out/${sample}_K$k.stdout" 2> "$out/${sample}_K$k.stderr" || rc=$?
    elapsed=$(($(date +%s%N) - start))
    printf '%s\t%s\t60\t%s\t%s\n' "$sample" "$k" "$rc" "$elapsed"
    if [ "$rc" = 0 ]; then test "$(cat "$out/${sample}_K$k.stdout")" = '[true]' || exit 1; fi
  done
done
```

Wall times exclude container startup. These are one run per combination, without phase instrumentation or peak RSS. The 60-second cap is for diagnosing time to result. The golden harness still uses 10 seconds.
