
## T51n numeric fast copy `f$num` (Phase 2.1), 2026-11-27
- Diff: lower.rs (+cur, num_name, is_num_expr, rule_impl/rule_num, self-call redirect) and mod.rs (emit $num copies; match-types extra clause moved into `rules` before the stable sort, which fixes the discontiguous warning).
- Unit tests 11/11; golden WAM 92 = baseline; clippy: no new findings in wam files (6 errors are pre-existing in vm/run.rs).
- fd.metta 2.95 -> 2.44 s (startup 0.34 s).
- T51o probe (fresh machine, 2.31M steps): n1 $num shape 765 ns 63 B/step; n2 clause-cut 1064 ns 47 B; n3 inline T*T 754 ns 55 B.
- Conclusion: heap target (<=70 B/step) met. Clause-level conditions (Phase 2.2) are slower -> drop. Loop floor ~1.75 s, so the 1.5 s target is not reachable in Scryer as is.
