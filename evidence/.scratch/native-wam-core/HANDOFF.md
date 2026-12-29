# Resume WAM-Core work

Follow the [plan](PLAN.md), [tickets](map.md) and [review checks](REVIEW.md). Start with 06 and 08. Use 07 for the independent build comparison.

The fixed comparison is mork-metta `288c2a3` with WAM-Core `4c6641fe`. Build that pair from clean revisions with a fresh target directory. The application uses the Git dependency in Cargo.toml. The old vendor setup was retired in `d49e5c5`.

The archived VM binary still matches the SHA-256 in the [earlier report](bench-fork-stackfix/report.md). Keep it available for ticket 06. No timing result exists here yet for the current pair.

[Cleanup inventory](../archive/wam-cleanup-20261218/README.md)
