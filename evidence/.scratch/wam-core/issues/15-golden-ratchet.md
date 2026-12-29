# 15: Golden ratchet for the WAM backend

**What to build:** Running the golden harness with the WAM backend writes a baseline of the passing golden files, then fails when a golden file in the baseline stops passing. This finishes ticket 14.

**Blocked by:** None (can start immediately)

**Status:** done

- [ ] A baseline file lists every golden file that passes now (26)
- [ ] The harness fails when a listed golden file fails
- [ ] The harness updates the baseline when more golden files pass, never when fewer pass
- [ ] The run uses the release build and a 20 s timeout per golden file
- [ ] All existing tests pass (unit, integration, VM backend and fork tests)
