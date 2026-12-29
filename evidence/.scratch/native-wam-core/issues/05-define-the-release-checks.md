# Define the release checks

Type: grilling
Label: wayfinder:grilling
Blocked by: 02, 03, 04, 06, 07, 08, 09, 10, 11, 12

Status: proposed

## Release checks

Follow the [work list](../TASKS.md) and [review checklist](../REVIEW.md). Compare the candidate with the current public branch for compatibility and with the pinned build for performance. Record the old and new feature lists, public API differences, migration instructions and rollback pin.

Each candidate must build from a clean checkout with an immutable revision and no local override. Verify standalone Core, the second frontend, both stores, application VM and WAM, bridges, golden outputs and large inputs. Verify no vendor setup is needed at the final pin. Record exact revisions, flags, lockfiles, binary hashes, evidence and rollback pin.

Block release on semantic gaps, unsafe lifetime behavior or missing evidence. Review the current results under ticket 06. No automatic waiver for slow cases. Keep the full fork and previous application pin recoverable.
