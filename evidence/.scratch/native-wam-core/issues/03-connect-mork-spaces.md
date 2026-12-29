# Connect MORK spaces

Type: grilling
Label: wayfinder:grilling
Blocked by: 01, 02

Status: proposed

## Proposed approach

Keep SharedMorkSpaces in the application. Register add, remove and match as ordinary foreign predicates. Keep exact membership, bulk insertion and snapshot cursors optional. A minimal store needs only ordered matching and the mutations it supports. Report unsupported mutations explicitly. Never turn a store error into an empty match.

Preserve the current ordered snapshot as oracle. For enumeration, open a stable read view, yield one binding at a time on redo and close on exhaustion, cut, drop or error. Use bounded batches if measured crossing cost warrants them. Fall back to materialization when a store cannot maintain snapshot isolation. Never hold a write lock across WAM execution.

Use contains_exact only for a proven ground existential with identical equality semantics and no observable multiplicity or effects. A miss differs from unsupported. For variable joins push bound keys into indexed matching and stop only when the caller permits it. Test duplicates, variable sharing, Unicode, decimals, concurrent mutation between answers and unsupported paths.

Keep plan_install_steps and add_atoms_bulk for contiguous eligible ground runs. Flush before rules, overrides or effects. Preserve the committed prefix on partial write, skip later steps and never replay it. Compare fast paths on/off across chunk boundaries and 20k facts.
