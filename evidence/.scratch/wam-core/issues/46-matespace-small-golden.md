# 46: matespace_small: which result is right?

**What to build:** A user decision on the expected result, then the WAM fix or a written acceptance.

**Facts (checked 2026-11-26), these correct the old text of this ticket:**
- The line is `!(test (length (collapse ...)) 15)`. ADR 0001 says that a `test` line expects `[true]`, so the golden `[true]` is **correct under the accepted policy**. The old plan ("put the Oracle output in the golden") goes against ADR 0001.
- Hyperon 0.2.10 does not evaluate the query: it gives `(test (length ()) 15)`, because `once` is not defined there. With `once` defined it gives 690 (docs/hyperon-eval-order.md §4). So no oracle gives 15. Only the test author's PeTTa result does.
- WAM gives 56 (answers `[false]`, in 0.3 s). The doc explains why: depth-first order with no `collapse-bind` barrier lets each branch see atoms that earlier branches added.
- The VM times out (more than 30 s).
- Ticket 37 is wontfix and REVIEW.md lists this golden as "accepted". So the decision was already made once, but ticket 34 still counts it as a failure.

**Decision for the user (recommended: A):**
- A. Accept: keep the golden and write `matespace_small` in STATUS-wam.md as an accepted difference ("the expected 15 comes from PeTTa's evaluation order, which no backend copies"). This ends the ticket.
- B. Copy PeTTa's order: first work out by hand (from the doc's atom counts) which order gives 15, then change how `case`/`let` see space changes. This is a large change to evaluation order and may break other goldens.

**Blocked by:** None. It does not depend on MORK, because the result comes from evaluation order, not from how atoms are stored.

**Status:** resolved 2026-11-26 (option A chosen by user: accepted difference, golden unchanged)

- [ ] The user chose A or B
- [ ] A: the status file has the note, and the count of real failures goes down by 1
- [ ] B: `matespace_small` passes, no golden regresses, and the VM is not worse

## 2026-12-03: WAM-Core cutover follow-up

This ticket is historical. Current scope, dependencies, revision and acceptance criteria are in [the WAM golden parity follow-up](../../wam-golden-parity/issues/02-matespace.md). Preserve the earlier evidence and user decisions; refresh measurements on the published WAM-Core integration before implementation.
