# Define the minimum Core build

Type: grilling
Label: wayfinder:grilling
Blocked by: 02, 03, 04

Status: claimed

## Build comparisons

Use one small consumer that installs a recursive rule and reads its answers. Keep compiler, release settings, target and stripping identical. Compare the following builds at the same revision before changing defaults.

| Build | What it checks |
|---|---|
| Current defaults | Cost of all-simple-cross, TLS and HTTP |
| No default features | Smallest working library |
| App features only | Cost of HTML and XML together and separately |
| Proposed defaults | Same behavior as the smallest verified build |

Start with `default = []` as a proposal. Keep an explicit way to restore the old feature set. Check REPL, hostname, FFI, crypto, network, markup, build scripts and bundled Prolog libraries for direct and indirect dependencies. Test runtime imports before making libraries optional. Keep generic arithmetic, clause loading and indexing available.

For each build record unique normal and build dependencies separately, stripped bytes, embedded library bytes, startup allocations, peak memory, first use and repeated calls. Record limits from the baseline before editing. Require fewer dependencies and fewer stripped bytes than the old defaults. Compare the app to its own pin separately. Investigate any increase in memory or time.

Keep `361f1e36` as historical backup and the current pin as rollback. Change one group at a time. Run the [review checks](../REVIEW.md) after each change. Restore anything with an unexplained caller.
