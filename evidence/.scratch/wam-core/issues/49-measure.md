# T49a: measure the cost of `find-divisor` on the WAM backend (research only)

No file under `src/` or `tests/` was edited. Binary: `target/release/mork-metta` (already built, not rebuilt).
All commands run with a 120 s timeout. Scratch runs in `/tmp/t49a/`.

## Step 1 — fd.metta

`/tmp/t49a/fd.metta` contains exactly lines 1-10 of `examples/hyperpose_primes.metta`
(the `find-divisor` and `prime?` definitions).

```
(= (find-divisor $n $test-divisor)
   (if (> (* $test-divisor $test-divisor) $n)
       $n
       (if (== 0 (% $n $test-divisor)) 
           $test-divisor
           (find-divisor $n (+ $test-divisor 1)))))

(= (prime? $n)
   (== $n (find-divisor $n 2)))
```

## Step 2 — timing table

For each prime `N`, one line `!(prime? N)` was appended to a copy of `fd.metta` and
`target/release/mork-metta --wam` was timed with `date +%s%N` before/after.

| N | steps (= floor(sqrt(N))-1) | ms | ns/step |
|---|---|---|---|
| 1000003 | 999 | 335 | 335335 |
| 10000019 | 3161 | 348 | 110092 |
| 100000007 | 9999 | 691 | 69107 |
| 1000000007 | 31621 | 414 | 13093 |
| 10000000019 | 99999 | 629 | 6290 |

All five runs returned `[True]`, exit code 0, no stderr output.

Timing source (one example, N=1000003):
```
START=$(date +%s%N); timeout 120 ./target/release/mork-metta --wam /tmp/t49a/run_1000003.metta; END=$(date +%s%N)
```

## Step 3 — Integer/BigInt/grep lines from src/wam/lower.rs

`grep -n "Integer\|BigInt\|bigint\|is_int" src/wam/lower.rs | head -30` produced 3 matches:

```
src/wam/lower.rs:204:                Ok(Term::Integer(i.clone()))
src/wam/lower.rs:530:                        .map(|c| Term::Integer(u32::from(c).into()))
src/wam/lower.rs:1505:        .map(|c| Term::Integer(u32::from(c).into()))
```

## Step 4 — `--wam --help`

`target/release/mork-metta --wam --help 2>&1 | head -20` panics on usage (no `--help`
flag; the first non-`--` argument is required to be a `.metta` path):

```
thread 'main' (...) panicked at src/main.rs:18:10:
usage: mork-metta <file.metta>
note: run with `RUST_BACKTRACE=1` environment variable to display a backtrace
```

There is no flag that prints the lowered Prolog or WAM code for a file, so no lowered
`find-divisor` clause was pasted.

## STATUS

STATUS: DONE

FILES CHANGED:
- `.scratch/wam-core/issues/49-measure.md` (created)

COMMANDS RUN:
- `sed -n '1,10p' examples/hyperpose_primes.metta > /tmp/t49a/fd.metta`
- `timeout 120 ./target/release/mork-metta --wam /tmp/t49a/run_<N>.metta` for N in 1000003, 10000019, 100000007, 1000000007, 10000000019 (timed with `date +%s%N`)
- `grep -n "Integer\|BigInt\|bigint\|is_int" src/wam/lower.rs | head -30`
- `target/release/mork-metta --wam --help 2>&1 | head -20`

TESTS:
- none

BLOCKERS:
- none

NEXT ACTION:
- lead reads the report

## Historical note (2026-12-08)

This measurement predates the WAM-Core/MORK parity integration (application `cc8207d`, WAM-Core `82d2901`). Current measurement work is in [wam-golden-parity/04](../../wam-golden-parity/issues/04-compute-performance.md) and [wam-timeout-fixes/06](../../wam-timeout-fixes/issues/06-hyperpose.md).
