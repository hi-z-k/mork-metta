#!/bin/sh
set -eu
bin=/trial/layer-verify/logs/active-baseline
printf 'fixture\tcap_s\texit\twall_ns\tverdict\n'
for sample in 1 2; do
    for case in static original; do
        if [ "$sample" = 2 ] && [ "$case" = original ]; then continue; fi
        case "$case" in
            static) fixture=/bench/inputs/hol-static.metta ;;
            original) fixture=/trial/active/examples/holbenchmark.metta ;;
        esac
        out="/bench/hol-$case-cap-$sample"
        start=$(date +%s%N)
        rc=0
        (cd /trial/active && timeout 10 "$bin" --wam "$fixture") > "$out.stdout" 2> "$out.stderr" || rc=$?
        end=$(date +%s%N)
        if [ "$rc" = 0 ] && cmp -s "$out.stdout" /bench/hol-original-1.stdout; then
            verdict=PASS
        elif [ "$rc" = 124 ]; then
            verdict=TIMEOUT
        else
            verdict=FAIL
        fi
        printf '%s-%s\t10\t%s\t%s\t%s\n' "$case" "$sample" "$rc" "$((end-start))" "$verdict"
        [ "$verdict" != FAIL ] || exit 1
    done
done
