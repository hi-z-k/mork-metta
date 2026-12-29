# Upstream WAM PR stack

The reviews target `iCog-Labs-Dev/mork-metta:WAM-core`. Start with [PR #4](https://github.com/iCog-Labs-Dev/mork-metta/pull/4). Submit the next PR after the previous change reaches `WAM-core`. If upstream uses a squash merge, rebase the next layer onto the new upstream head and check that its diff contains only that layer.

| Order | Review | Head branch | Body |
|---|---|---|---|
| 1 | feat(wam): add MORK-backed MeTTa evaluation | `feat/wam-mork-backend` | [Body](bodies/01.md) |
| 2 | feat(wam): support Prolog calls and MeTTa imports | `feat/wam-prolog-bridge` | [Body](bodies/02.md) |
| 3 | feat(wam): reuse the Python bridge | `feat/wam-python-bridge` | [Body](bodies/03.md) |
| 4 | perf(wam): reduce query overhead and restore state after errors | `feat/wam-query-execution` | [Body](bodies/04.md) |
| 5 | perf(wam): reduce startup and fact-loading work | `feat/wam-startup-and-loading` | [Body](bodies/05.md) |
| 6 | test(wam): add shared VM and WAM regression coverage | `feat/wam-golden-regressions` | [Body](bodies/06.md) |

The older WAM to final WAM comparison uses fresh processes and reused machines in separate 12-block runs. The archived VM is the third reference in both runs.

- [Cold benchmark](cold-full-gain/report.md)
- [Reused-machine benchmark](warm-full-gain/report.md)
- [Per-layer verification](verification-summary.log)
