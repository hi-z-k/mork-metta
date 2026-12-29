# WAM architecture experiments

## Reproduce

The saved release executable is `layer-verify/logs/active-baseline` at application checkpoint `cc8207d`, tree `2381b92b`, with WAM-Core `82d2901`. Binary SHA-256 is `7361dfb87e5cbc4b68bed730867d6d7a53931e4be15a6d5c2be05517cf201178`. Parity image ID starts with `bd7e7bc9ead0`. The application checkpoint and the executable are read-only in the container. Generated inputs and raw results stay here.

From the project root:

```sh
trial_dir="$PWD/.scratch/wam-timeout-fixes"
probe_dir="$trial_dir/diagnostics/architecture-experiments"
herdr-heavy podman run --rm -v "$trial_dir:/trial:ro" -v "$probe_dir:/bench" \
  -w /bench localhost/mork-parity:local python3 run.py
herdr-heavy podman run --rm -v "$trial_dir:/trial:ro" -v "$probe_dir:/bench" \
  -w /bench localhost/mork-parity:local python3 full_mutation.py
herdr-heavy podman run --rm -v "$trial_dir:/trial:ro" -v "$probe_dir:/bench" \
  -w /bench localhost/mork-parity:local sh callable-cap.sh
```

Run the first command before the other two. It generates both the reduced input pairs and the full direct-call fixture. The benchmark uses paired serial release processes with run order reversed for the second reduced sample. Wall time starts at process launch, CPU and RSS come from Linux `wait4`, and passing requires the exact expected stdout. The mutation controls have explicit expectations for absence of the skipped writes. The same executable is used for every variant.

## Mutation

| Probe | Writes, mean seconds | Write calls replaced, mean seconds |
| --- | ---: | ---: |
| Scale insert-only, 100k | 3.431 | 0.600 |
| Matespacefast generation-only, K=13 | 1.842 | 0.521 |

The controls replace the recursive `add-atom` calls with quoted empty results. They keep the recursion and verify that a sample atom is absent, while the treatment verifies the same atom is present. The Matespacefast control retains the seed write. Both versions skip the expensive final enumeration. The differences measure the cost of the write path as a whole, including constructing the arguments. Some allocations, guards or other generated code may also change. The controls intentionally change behavior and bound the opportunity only for this comparison. They do not estimate the speed of a semantics-preserving rewrite or distinguish conversion, dispatch and storage.

At the original Scale size, 1M writes alone timed out at 10 s before any of the full fixture’s five queries. The no-write control finished in 3.026 s. For Matespacefast K=19, both generation probes timed out even without the final enumeration. The no-write control also timed out, so other recursive evaluation work must improve for this control to meet the limit.

See [raw reduced trials](results.tsv), [original-size mutation probes](full-mutation.tsv), and [ticket 13](../../issues/13-deepen-wam-mutation.md).

## Callable evaluation

| Stage | Generic, mean seconds | Direct, mean seconds |
| --- | ---: | ---: |
| Map, 250,000 elements | 2.417 | 1.183 |
| Fold, 5,000 groups | 1.799 | 1.254 |
| Repeated apply, 100,000 calls | 1.420 | 0.739 |
| Polynomial, 250,000 steps | 3.067 | 1.422 |

For the measured call sites, map, apply and polynomial always receive `(+ 1)`, and fold always receives `+`. The direct variant replaces uses of the callable parameter with equivalent addition. Function arguments, recursion, inputs and expected results stay the same. This ablates generic call handling and exposes static arithmetic lowering together, so the speedup cannot be assigned to dispatch alone. The source rewrite is specific to these invocations. General specialization must justify the target and preserve fallback behavior.

The same full workload, with all four checks, took **26.297 s original** and **9.353 s in the direct-call probe** in the 35-second comparison. Both returned all four expected results. With an explicit 10 s cap, the direct-call probe passed in 8.723 s once and timed out once. The unmodified fixture timed out as well. The direct-call rewrite has limited timing headroom. Map alone used more peak RSS on both direct runs, while full-run RSS fell from 469,200 to 379,140 KiB. An earlier separate baseline sample had taken 18.848 s, so baseline timing varies by run.

See [raw timings and peak RSS](results.tsv), [explicit 10-second probe](callable-cap.tsv), and [ticket 14](../../issues/14-deepen-wam-callable-evaluation.md).
