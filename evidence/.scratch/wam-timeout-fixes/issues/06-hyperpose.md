# Hyperpose timeout
Status: ready-for-agent
Baseline: expensive reduced branch exceeds 10 s on VM and WAM; cheap WAM branch succeeds. Existing inference-budget scheduler must remain fair.
Spec: profile the prime workload and scheduler; implement a semantics-preserving improvement in the responsible evaluator or prelude paths, with explicit fairness and branch-order checks.
Acceptance: original hyperpose_primes golden passes within 10 s and focused fairness, ordering and termination tests pass on both relevant backends.

## Prepared paired CPU probe and halt condition

`../diagnostics/hyperpose-paired/` contains existing correctness-checked cheap control `(prime? 101)` and mixed `(once (hyperpose ((prime? 535372570000000063) (prime? 101))))` fixtures. `run.sh` alternates them twice on the saved Core 82d2901 baseline, with a 10-second cap and separate stdout/stderr; each must return `[true]`. Command after lead grants an isolated CPU slot:

```sh
podman run --rm -v /home/hi-z-k/Projects/mork-metta/.scratch/wam-timeout-fixes:/trial -w /trial/diagnostics/hyperpose-paired localhost/mork-parity:local sh ./run.sh
```

This comparison is a black-box scheduler-plus-workload observation, not a retry counter: it cannot alone attribute overhead to retries or prove fairness. Stop if output/exit differs, either workload times out, or measurements vary enough to obscure the comparison; preserve raw evidence and instrument scheduler retries only in scratch before considering changes. Original three-result golden and explicit fairness/order tests remain acceptance requirements.

### Paired probe results (2026-12-05)

The prepared command completed twice per fixture, alternating cheap/mixed. All four runs exited 0 and returned exactly `[true]`. Cheap wall times were 0.391862 s and 0.375511 s; mixed were 0.373807 s and 0.376840 s, including startup and Podman workload context. Raw data and stderr are in `../diagnostics/hyperpose-paired/`. No peak RSS or retry counts were captured. This reduced workload shows no distinguishable mixed overhead at these timings; it does not explain the original larger golden timeout or establish fairness. Ticket remains open.

### Scratch scheduler round instrumentation prepared

A diagnostic-only patch is in `../diagnostics/hyperpose-instrument/instrument.patch`; `git apply --check` passes against the current integration prelude. It records round number, budget, branch attempts, and branches carried to the next round to stderr after each `hp_try_`. The control is the original unpatched prelude: a separate patched scratch build incurs the counters and writes, while the control build incurs no instrumentation at all. Scryer `iso_ext:bb_put/2` is non-backtrackable, so counters are diagnostic state and may be reset by nested hyperpose; a nested case must be treated as unsupported by these counts. Logging can affect scheduling time and cannot determine fair interleaving. `write/2` and `nl/1` are exported Scryer builtins. This patch has not yet been compiled or run; `user_error` and blackboard visibility remain to be validated.

On a disposable checkpoint C checkout, apply with `git apply /absolute/path/to/instrument.patch`; build in its own target in the parity image using `cargo build --release --locked --offline --features wam`. Compare control/instrumented outputs on reduced all, reduced once and original examples, plus existing fairness/order tests before interpreting stderr. Roll back only in that scratch checkout with `git apply --reverse /absolute/path/to/instrument.patch`; never apply to the integration worktree. Capture a successful control first and stop on any differing stdout, error, nested-hyperpose reset or compile failure. Coordinate the heavy build and CPU timing slot with the lead.

### Scheduler trace result

Built the instrumented WAM application in scratch. Routed only `user_error` to stderr using `StreamConfig::in_memory().with_user_error(OutputStreamConfig::stderr())`. The cheap control returned `[true]` and did not use Hyperpose, so an empty trace was expected. The mixed reduced fixture returned `[true]` and logged two attempts with one retry at budget 100,000. The original golden timed out at 10 seconds with all four branches flagged for retry in each of four completed rounds at budgets 100,000, 400,000, 1,600,000 and 6,400,000. The trace proves all four branches restart between rounds for this input. It does not measure the WAM cost of keeping a branch continuation or establish behavior on nested Hyperpose.

A scheduler optimization needs a continuation design or another measured way to reduce retries while retaining branch result order and effect behavior. [Full trace](../diagnostics/hyperpose-instrument/full.stderr)
