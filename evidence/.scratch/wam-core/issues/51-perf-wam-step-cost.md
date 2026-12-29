# 51: WAM step cost: find out why a trivial loop costs 1.6 us and 430 bytes per step

**What to build:** A measured answer, then one cheap fix, so tickets 47, 48 and 49 can reach 10 s or be closed with numbers.

**Facts (2026-11-26):** `(cnt (- $n 1))` loop: 1.6 us/step, linear, heap grows ~430 B/step (1 GB RSS at 2.3 M steps). `find-divisor`: ~3.8 us/step. No bigint path. Lowered code for `fd` is in `MORK_WAM_DUMP=1` output: each step runs `=`/`number`/`is`/`;`/`->` plus builds temp vars.

**How option B can be done (3 small experiments, in order, stop when 10 s is reached):**
1. Plain Prolog baseline: write the same loop by hand in Prolog (`fd/3` with `is`, `rem`, `->`) and run it in the fork via `consult_module_string`. If it is also ~1 us/step and 400 B/step, the cost is the fork (no LCO or no heap GC). If it is 10x faster, the cost is our lowering.
2. If the lowering is the cost: when both args of `+ - * %` come from numeric literals or from the result of a prior arithmetic goal, emit `Out is A op B` directly (no `number/1` checks, no `[op,A,B]` fallback). Remove the `T = V` copy goals. Make `if` with a comparison condition emit `( A > B -> ... ; ... )` directly (no `True`/`False` atoms).
3. If the fork is the cost: check whether the clause is deterministic (no choicepoint left) and whether last-call frees the environment. A heap GC in the fork is the big option: needs a user decision before work starts.

**Blocked by:** None. Blocks 47, 48, 49.

**Status:** resolved 2026-11-27 (cause found; 6 experiments; heap GC split out as a decision for the Core plan)

- [ ] Experiment 1 result (cost is fork or lowering) written here
- [ ] us/step and bytes/step before and after each fix written here
- [ ] No golden regresses; `modulo_operator_evaluates` and ticket 36 tests still pass

## Experiment 1 result (helper, T51a, 2026-11-26)
Plain Prolog in the fork, 2.3 M steps: `cnt` (clause, cut) 406 ns/step, 39 B/step; `cnt2` (if-then-else) 389 ns/step, 8 B/step; `cnt3` (with `number` check and list fallback) 770 ns/step, 111 B/step.
MeTTa lowering of the same loop: 1600 ns/step, ~430 B/step.
**Verdict: the lowering is slow, not the fork.** A direct form already gives 4x speed and 50x less memory. Next: experiment 2 (lowering of arithmetic, `if`, copy goals).

## Experiment 2 result (2026-11-26, T51b)
Literal operands skip number/1 + temp var; `if` with `< > <= >=` lowers to a direct `( A > B -> ...)`. Goldens still 92. MeTTa `cnt` loop: 1.6 us -> ~1.45 us/step (small gain). Hand-written Prolog with the same `;`/`->` shape (cnt3) is 810 ns, plain cnt 383 ns. Remaining cost: `T = V_n` copy goals, the `number(T3) -> is ; =` branch on a variable operand, and the if-then-else. Next: experiment 3 = drop `T = V` copies (use the variable directly when the output is a fresh temp), and skip number/1 branch when the operand is a head variable already tested by `>`.

## Experiment 3 result (2026-11-26, T51c)
Dropped `T = V_x` copies (plain `$x` used directly). Goldens 92. `cnt 2M`: 2.9 s -> 2.4 s (1.45 -> 1.2 us/step). Still ~0.84 s of `sys` time = heap growth (no GC, ~400 B/step), the main floor now. Next: user decision on a machine-level change (heap reclaim / last-call optimization in the fork) vs accepting the timeouts for 48/49.

## Experiment 4 result (2026-11-26, T51d, commit b97e63b)
Vars proved numeric by a comparison skip the number/1 branch. `cnt 2M`: 2.4 s -> 1.4 s (0.7 us/step; hand-written cnt3 is 0.8 us). Goldens 92. Release timings now: scale 21 s (was 24), holbenchmark 18 s (was 20), hyperpose_primes 102 s (was 135). The simple loop is now at hand-written speed, so the rest of these goldens is NOT the loop shape: next, per-line timing of scale/holbenchmark/primes (what do they call?).

## Experiment 5 result (2026-11-27)
Dedupe repeated number/1 check, `==` as direct if-condition. find-divisor (5.35e12): 5.7 s -> ~5.3 s (about 8%, noise level). Goldens 92. The per-step cost of find-divisor (~2.3 us) is now 3x the cnt loop (0.7 us), so the rest is NOT checks: look at `rem` on 64-bit ints, `*` result going through `is`, 4 live heap cells/step, and `;` choicepoints. Next: perf/flamegraph of the scryer binary, or a hand-written Prolog find-divisor baseline to see the floor.

## Bisect (2026-11-27, T51f/T51g, commits ee8d2ee 370ac87), find-divisor n=5.35e12, 2.31M steps, hand-written Prolog
| case | ns/step |
|---|---|
| fd1 `0 =:= N mod T` direct | 766 (floor) |
| fd6 + `X is T*T` var | 727 |
| fd5 + `M is N rem T, M == 0` | 1018 |
| fd3 + number(T) checks (3x) | 1272 |
| fd4 fd5 + B=true/false indirection | 1287 |
| fd2 (current lowering before exp 5) | 2152 |
Current lowering == fd3 shape (1272 ns => 2.9 s) but the real run costs ~2.0 us/step (4.7 s + 0.67 s startup) and grows RSS ~430 B/step (probe says 0 B/step). Unexplained gap ~0.75 us/step + heap growth: suspect the query runs under findall/catch frames or a wrapper call, so no heap reclaim. Floor for 4 primes is ~4 x 1.8 s = 7 s before hyperpose overhead => 10 s needs near-floor lowering AND cheap hyperpose. Next candidates: (a) `(== 0 (% n t))` fused to `0 =:= N mod T` when one side is an int literal (saves ~290), (b) type-flow to drop number(T) (saves ~250), (c) find the real-run gap (check how the top-level query frames the call).

## Gap found (2026-11-27, T51h/T51i, commits by helper)
Fresh Machine per case, fd3 shape: consult text, `add_clauses` Terms, hyphen name, wrapper clause `q(R) :- fd3(..)`, `M==0` vs `0==M` all give the same 1.4-1.6 us/step and 383 B/step. So the loader, wrapper and name are NOT the cause. The earlier "0 B/step" for hand-written fd3 was a measurement artifact (probe_fd shares one machine across cases, heap already grown).
Real cause: ~383 B/step of heap growth in the fork, no heap GC, with the lowered if-then-else shape (`is` builds arithmetic structures, number/1 branches). Time above the 0.77 us floor = heap growth (sys time, cache misses). Remaining fixes: (a) fuse `(== 0 (% n t))` -> `0 =:= N mod T` and drop number(T) by type flow (~540 ns saved by bisect), (b) heap GC or reclaim in the fork (needs user decision; ties to the Core design).

## Experiment 6 result (2026-11-27, T51j+T51k)
Type-flow (a comparison on an arithmetic temp proves its source vars numeric) plus fusing `(== 0 (% a b))` to `0 =:= a rem b`. Goldens pass (wam). find-divisor 5.35e12: 5.3 s -> 2.95 s (1.27 us/step incl. startup). Unit tests 7/7. Heap growth (~383 B/step) is unchanged: needs option B (fork heap GC).

## Final numbers (2026-11-27, release, after exp 6)
scale 21.0 s (was 24 -> 21), holbenchmark 15.5 s (was 20 -> 18), hyperpose_primes 39.9 s (was 135 -> 102), find-divisor one prime 2.95 s (was 5.7).
None is under 10 s yet. Remaining cost is heap growth (~383 B/step, no GC in the fork). Tickets 47/48/49 now wait on heap GC (ties to the Core plan) or a space-side fix; they are not blocked by lowering any more.

## Measurement T51l (2026-11-27, fresh machine per case, 1M steps)
b1 plain loop `T1 is T+1`: 55 B/step. b2 +`X is T*T`: 63. b4 +`M is N rem T` and test: 63.
b3 +`( number(T) -> T1 is T+1 ; T1 = [...] )`: 159 (+104). b5 two ite + `is`: 271.
Finding: arithmetic is cheap (~8 B). A nested if-then-else with a `number/1` guard costs ~100 B per use. Other constructs cost little.
Next: find why ite+number costs 100 B (compile shape of nested `;` in body?), then option 2 (cheaper lowering) before any GC.

## Phase 1 result T51m (2026-11-27)
b6 number(T) with no ite: 55 (= b1). b7 `(true -> ..;..)` non-tail: 167. b8 `(T>=0 -> ..)`: 159. b9 else=atom: 159. b10 clause-level cut: 47.
Cause: an if-then-else in NON-tail position whose output var is used later (+~100 B, +~200 ns/step). WAM dump (.scratch/wam-core/wam-dump.txt): try_me_else/get_prev_level/cut + permanent var (put_variable y) per step. number/1 itself is free; tail-position ite is cheap.
Guards emitted by b_arith are exactly this shape -> T51n (f$num copy) removes them in hot loops.

## 2026-12-03: WAM-Core cutover follow-up

This ticket is historical. Current scope, dependencies, revision and acceptance criteria are in [the WAM golden parity follow-up](../../wam-golden-parity/issues/04-compute-performance.md). Preserve the earlier evidence and user decisions; refresh measurements on the published WAM-Core integration before implementation.
