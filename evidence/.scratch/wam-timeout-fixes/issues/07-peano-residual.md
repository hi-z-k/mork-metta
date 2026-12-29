# Isolate repeated deep term work in Peano

Status: ready-for-agent

Parent: [01 Peano timeout](01-peano.md). This is a diagnostic ticket. The parent's acceptance remains a passing K=300 golden within 10 seconds.

One sequential release run per combination, using the same parity image and the saved baseline and prototype binaries. The extended diagnostic cap was 60 seconds. Every run exited 0 and returned `[true]`.

| K | Published Core baseline | Direct writer prototype |
| ---: | ---: | ---: |
| 200 | 12.34 s | 8.88 s |
| 300 | 36.48 s | 27.61 s |

At K=300 the writer saves 8.87 s. The prototype still needs about 2.76× its current throughput to meet the golden limit. These runs do not include phase timings or RSS. [Exact command](../peano-residual/REPRODUCE.md)

The direct heap writer removes one intermediate representation and saves about 20% at K=150. Each expansion still visits the current snapshot and checks each successor for membership. At K=150 the prior profile counted 11,325 ground checks. At K=300 the same loop predicts 45,150. Since the checks traverse successors of depths 1 through i in round i, the total successor nesting presented to those checks grows from about 574,000 at K=150 to 4.55 million at K=300. This is a workload count derived from the example. It does not attribute elapsed time to a specific operation.

The current unary path runs through `src/wam/prelude.pl::space_match_`, `WAM-Core/src/machine/system_calls.rs::{space_hook_input,sp_hmatch}`, and `src/wam/mork_space.rs::MorkHooks::matches`. In `src/space/core.rs::MorkSpace::match_atoms`, a ground pattern encodes the atom and does an exact trie lookup. On a hit it returns the original atom as a row, which still travels back across the hook and is checked by `metta_unify_`. A full trie scan per ground check is therefore an unlikely explanation. Input decoding, return construction, structural comparison and recursive expansion remain candidates.

## Work and acceptance

1. In a disposable checkout, count calls, hits, and total term depth or node visits by shape (ground check versus variable enumeration). Separately time Core input decoding, MORK conversion and lookup, return writing, and the Prolog continuation. Record nested timers as nested. Use the existing K=100/150/200 fixtures and exact K=300 golden.
2. Isolate a ground lookup with the real Peano term shapes and preserve their hit and miss mix. Use that probe to estimate avoidable input and return work. Consider a semidet membership path only for an existence check whose matching behavior is proven equivalent, including variables, decimal equality, missing spaces, and fallback to ordered snapshots. Keep the duplicate checks and space mutations in the production benchmark.
3. Deliver reproducible before/after, per-shape counts, CPU and RSS where available, and a ranked next change tied to measurements. A future fix must pass the original golden and the existing match, snapshot and cut regressions. Keep this investigation separate from adopting the heap writer.

[Raw diagnostic runs](../peano-residual/results.tsv) · [Prior profile](../../wam-golden-parity/diagnostics/core-phase/REPORT.md)

## Existing ground versus variable counters (K=150)

The prior instrumented K=150 stderr provides an observed split without another benchmark. The hook recorded 11,476 match calls and 22,651 returned rows; the MORK ground-path counters recorded 11,325 ground calls, 11,175 hits, 150 misses, and no early empty-space returns. Subtracting yields 151 variable-pattern calls. The returned-row arithmetic is consistent with 11,175 ground-hit rows plus 11,476 rows from variable enumerations. The ground calls exactly match the K(K+1)/2 prediction; the hit/miss split is measured only at K=150. K=300's 45,150 ground calls and 4,545,100 successor-depth sum remain workload estimates, not observed counters.

Ground encoding and exact lookup together took 0.071 s, nested inside 0.441 s total `match_atoms` time; they do not include input decoding, returned-term construction or Prolog unification. This does not establish the cost of the entire ground-check path or the variable enumeration path. A standalone matched hit/miss probe and per-shape timers remain necessary before selecting a semidet optimization. Source: [raw counter line](../../wam-golden-parity/diagnostics/probes/peano-instrumented/peano-150-wam.stderr); [phase timings](../../wam-golden-parity/diagnostics/peano-instrumented-next/out/diagnostics/followup/REPORT.md).

### Literal probe attempt

A disposable fixture attempted 75 repetitions over 30 literal successor terms of depth 121–150, with 29 stored hits and one miss. The published baseline exited 1 before execution with `CompilationError(ExceededMaxArity)`; an earlier 150-term variant failed identically. Therefore no baseline/prototype comparison or match count can be claimed from these attempts. Fixture and stderr are in [ground-probe](../peano-residual/ground-probe/). The next probe should generate deep terms at runtime using the original Peano expansion pattern rather than embedding a large literal expression, and verify its hit/miss output before timing. The original benchmark and its mutations remain unchanged.

### Runtime-generated ground probe

The K=12 sanity fixture generated its successor term at runtime and returned `[true]`, `[true]`, `[done]`, verifying one stored match, one missing successor and completion. The K=150 fixture generated a depth-150 term at runtime, inserted it, verified the same two results, then executed 75 rounds of 149 hit checks plus one miss check using `collapse (once (match ...))`: 11,175 hits and 75 misses, plus the two verification calls. Both saved binaries exited 0 with exactly `[true]`, `[true]`, `[done]` and empty stderr. One sequential run each in `localhost/mork-parity:local` gave 8.911 s for published Core baseline and 7.988 s for the direct writer prototype, using a 30 s diagnostic cap. Fixture, stdout and stderr: [ground-probe](../peano-residual/ground-probe/).

Reproduce from `peano-integration` in the image mounted with `.scratch/wam-timeout-fixes:/trial`: run `timeout 30 /trial/peano-results/baseline --wam /trial/peano-residual/ground-probe/runtime150.metta`, then repeat with `prototype`; time each process separately. These timings include term generation, insertion, recursive control, evaluation and all checks; they do not separately time ground decoding or return writing. The fixed depth and 149:1 hit/miss ratio differ from the real K=150 workload's variable depths and 11,175:150 mix. The probe supports further per-shape timing but does not justify changing match semantics.

### Loop control comparison

`loop150.metta` keeps the same term generation, insertion, two real hit/miss verification queries, 75 outer iterations and 149 inner iterations, and `collapse`/`once` wrappers. The timed body substitutes `superpose (unit)` for the successful match and `superpose ()` for the missing match. Both fixtures returned `[true]`, `[true]`, `[done]` on all runs, with exit 0. Sequential paired runs in the same container (loop then ground, baseline then prototype, repeated twice) measured:

| Binary | Loop control (s) | Ground probe (s) | Difference of means (s) |
|---|---:|---:|---:|
| Baseline | 0.571, 0.535 | 7.212, 7.401 | 6.753 |
| Prototype | 0.550, 0.548 | 6.158, 6.311 | 5.686 |

Exact invocations use `timeout 30 /trial/peano-results/$binary --wam /trial/peano-residual/ground-probe/$fixture.metta` for each pair, with `date +%s%N` around each process; raw timings and stdout/stderr: [loop-results.tsv](../peano-residual/ground-probe/loop-results.tsv). All runs were sequential; no RSS or CPU time was recorded. The differences include changed term construction, host calls, return values, heap and Prolog execution, and cannot attribute the result to a single phase or be extrapolated directly to the varying-depth original Peano workload. Further instrumented per-shape measurement is needed.

### Next focused measurement

The exact continuation is `space_match_` in `src/wam/prelude.pl`: after `$sp_hmatch` returns an ordered snapshot, `member(A, Atoms)` enumerates it and `metta_unify_(P, A)` performs the MeTTa comparison. Core's `sp_hmatch` also unifies the output register with the snapshot; this is a separate operation and must not be conflated with `metta_unify_`.

Candidate for a later prototype: recognize only direct `(once (match SPACE $Atom $Atom))` in `b_once`, leaving enclosing `collapse` intact. A new opt-in Core `SpaceHooks::contains_exact` operation can return `Some(true)`, `Some(false)`, or `None` to request the existing snapshot path. A true result can avoid constructing and converting a returned snapshot; false fails the match; fallback retains current behavior. The hook must opt in only for runtime-ground patterns where the exact stored and returned representations prove that `metta_unify_` would succeed with no bindings. Groundness alone is insufficient: list versus compound encoding, decimal/float equality, strings, variables, zero-arity terms, missing spaces and errors need proof or fallback. Preserve evaluation of space and template and `once`/`collapse` behavior. Differential tests must cover those cases, effects, cuts and ordering before benchmarking. This is a design candidate requiring a Core hook and dispatch addition, not an implemented fast path; it still performs input conversion and is not assumed to meet the golden timeout.

In a disposable checkout, instrument Core input decoding, host callback, snapshot heap writing and the final output-register `unify!` as separate nested-aware counters. For the Prolog continuation, wrap only the `metta_unify_(P, A)` call reached from `space_match_` with aggregate timing and outcome counters, preserving backtracking, variable bindings, cuts, errors and row order. Count attempts, successes and failures: a zero-row host miss never enters this wrapper. Do not wrap with `once` or if-then, which would change its choice points. Validate the instrumentation against the existing ground, variable, snapshot and decimal regression fixtures, and compare a timer-only control to estimate clock/counter overhead before drawing conclusions. Check Scryer's clock resolution; omit per-call timing if it cannot resolve short operations reliably. Run paired uninstrumented/instrumented K=100 and K=150 samples sequentially and record wall time, counters, outputs, RSS if available, and overhead. The existing ground-versus-loop subtraction is a workload contrast, not a measurement of `metta_unify_` alone.
