# Ticket 20 — Hyperpose First-Answer Prototype: Analysis Report

## 1. Exact Predicates

### `src/wam/prelude.pl` — Hyperpose Scheduler

| Predicate | Line | Purpose |
|---|---|---|
| `hyperpose_(Ps, O) :- hp_(Ps, 100000, O).` | 276 | Entry point; starts with inference budget B=100,000 |
| `hp_(Ps, B, O)` | 277-281 | Rotates over branches with growing inference budgets |
| `hp_try_([p(T,G)|Ps], B, Done, Left)` | 283-287 | Tries each branch `p(T,G)` under budget B; partitions into completed vs. left-over |

**`hp_/` logic:**
- `hp_(Ps, B, O)` calls `hp_try_(Ps, B, Done, Left)`
- If any branch result `Rs` is in `Done` and `O` is a member of `Rs`, the query succeeds with those answers
- If `Left` is non-empty, budget is quadrupled (`B2 is B * 4`) and `hp_` recurses
- The rotation order preserves original branch order within each round

**`hp_try_/` logic:**
- Matches `[p(T,G)|Ps]` — a branch with term `T` and goal `G`
- Calls `call_with_inference_limit(findall(T, G, Rs), B, R)`
- **If `R != inference_limit_exceeded`**: branch completed → `Done = [Rs|D1]`, `Left = L1` (remaining branches already processed)
- **If `R == inference_limit_exceeded`**: branch still has work → `Done = D1`, `Left = [p(T,G)|L1]` (branch re-queued)
- Then recurses: `hp_try_(Ps, B, D1, L1)`

### `src/wam/lower.rs` — lowering to Prolog

| Function | Line | Lowers |
|---|---|---|
| `b_hyperpose` | 1123-1148 | `(hyperpose (a b ..))` → `hyperpose_([p(T1,call1), p(T2,call2), ...], Out)` |
| `b_once` | 1272-1288 | `(once e)` → `once_(conjunction(inner_goals))` |

**`b_hyperpose` detail:**
- For each alt in `alts`: lowers branch body → `tv` (term) and `alt_goals`; lifts goals via `self.lift(conjunction(alt_goals))` → `p(tv, call)`
- Pushes single goal: `hyperpose_(List_of_branches, Out)`

**`b_once` detail:**
- Lowers expression `e` → `out` binding and `inner` goals
- Pushes: `once_(conjunction(inner))`

## 2. Round/Branch Ordering

The hyperpose scheduler operates in **rounds**, where each round tries all remaining branches under the current inference budget:

| Round | Budget Behavior | Branch Handling |
|---|---|---|
| Round 1 | Budget = 100,000 | Try each branch in order. Completed branches contribute answers to `Completed`. Incomplete branches stay in `Left` for next round. |
| Round 2+ | Budget ← Budget × 4 | Re-try remaining (incomplete) branches with larger budget. Completed branches from earlier rounds are preserved. |

**Key ordering property:** Within each round, branches are processed in their original order. The "early answer" optimization can return the first completed branch's answer as soon as that branch finishes, without waiting for all branches or all rounds to complete.

**Interaction with `once`:** When `(once (hyperpose (...)))` is used, `once/` commits to the first answer produced by the hyperpose scheduler. Currently, the scheduler must complete enough rounds/branches to produce at least one answer before `once/` can return.

## 3. Treatment of Errors and Effects

The ticket specifies **initial restrictions** for the pure-proof path:

- **Pure goals only**: Branch goals must be "proven pure and unable to raise observable errors"
- **No writes/exceptions in hot path**: Must check "ties, branches with zero or multiple answers, starvation, writes and exceptions before and after a cheap answer"
- **Output/error order preservation**: Stop if output or error order changes
- **Current limitation**: "Resuming suspended branches would require a separate Core design"

**What the proof covers:** Branch goals that are pure (no side effects, no I/O, no exceptions). The hot path (first-answer delivery) is proven safe when all branches are pure.

**What the proof excludes:** Branches with observable effects (writes, exceptions, I/O). Early delivery of a cheap branch's answer could reorder errors/writes that would otherwise occur later or never.

## 4. Does the Ticket's Pure Proof Cover the Measured Hot Path?

**Answer: Partially, but with important gaps for effects.**

**Evidence from the ticket:**
- "Early delivery alone has no demonstrated full-example timeout win" — the optimization alone doesn't change timeout behavior for pure examples
- "Stop if the proof excludes the measured hot path or if output or error order changes" — the proof must validate no ordering changes
- The measured hot path: the mixed once probe took **84.354 s plain**; full search took **45.284 s**. The trace found a completed cheap branch while the round still had other work.
- The proof focuses on: "comparing raw answers, errors, first-answer latency, rounds and peak RSS on mixed-once, full-search and unchanged hyperpose_primes"

**Gap analysis:**
- ✅ **Covered**: Pure branch goals, no side effects, no observable errors
- ❌ **Not covered**: Branches with writes, exceptions, or other observable effects. The ticket explicitly notes: "Resuming suspended branches would require a separate Core design"
- ❌ **Not covered**: The interaction between `once/`'s commit-to-first-behavior and hyperpose's round-based scheduling when some branches have effects

**Conclusion:** The pure proof covers the measured hot path **only for pure branch goals**. For the general case with effects, the proof does not cover the hot path without risking output/error ordering changes.

## 5. Candidate Precise Test Fixtures

### Primary Fixture: `hyperpose_primes.metta`

```
examples/hyperpose_primes.metta
```

**Content summary:**
- Defines `find-divisor/2` and `prime?/1`
- Tests 1): `msort (collapse (let $xs (3 1 2) (hyperpose $xs)))` → `(1 2 3)`
- Tests 2) (cheap overall): `collapse (hyperpose ((prime? 5353725700019) (prime? 5378181100003) (prime? 5421844300001) (prime? 5473443100001)))` → `(True True True True)`
- Tests 3) (once, mixed): `once (hyperpose ((prime? 535372570000000063) (prime? 537818110000000001) (prime? 5421844300001) (prime? 547344310000000013)))` → `True`
  - Three expensive branches, one cheap branch (5421844300001)
  - The cheap branch should answer first, and `once/` should return `True` immediately

**Profiling harness usage (from `run.py`):**
- Build baseline and candidate from **same integration revision** in parity container
- Serialize trials under `herdr-heavy`
- After warmup, alternate **three baseline/candidate pairs**
- Record: raw outputs, exit codes, binary hashes, wall time, peak RSS
- **Timeout-fix criterion**: The unchanged golden example (`hyperpose_primes`) passes all three candidate runs under **10 s** with matching answers and **no new golden regressions**

### Secondary Fixtures

| Fixture | Description | Expected Behavior |
|---|---|---|
| `once_first` | `!(once (superpose (1 2)))` → `[1]` | `once/` returns first answer from hyperpose; currently passes (STATUS-wam.md line 74) |
| `once (hyperpose (mixed-costs))` | Mixed expensive/cheap branches with `once/` | Test early-answer delivery; currently times out (STATUS-wam.md line 39) |
| `once (hyperpose_primes)` | The full hyperpose_primes example with `once/` | Must pass all three candidate runs under 10 s |

### Measurement Protocol (from `run.py`)

For each fixture, alternate role order across 3 pairs:

| Pair | Role Order |
|---|---|
| Pair 0 | Plain first, instrumented second |
| Pair 1 | Instrumented first, plain second |
| Pair 2 | Plain first, instrumented second (alternating pattern) |

For each run, record:
- `exit_status` (0 = success, 124 = timeout)
- `timed_out` (bool)
- `wall_time_ms` (monotonic)
- `peak_rss_kib`
- `stdout_bytes`, `stderr_bytes`
- Binary hashes (plain/instrumented)
- Input hash
- Output matching (answers must match across baseline/candidate)

**Timeout-fix rule:** A timeout is counted as fixed only when the unchanged golden example passes all three candidate runs under 10 s with matching answers and no new golden regressions.

## 6. Summary

The ticket 20 prototype aims to enable early return of the first answer from a hyperpose computation as soon as the earliest eligible branch completes, without waiting for all branches or all budget rounds. 

**Key design points:**
1. **Predicates**: `hyperpose_/2`, `hp_/3`, `hp_try_/4` in Prolog; `b_hyperpose/` and `b_once/` in Rust lowering
2. **Rounding**: Budgets grow by ×4 per round; within each round, branches are tried in order
3. **Pure proof scope**: Covers only branch goals proven pure and unable to raise observable errors
4. **Hot path coverage**: Partial — covers pure branches only; effects (writes, exceptions) are excluded and would require separate Core design
5. **Test fixtures**: `hyperpose_primes.metta` is the primary golden example; must pass 3× candidate runs under 10 s with matching answers

**Next steps (from ticket):**
- Build baseline and candidate from same integration revision
- Serialize trials under herdr-heavy
- Alternate 3 baseline/candidate pairs, record raw outputs/metrics
- Stop if proof excludes measured hot path or output/error order changes
- Early delivery alone has no demonstrated full-example timeout win