# 38: cut and once: the golden contradicts itself

**What to build:** A decision on the `cut` and `once` goldens, then one small golden edit. This is **not** a WAM bug.

**Facts (checked 2026-11-26):**
- `translatepredicate` passes now. It is no longer part of this ticket.
- WAM output for both examples: `[()]` then `[true]`. The VM gives `[true]` on line 1.
- Golden line 1 is `[(), ()]`. It comes from Hyperon, where `cut` does nothing and `once` is not defined. So `match-single` gives 2 results, and `add-atom` adds both `(bar 1)` and `(bar 2)`.
- Golden line 2 is `[true]`. It is the `test` verdict (ADR 0001) and expects only `(bar 1)` in the space. That is true only if `cut`/`once` keep 1 result.
- So line 1 and line 2 cannot both pass with one meaning of `cut`. DISAGREE.md (cut #1, once #1) shows the same conflict.

**Decision for the user (recommended: A):**
- A. Change golden line 1 to `[()]` for `cut` and `once`. Write it in ADR 0001 as a known exception: "when Hyperon lacks a form, the bare line follows the PeTTa result, so that the file agrees with itself".
- B. Keep the goldens. Write both as accepted failures in `tests/golden/STATUS-wam.md`.

**Changes needed (after the decision):**
- A: edit `tests/golden/cut.expected` and `tests/golden/once.expected` line 1, add the ADR note, and run the goldens on both backends. The VM result for line 1 (`[true]`) is then still a VM bug. Write it in STATUS-vm.md. Do not fix the VM here.
- B: only the status note.

**Blocked by:** None

**Status:** resolved 2026-11-26 (option A chosen by user: line 1 of cut/once goldens is now `[()]`; VM still gives `[true]` there, a VM bug left alone)

- [ ] The user chose A or B
- [ ] `cut` and `once` pass on WAM (A), or are written as accepted (B)
- [ ] No other golden changes
