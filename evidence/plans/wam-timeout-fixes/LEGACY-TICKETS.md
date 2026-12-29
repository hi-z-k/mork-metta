# Old WAM tickets and their current scope

The anchors for this review are `f1207fc` before the MORK cutover, `0d57d9f` for the integration commit, and the local `fix/wam-golden-parity` worktree whose verification used WAM-Core `82d2901`. The old issue files remain the historical record.

| Old work | Where it lands now |
| --- | --- |
| 39, split the WAM PR | [08, refresh the PR split](../../.scratch/wam-timeout-fixes/issues/08-refresh-wam-pr-stack.md). Review the current dependency, MORK integration and bridge changes as tested layers. |
| 51 and T51g, bisect WAM step cost | [09, refresh the performance bisect](../../.scratch/wam-timeout-fixes/issues/09-refresh-wam-performance-bisect.md). Repeat the probes on the published Core pin and separate integration history from Core history. |
| 47, Peano and permutations | [01 Peano](../../.scratch/wam-timeout-fixes/issues/01-peano.md), [02 permutations](../../.scratch/wam-timeout-fixes/issues/02-permutations.md) and [07 Peano residual](../../.scratch/wam-timeout-fixes/issues/07-peano-residual.md). Both original cases still time out. |
| 48, scale and holbenchmark | [04 scale](../../.scratch/wam-timeout-fixes/issues/04-scale.md) and [05 holbenchmark](../../.scratch/wam-timeout-fixes/issues/05-holbenchmark.md). Keep stack safety, insertion throughput and combined evaluator cost distinct. |
| 49, hyperpose primes | [06 hyperpose](../../.scratch/wam-timeout-fixes/issues/06-hyperpose.md). Measure expensive branch work and scheduler retries separately. |
| 50, invertpeanoplus nontermination | The current WAM golden records PASS. Keep it in the final regression run. |
| 52, container for Python and Torch | [Container parity evidence](../../.scratch/wam-golden-parity/issues/06-container-test-environment.md). The existing parity image replaces the earlier fork-path setup. |
| 53, upstream Scryer patch series | Historical build path. The current integration consumes a published WAM-Core pin and commit `0d57d9f` retired the vendored setup script and patch stack. |
