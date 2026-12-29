# Find why a join with no results takes so long

Type: task
Status: claimed
Blocked by: 06

In mork-metta use `tests/wam_perf_probe.rs` to load once and repeat `join_none_20000`. Compare empty, 1,000 and 20,000 fact inputs. Time loading separately. Add one-hit and many-hit controls.

Trace `register_match_callback(&self, machine: &mut scryer_prolog::Machine)` and `matches(&mut self, space: &str, term: &Term) -> Result<Vec<Term>, String>` in `src/wam/mork_space.rs`. Count probes, candidates visited, term copies, allocations and failed matches. Check the calling goal in `src/wam/prelude.pl`. Ground lookups already use encoded keys. Confirm which path runs.

If the lookup scans, test passing bound keys earlier. If conversion dominates, test avoiding temporary results on misses. Use exact membership only under the conditions in 03. Keep the current path for unsupported inputs.

Pass when the paired 95% interval for new time divided by old time is below 1 on the target case. Verify hits, duplicates, stored variables, strings, decimals, errors and effects. Rerun the whole set without counters and report memory.

## Batch the compatible probes

The baseline warm comparison took about 1.1 s for WAM and 92 ms for the VM. Try batching nested matches in a collapse when both space names are literals, patterns have a flat supported shape, all inner variables get ground values from the outer match and the template has no effects.

In `src/wam/lower.rs`, lower that case to one helper before evaluating the template. In `src/wam/prelude.pl`, keep sequential matching as a fallback. In `src/wam/space_join.rs`, produce candidate pairs from the same ordered outer snapshot and exact ground lookup used today. In `src/wam/mork_space.rs`, register the callback using the existing term API. Keep both unifications in WAM. Any unsupported data or aliasing goes through the existing path. Keep this application logic out of Core.
