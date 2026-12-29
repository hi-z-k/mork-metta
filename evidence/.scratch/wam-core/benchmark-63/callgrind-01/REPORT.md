# Callgrind exploratory profiles

App revision eec065fe5f473517fd6dd8c9466b2ebdcd11fac1; WAM-Core 82d2901fbfd72a4cdb905237edfa822bfff82127. Profiling image localhost/mork-parity-valgrind:local image ID 7fbab6c08f415c13ed392f03d2cac046b97a9136301b6549398d25fd07cff185, Valgrind 3.19.0. Release build features wam,python-bridge,prolog-bridge; RUSTFLAGS=-C target-feature=+aes,+sse2; binary SHA256 46c0ef2d7bfab5bb60c3d1e4d687de14335fee8fa92f343f553345e207224244. The earlier native-CPU benchmark binary raised SIGILL under Valgrind; those incomplete profiles are not used. The derived image upgrades glibc; this build and environment differ from the primary experiment.

Each case ran once per backend under Callgrind with a 180-second cap, exit 0. Outputs: empty program empty for both; direct loop 5000 and [5000]; space exact (0) and [(0)]. These agree with the expected backend display conventions. Raw profiles and self/inclusive call-tree annotations are in this directory. Counts are instrumented instructions, not elapsed time; inline attribution and overlapping inclusive call trees limit interpretation. These figures cannot establish uninstrumented speedup or isolate all components.

| Case | VM instructions | WAM instructions |
|---|---:|---:|
| Empty startup | 6,687,948 | 936,096,265 |
| Direct loop 5000 | 115,398,864 | 967,194,684 |
| Exact space 5000 | 50,036,048 | 1,521,254,627 |

The empty WAM call tree attributes 929,695,329 instructions (99.32% of the whole process, inclusive) to run_source -> Wam::new. Within it MachineBuilder::build accounts for 741,312,735 (79.19%); its children include load_top_level 401,979,230 (42.94%) and load_special_forms 113,670,763 (12.14%). These are nested inclusive counts, not additive. Machine::dispatch_loop appears as 703,934,840 inclusive (75.20%) across its callers and 96,702,963 self (10.33%). In this startup case, that dispatch is primarily initialization activity, not evidence that steady-state query execution costs 75%.

In the direct-loop case WAM totals only about 31.1 million instructions more than its empty startup; this difference is a rough cross-run comparison, not a measured phase or a clean subtraction. VM self-cost leaders include run_vm_inner (4.24%), integer cloning (3.21%), Atom cloning (3.15%), and memcpy (3.12%). In the space case, VM self-cost leaders include PathMap make_unique (3.03%) and hashing (2.80%). WAM dispatch_loop self cost is 11.32% of the space process, but includes startup and workload; inlining splits its costs across lines.

Candidate follow-ups: investigate reducing or sharing WAM initialization and built-in loading; separately measure steady-state queries in a reused WAM instance; inspect VM value cloning and allocation for direct calls; separate MORK space insertion and matching from WAM initialization. Verify every change with uninstrumented timings and correctness tests. These profiles do not yet identify a safe combination of backend components.
