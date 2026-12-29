# Long-probe phase collection report

- generated_utc: 2026-12-14T00:08:18Z
- ok: False
- measured_sample_count: 12
- measured_phase_sample_count: 6
- comparison_count: 6
- failure_count: 8

## Failures
- {"backend": "wam", "case": "join_none_20000", "count_match": true, "errors": ["empty_stdout"], "exit_code": -6, "iteration": 1, "kind": "oracle_failure", "mode": "plain", "multiset_match": true, "no_duplicates_actual": true, "ordered_sequence_match": null, "timed_out": false, "warmup": false}
- {"backend": "wam", "case": "join_none_20000", "count_match": true, "errors": ["empty_stdout"], "exit_code": -6, "iteration": 1, "kind": "oracle_failure", "mode": "instrumented", "multiset_match": true, "no_duplicates_actual": true, "ordered_sequence_match": null, "timed_out": false, "warmup": false}
- {"backend": "wam", "case": "join_none_20000", "iteration": 1, "kind": "missing_phase", "warmup": false}
- {"backend": "wam", "case": "broad_match_20000", "count_match": false, "errors": ["empty_stdout"], "exit_code": -6, "iteration": 1, "kind": "oracle_failure", "mode": "plain", "multiset_match": false, "no_duplicates_actual": true, "ordered_sequence_match": null, "timed_out": false, "warmup": false}
- {"backend": "wam", "case": "broad_match_20000", "count_match": false, "errors": ["empty_stdout"], "exit_code": -6, "iteration": 1, "kind": "oracle_failure", "mode": "instrumented", "multiset_match": false, "no_duplicates_actual": true, "ordered_sequence_match": null, "timed_out": false, "warmup": false}
- {"backend": "wam", "case": "broad_match_20000", "iteration": 1, "kind": "missing_phase", "warmup": false}
- {"backend": "wam", "case": "join_none_20000", "detail": {"instrumented_nonphase_stderr_sha256": "5e4daa9eceb2b0c8ce1a1ed3acd8a29f90fb6e657f0fa62c09e74c23800d7348", "instrumented_order_informational": true, "nonphase_stderr_match": false, "plain_nonphase_stderr_sha256": "1c0eb2cd0cb8d14582407bbc1b0e793eb5d8d51d2857edc1d152e8b297f59369", "plain_order_informational": true, "requirement": "both plain and instrumented pass strict multiset/count/no-dup oracle for same backend"}, "iteration": 1, "kind": "plain_instrumented_mismatch", "warmup": false}
- {"backend": "wam", "case": "broad_match_20000", "detail": {"instrumented_nonphase_stderr_sha256": "c749c9159f64b1b6b67229ef30cc240d6c561b4b003966f9fb2083ecc4708e14", "instrumented_order_informational": false, "nonphase_stderr_match": false, "plain_nonphase_stderr_sha256": "3ebae75c19a66a6ca26f1c99d2c84d9da035ae4582eaaadee1a3869877e34885", "plain_order_informational": false, "requirement": "both plain and instrumented pass strict multiset/count/no-dup oracle for same backend"}, "iteration": 1, "kind": "plain_instrumented_mismatch", "warmup": false}

## Comparisons
- inc_rule_20000 vm: pass=True plain_oracle=True instrumented_oracle=True
- inc_rule_20000 wam: pass=True plain_oracle=True instrumented_oracle=True
- join_none_20000 vm: pass=True plain_oracle=True instrumented_oracle=True
- join_none_20000 wam: pass=False plain_oracle=False instrumented_oracle=False
- broad_match_20000 vm: pass=True plain_oracle=True instrumented_oracle=True
- broad_match_20000 wam: pass=False plain_oracle=False instrumented_oracle=False
