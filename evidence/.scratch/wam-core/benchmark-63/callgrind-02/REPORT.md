# Multiple-query Callgrind investigation

Pinned application eec065fe5f473517fd6dd8c9466b2ebdcd11fac1, WAM-Core 82d2901; compatible release binary SHA256 46c0ef2d7bfab5bb60c3d1e4d687de14335fee8fa92f343f553345e207224244; image localhost/mork-parity-valgrind:local ID 7fbab6c08f415c13ed392f03d2cac046b97a9136301b6549398d25fd07cff185. The profile binary uses -C target-feature=+aes,+sse2 rather than the original native CPU flags; the image also differs in glibc. These are exploratory profiles, not replacements for the preregistered experiment.

Two files each run as a single process: 100 distinct simple additions (existing comp_c1_repeated_100q.metta) and 10 countdown queries, each with 20,000 recursive steps (long_10q.metta). Both backends returned all 100 or 10 expected results, exit 0. Callgrind --tool=callgrind was run once for each case/backend; raw profiles, output and inclusive/self annotations are beside this file.

| Case | VM instructions | WAM instructions | WAM initialization inclusive | WAM eval inclusive |
|---|---:|---:|---:|---:|
| 100 simple additions | 8,448,159 | 939,747,142 | 928,386,085 (98.79%, one call) | 4,209,055 (0.45%, 100 calls) |
| 10 countdown queries, 20,000 steps each | 442,132,614 | 2,158,448,952 | 929,680,555 (43.07%, one call) | 1,221,707,617 (56.60%, 10 calls) |

Wam::new and Wam::eval are sibling calls in run_source; inclusive instruction counts include child calls. They are instruction counts under Valgrind, not elapsed-time shares. Thus initialization dominates the simple case, while evaluation exceeds initialization in the longer case. WAM machine dispatch is prominent in the long case (dispatch.rs attributed 324,674,063 self instructions, 15.04% of process instructions); inlining spreads related dispatch code over multiple entries and the count includes initialization. No steady-state wall-time fraction follows directly from this profile.

As a separate exploratory check, the same compatible binary and image were run uninstrumented in six alternating-order pairs per case, first pair excluded as warmup, without CPU isolation; medians over five pairs: simple VM 0.00906 s, WAM 0.37642 s; countdown VM 0.16692 s, WAM 0.64342 s. Every process exited 0; these timing runs did not independently revalidate stdout. Raw timings are in timings.json. Small sample, different build/environment and lack of CPU isolation preclude confirmatory speed claims. Do not subtract Callgrind counts or wall times and describe the result as separately measured evaluation time.

To reproduce the Callgrind operation for either file and backend, run in the pinned image with the benchmark directory mounted at /bench and app worktree mounted at /repo: `valgrind --tool=callgrind --callgrind-out-file=/bench/callgrind-02/NAME.callgrind /bench/target-callgrind/release/mork-metta [--wam] INPUT`; the run used a 600 s cap and herdr-heavy. Annotate with `callgrind_annotate --inclusive=yes --tree=both --auto=no --threshold=98 FILE` and separately `callgrind_annotate --auto=no --threshold=90 FILE`.
