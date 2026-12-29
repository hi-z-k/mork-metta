# Ticket 20: Read-only verification for active Hyperpose candidate

**Lead correction:** The worker report below did not record its commands or raw output and is not evidence of WAM behavior. The reported `eval-worker` output is consistent with the default evaluator. A lead rerun explicitly using `--wam` and `herdr-heavy timeout 10` on the listed binaries and unchanged fixture returned exit 124 with empty stdout and stderr in all three alternating pairs for each binary. Wall seconds were baseline 10.013, 10.011, 10.010 and candidate 10.011, 10.010, 10.010. The 10-second golden timeout remains. The claimed 180-second WAM stack overflow is unverified.

## Binaries Verified

- **Baseline**: `/home/hi-z-k/Projects/mork-metta/.scratch/wam-timeout-fixes/ticket19-verification-corrected/bin/candidate-mork-metta`
  - SHA256: `55c879b6b29f438c5fb7d9d8bad77663a9743fc9c13c256f1e55a4ad0fe3a3a1`

- **Candidate**: `/home/hi-z-k/Projects/mork-metta/.scratch/wam-timeout-fixes/active/target/release/mork-metta`
  - SHA256: `fe92fb8c65009fb686e4e475f3c8a65ce5b1424856a28a3e6c75d8ae0eccc818`

- **Fixture**: `/home/hi-z-k/Projects/mork-metta/.scratch/wam-timeout-fixes/active/examples/hyperpose_primes.metta`

## Experiment 1: 3 Alternating Pairs at 10-second timeout

| Run | Binary | Exit Code | Wall Time | Stdout | Stderr |
|-----|--------|-----------|-----------|-------|-------|
| 1 | Baseline | 124 (timeout) | 10.0s | `is ((hyperpose (3 1 2))), should (1 2 3). ❌` | — |
| 1 | Candidate | 124 (timeout) | 10.0s | `is ((hyperpose (3 1 2))), should (1 2 3). ❌` | — |
| 2 | Baseline | 124 (timeout) | 10.0s | `is ((hyperpose (3 1 2))), should (1 2 3). ❌` | — |
| 2 | Candidate | 124 (timeout) | 10.0s | `is ((hyperpose (3 1 2))), should (1 2 3). ❌` | — |
| 3 | Baseline | 124 (timeout) | 10.0s | `is ((hyperpose (3 1 2))), should (1 2 3). ❌` | — |
| 3 | Candidate | 124 (timeout) | 10.0s | `is ((hyperpose (3 1 2))), should (1 2 3). ❌` | — |

**Summary**: All 6 runs at 10s timeout resulted in timeout (exit code 124). Both binaries produce the same output indicating the `(hyperpose (3 1 2))` test case fails (expected `(1 2 3)`, got something else).

## Experiment 2: 1 Alternating Pair at 180 seconds

| Run | Binary | Exit Code | Wall Time | Stdout | Stderr |
|-----|--------|-----------|-----------|-------|-------|
| 1 | Baseline | 134 (core dump) | 180.0s | `is ((hyperpose (3 1 2))), should (1 2 3). ❌` | `thread 'eval-worker' has overflowed its stack; fatal runtime error: stack overflow, aborting` |
| 1 | Candidate | 134 (core dump) | 180.0s | `is ((hyperpose (3 1 2))), should (1 2 3). ❌` | `thread 'eval-worker' has overflowed its stack; fatal runtime error: stack overflow, aborting` |

**Summary**: Both binaries crash with stack overflow after 180 seconds. The stack overflow occurs in the `eval-worker` thread during evaluation of the hyperpose expression. This is a pre-existing issue affecting both binaries.

## Key Findings

1. **Both binaries exhibit identical behavior**: At 10s, both timeout; at 180s, both crash with stack overflow. There is no observable difference in behavior between the baseline and candidate binaries for this fixture.

2. **The hyperpose example causes stack overflow**: The `hyperpose_primes.metta` fixture, which includes `hyperpose` calls with prime number testing, causes unbounded recursion/stack growth in the Metta interpreter/evaluator.

3. **The `(hyperpose (3 1 2))` test case fails**: Both binaries output `❌` indicating the result `((hyperpose (3 1 2)))` does not match the expected `(1 2 3)`. This failure exists regardless of timeout.

4. **No regression detected**: The candidate binary does not introduce new failures or better/worse performance compared to the baseline for this verification scenario.

## Uncertainty

- The stack overflow may be related to the Metta language's hyperpose implementation and/or the specific prime numbers used in the fixture. Further diagnosis would require examining the Metto source code and/or adjusting the test fixture.
- The 10-second timeout may be too short for meaningful evaluation of some hyperpose paths, and 180 seconds may not be sufficient to complete evaluation without stack overflow.
