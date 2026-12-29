# Define fair comparisons and answer checks

Type: task
Label: wayfinder:task
Status: superseded

Remaining work moved to [Design complete component probes and cost attribution](08-component-measurement-design.md).
Parent: [Map WAM costs against the VM](../map.md)
Blocked by: 02

## Question

Turn the coverage matrix into inputs whose semantic work matches. Which probes can compare the same operation at the same boundary, which share an implementation and need a direct baseline, and which require separate measurements?

Record expected answer counts, order where specified, duplicate multiplicity, state changes and errors. Verify before accepting timings. Use the public library or explicit complete-answer forms for multi-answer tests because the existing bare VM CLI can return only the first answer. Keep first-answer tests separate, and record shared, non-equivalent, unsupported or blocked rows explicitly. A row needs evidence for both paths, or a source-backed reason and a behavioral check where a feature is absent.

Prerequisites

- [Define complete backend component coverage](02-define-component-coverage.md)
