# 50: invertpeanoplus does not stop on the WAM backend

**What to build:** `(let (plus $A (S Z)) (S (S (S (S Z)))) $A)` stops and gives `(S (S (S Z)))` on the WAM backend, like the VM does (22 ms for the whole file).

**Facts (checked 2026-11-26):**
- The file split into parts: the forward line alone passes. The `$B` search (`plus (S Z) $B`) passes. The `$A` search (`plus $A (S Z)`) runs forever, so the whole golden times out.
- Likely cause: the WAM evaluates `(plus $A (S Z))` to a value first, then unifies it with the `let` pattern. With `$A` free, `plus` makes an endless stream of answers (Z, S Z, S S Z ...). `test` collects **all** answers (findall), so it never ends. The VM probably pushes the expected result into the call, so a wrong branch fails early (`(S (plus $x $y))` against `(S (S (S (S Z))))`, then one level down).
- The collapse line (`$A + $B = 4`) and the `once` line need the same behaviour.

**Changes needed:**
1. Confirm the cause. Find where the VM does this (search `src/eval` for the handling of `let` with a non-variable pattern) and write the rule in one sentence in this ticket.
2. Copy that rule in `src/wam/lower.rs`: when the `let` pattern is not a plain variable and the value is a call to a **Function predicate**, pass the pattern into the call as its result argument, so unification happens before the recursion goes deeper. A post-check after the call is not enough.
3. Add a small WAM test for each of the 3 search lines.

**Blocked by:** None

**Status:** resolved 2026-11-26 (92/103; invertpeanoplus 0.3 s)

- [ ] The cause is written in this ticket, with the VM file and line
- [ ] `invertpeanoplus` passes on WAM within 10 s
- [ ] No golden file regresses

## Answer
Cause was not the `let` lowering. It was the clause body `(S (plus $x $y))`: the constructor was unified with the expected result only AFTER the inner `plus` call, so `plus $A (S Z)` recursed forever with an unbound first argument. Fix in `src/wam/lower.rs` (`body`, constructor branch): insert the `unify(out, (S ...))` goal BEFORE the argument calls. Golden 89 -> 92 (invertpeanoplus, cut, once).
