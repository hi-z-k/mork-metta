# Tasks and acceptance

1. Baseline: pin the three available executables, image, inputs and command lines; validate every answer and report build differences. Record balanced execution order, time, resource use and host load.
2. Coverage: map each component to source, comparable probes, oracle, measurement boundary and unsupported or unmeasured status.
3. Profile: obtain bounded Callgrind traces for comparable workloads where the binary and environment support it; preserve raw outputs and annotate caller/callee paths.
4. Report: independently review results and update the Markdown report with numerical findings, reproducibility details and limitations. Do not mark complete until the full ticket criteria are satisfied.
