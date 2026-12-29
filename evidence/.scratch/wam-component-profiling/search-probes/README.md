# Search/backtracking probes (tickets 08/09)

Bounded, correctness-first three-role probes for the "matching and search / backtracking" component row.

## What this covers

- Roles: `historical_wam` (frozen `history-a-binary --wam`), `current_wam` (`mork-metta --wam`), `vm` (`mork-metta`).
- Same frozen binaries/hashes as other component probes (see `provenance.json`).
- Case shapes (all use `collapse (match &self ...)` over unique facts):
  - `zero_absent_key` (N facts, absent-key query => 0 answers)
  - `one_exact` (N facts, exact key => 1 answer)
  - `many_selective` (N facts, `i % 10 == 0` => N/10 answers)
  - `join_late_success` (N left facts, right side contains only key `N` => 1 answer; nominal "last-key" case by input construction, not a verified late-search-order/backtracking-path measurement)
  - `join_all_fail` (N left facts, right side contains no matching key => 0 answers; nominal "all-fail" case by input construction)
- Sizes: N = 100, 1000, 10000 (15 cases total).
- Distinct branches (nominal): each fact is a distinct input fact; join cases are structured so each left candidate has a corresponding right-side lookup in the query. No measured number of branch checks, backtracking steps, or indexing-path decisions is claimed.

## Oracle / correctness

- Expected answers are independently derived by the Python generator (deterministic, no binary output).
- Comparison is order-normalized exact multiset equality + count + no-duplicate check. The comparator accepts order-only differences as success (`ok` / `exact_multiset_match`) when the multiset, count, and no-duplicate checks all pass; output order is not treated as guaranteed.
- Raw stdout/stderr bytes are preserved per sample; hashes recorded.
- Duplicate/value/count mismatches are classified as semantic mismatches (not normalized away as "ok"); they would be excluded from speed claims. Order-only differences are recorded in the comparison (`order_match=false`) but accepted as comparable/success when the semantic multiset/count/no-duplicate checks pass.
- Non-UTF8, nonzero exit, timeout, signal, unparseable output are recorded as failures.

## Measurement contract

- Screen first: one sample per case/role, all three roles must be `ok` before timing.
- Measured run: 1 warmup per case/role (rep=-1, excluded) + 5 measured repetitions (balanced role rotation per block).
- Per sample: wall/user/sys/cpu seconds (`wait4` rusage), peak RSS, minor/major faults, ctx switches, exit/signal/timeout, stdout/stderr bytes+sha256, raw files, loadavg.
- Provenance: binary paths/sizes/SHA-256 (checked against pinned values), input hashes, image, pins, host/cgroup/meminfo, args, timestamps.
- Runs under `herdr-heavy` serialization (caller responsibility).

## What this does NOT claim

- Not phase-isolated (whole-process: startup/load/parse/match/output/teardown). Report whole-process observations only.
- Not a WAM-Core-only attribution (historical/current differ by integration/runtime/storage/features).
- Not equal internal work across roles (different engines/output formats; VM/WAM output shapes differ but were semantically comparable here).
- No output-order guarantee. Order-only differences are accepted when exact multiset/count/no-duplicate match; observed VM order differences are documented in results.
- No measured number of branch checks, backtracking steps, or indexing-path decisions. Join "last/all-fail" labels are nominal input constructions (key `N` / no key), not verified search-order or engine-path measurements.
- No proven CPU pinning/affinity control beyond recorded container/cgroup settings; governor/settings are recorded as observed.
- Not confirmatory (small bounded sample, single host, no randomized interleaving/bootstrap CI gate).

## Run

```sh
# self-test (no binaries needed)
python3 .scratch/wam-component-profiling/search-probes/run_search_probes.py --mode self-test

# container screen + measure (example)
mkdir -p .scratch/wam-component-profiling/search-probes/artifacts/<run-id>
herdr-heavy podman run --rm --memory=8g --memory-swap=8g --cpus=2 --pids-limit=512 \
  --security-opt=no-new-privileges --cap-drop=ALL --network=none \
  -v "$PWD:/project:ro" \
  -v "$PWD/.scratch/wam-component-profiling/search-probes/artifacts/<run-id>:/out:rw" \
  -w /project -e PYTHONUNBUFFERED=1 \
  localhost/mork-parity@sha256:794a6fce4f471efeafdfa5a1408b145f628fa1d5ad00b84b1b9c7c7027d9487f \
  python3 /project/.scratch/wam-component-profiling/search-probes/run_search_probes.py \
    --mode both --root /project --out /out --run-id <run-id> --timeout 120 --screen-timeout 120
```
