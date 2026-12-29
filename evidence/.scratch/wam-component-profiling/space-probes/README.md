# Space probes (three-role, unique facts)

Bounded whole-process probe for space add/load + match on three frozen roles:
historical WAM, current WAM, VM. See `RESULTS.md` for numbers and limitations.

## What this measures

Fresh-process runs of deterministic MeTTa inputs that load unique facts into `&self`
and then run one `collapse (match &self ...)` query. Shapes: exact (1 answer),
selective (1% of facts), broad (10% of facts). Sizes: 100, 1000, 10000 facts.
Two small add-atom cases (n=100) cover the `add-atom` mutation path.

This is **whole-process** cost (process start + parse/load + space insertion + query
+ output + teardown). It is **not** an isolated space-engine phase measurement.

## Artifacts

- `run_space_probes.py` — harness (generator + oracle + runner + summary).
- `artifacts/run-20261213T144233Z/` — measured run (1 warmup + 6 measured iterations).
- `artifacts/smoke-20261213/` — smoke run (1 warmup + 1 measured), preserved.
- Each run dir: `provenance.json`, `oracle.json`, `inputs/`, `raw/*.stdout|stderr`,
  `samples.jsonl`, `blocks.jsonl`, `summary.json`.

## Reproduce

From repo root (image must exist; heavy work serialized):

```bash
mkdir -p .scratch/wam-component-profiling/space-probes/artifacts
herdr-heavy podman run --rm \
  -v "$PWD:/project:ro" \
  -v "$PWD/.scratch/wam-component-profiling/space-probes/artifacts:/out:rw" \
  localhost/mork-parity@sha256:794a6fce4f471efeafdfa5a1408b145f628fa1d5ad00b84b1b9c7c7027d9487f \
  bash -lc 'taskset -c 0 python3 /project/.scratch/wam-component-profiling/space-probes/run_space_probes.py \
    --root /project --out /out \
    --image localhost/mork-parity@sha256:794a6fce4f471efeafdfa5a1408b145f628fa1d5ad00b84b1b9c7c7027d9487f \
    --iterations 7 --warmups 1 --timeout-cap 30 --affinity 0'
```
