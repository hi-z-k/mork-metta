# 37: Match Hyperon's result order for `let`/`case` with side effects

**What to build:** Programs that add atoms inside nondeterministic `let`/`case` give the same result count as Hyperon. matespace_small returns 56 results where Hyperon returns 15, because depth-first order lets dead branches run before later branches see their atoms.

**Changes needed:**
- Find out in `hyperon-0.2.10` when `case` and `let` take the snapshot of the scrutinee, and when branches that return `(empty)` are dropped. Write the finding in `docs/` before coding.
- Change the lowering of `case`, `let` and `let*` to follow that order (breadth-first over alternatives, or the same snapshot points).
- Check the VM backend gives the same answers.

**Blocked by:** 35 (matespace_small needs the fast space to run to the end)

**Status:** wontfix (golden 15 is the test literal; real Hyperon 0.2.10 gives (length ()); see docs/hyperon-eval-order.md)

- [ ] matespace_small and matespace2 pass
- [ ] No regression in the other goldens
