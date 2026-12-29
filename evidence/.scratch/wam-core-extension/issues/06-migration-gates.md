# WAM backend migration and checks

Type: grilling
Blocked by: 01, 03, 04, 05

## Question

Choose the first end-to-end migration and define the checks required for each step. Use the golden harness and ticket 51 benchmarks to measure correctness, wall time, and heap growth. Keep the patched backend until WAM-Core meets the current golden pass baseline. Define the final comparison with the VM backend on the same inputs, machine, and release settings. Record output agreement, elapsed time, and peak memory for each workload. Decide how to report startup and timeouts, and how to recover if the dependency switch fails.

## Prerequisites

- [WAM-Core repository and cutover](01-repository-cutover.md)
- [Swappable space store contract](03-store-contract.md)
- [Builtins that yield one answer at a time](04-choice-points.md)
- [Extension heap cells and memory ownership](05-heap-cells.md)

## Comments

The user approved release-build comparisons on the same machine and inputs. Show elapsed time and peak memory per workload, with startup measured separately. The golden baseline gates cutover. The benchmark results guide optimization.
