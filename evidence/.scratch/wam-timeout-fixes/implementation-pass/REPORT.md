# Timeout implementation pass

Application source begins at local stack tip `cc8207d`, tree `2381b92b`. The three experimental files were copied to the disposable `repo/` directory from the separately prepared prototypes. The WAM integration worktree retains its original changes.

| Scope | Prototype |
| --- | --- |
| Peano | Keep the MORK encoder buffer and lookup under one read lock. This avoids copying the encoded buffer on a ground query. |
| Permutations and Matespace | Use `findall` with a constant template when the direct result of `collapse` is only used for its length. Run the original goal for each answer. |
| Scale | Reuse the existing space name on insertion into a known space. |

The combined release suite in the parity container passed 194 tests with seven ignored. The original golden harness reported 94 passes, one failure, eight timeouts and no crashes. A focused baseline/prototype comparison passed four assertions for empty results, duplicate results and writes made during evaluation. The original timeouts remain open.

The exact container command and historical build are in `run.sh`. Logs include `logs/prototypes.log`, both count probe outputs, and the historical build log. The paired reduced workloads in `compare.sh` use the saved published Core baseline binary and the combined scratch prototype. They check output and keep the 10-second limit. The baseline has only WAM enabled while the prototype enables both bridges. Treat the timings as evidence about the combined change in this setup and avoid attributing a small difference to one patch.

## Reduced comparisons

All 12 reduced runs passed the expected output check. Mean baseline versus combined prototype elapsed time was 5.241 s versus 5.295 s at Peano K=150, 1.969 s versus 1.939 s at Permutations K=6, and 4.003 s versus 3.851 s for Scale's 100,000 insert fixture. The two scale pairs moved in opposite directions. These runs give no consistent evidence of a speedup. [Raw timings](logs/paired.tsv)

The exact Holbenchmark file timed out. An isolated fold fixture returned false because its extraction omitted the `fold-nested` and `deep-nest` definitions. The archived full-definition fixture returned true on a correctness retry. Its timing during a concurrent build was discarded. [Holbenchmark issue](../issues/05-holbenchmark.md)

The first historical executable build reported that `add_clauses` was missing. The patch checks had run from a directory under a different Git worktree and skipped patch paths. After initializing the disposable vendor directory as its own Git root, all seven patches applied and the public method was found in the source. The corrected build uses the same locked dependencies.
