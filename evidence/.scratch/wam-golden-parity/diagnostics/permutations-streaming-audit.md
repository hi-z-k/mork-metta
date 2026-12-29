# Permutations Streaming Audit — Ticket 03

## Source inspected

- `/home/hi-z-k/Projects/mork-metta-wam-integration/examples/permutations.metta`
- `/home/hi-z-k/Projects/mork-metta-wam-integration/src/wam/lower.rs` (lines 1817-1861)
- `/home/hi-z-k/Projects/mork-metta-wam-integration/src/wam/prelude.pl` (lines 283-286)
- Binary: `/home/hi-z-k/Projects/mork-metta/.scratch/wam-golden-parity/diagnostics/baseline-bin`

---

## Static analysis of `b_match` / `b_match_mode`

`lower.rs:1817-1861` (`b_match` / `b_match_mode`):

```rust
fn b_match(...) -> Result<bool, String> {
    self.b_match_mode(rest, out, goals, false)  // stream_multi = false ALWAYS
}

fn b_match_mode(..., stream_multi: bool) -> ... {
    ...
    if let Expr::List(items) = pat
        && let Some(Expr::Symbol(head)) = items.first()
        && head == ","
    {
        // conjunction pattern detected
        ...
        let pred = if stream_multi && self.is_simple_data_template(tmpl) {
            "space_match_each_"   // STREAMING — per-result template execution
        } else {
            "space_match_all_"    // MATERIALIZE ALL — findall then member
        };
        goals.push(Term::compound(pred, [sv, Term::List(patterns)]));
    }
```

Since `b_match` always passes `stream_multi = false`, **any `match` with a `,` (conjunction) pattern always uses `space_match_all_`**, never `space_match_each_`.

`space_match_all_` (prelude.pl:283-286):

```prolog
space_match_all_(S, Patterns) :-
    findall(Patterns, space_match_each_(S, Patterns), Matches), member(Patterns, Matches).
```

This **materializes ALL matches via `findall` first**, then iterates via `member`. The template runs one-at-a-time via `member` backtracking, but ALL matches must be computed upfront.

Unit test confirmation (`src/wam/lower.rs:2497-2515`, `multi_match_effectful_or_unknown_direct_collapse_retains_snapshot`):

```rust
for src in [
    "(= (f) (collapse (match &self (, (a $x) (b $x $y)) (add-atom &self (c $y)))))",
    "(= (f) (collapse (match &self (, (a $x) (b $x $y)) (helper $y))))",
    "(= (f) (collapse (match &self (, (a $x) (b $x $y)) (pair (sub $x) $y))))",
    "(= (f) (collapse (match &self (, (a $x) (b $x $y)) ($fn $y))))",
] {
    let (clause, aux) = lower_rule_and_aux(&defs, src);
    let uses_all = term_has_functor(&clause, "space_match_all_")
        || aux.iter().any(|t| term_has_functor(t, "space_match_all_"));
    let uses_each = term_has_functor(&clause, "space_match_each_")
        || aux.iter().any(|t| term_has_functor(t, "space_match_each_"));
    assert!(uses_all, "expected space_match_all_ for {src}");
    assert!(!uses_each, "unexpected space_match_each_ for {src}");
}
```

Every conjunction pattern in `match` — even with simple templates — uses `space_match_all_`, never `space_match_each_`.

---

## Permutations.metta match structure

`examples/permutations.metta` lines 14-23:

```metta
!(test (length (collapse (match &self
                                 (, ($_1 != $_2)
                                    ($_2 != $_3) ($_3 != $_1)
                                    ($_3 != $_4) ($_4 != $_2) ($_4 != $_1)
                                    ($_4 != $_5) ($_5 != $_3) ($_5 != $_2) ($_5 != $_1)
                                    ($_5 != $_6) ($_6 != $_4) ($_6 != $_3) ($_6 != $_2) ($_6 != $_1)
                                    ($_6 != $_7) ($_7 != $_5) ($_7 != $_4) ($_7 != $_3) ($_7 != $_2) ($_7 != $_1)
                                    ($_7 != $_8) ($_8 != $_6) ($_8 != $_5) ($_8 != $_4) ($_8 != $_3) ($_8 != $_2) ($_8 != $_1)
                                    (E $_1 $_2 $_3 $_4 $_5 $_6 $_7 $_8 $x $state))
                                 (state1 $state))))
             362880)
```

The match pattern starts with `,` — a conjunction of ~49 `!=` constraints plus `(E ...)` plus `(state1 $state)`.

Since the pattern starts with `,` and `b_match` passes `stream_multi = false`, **`space_match_all_` is used**. All matches are materialized via `findall` before `state1` filtering is applied.

---

## Empirical results (baseline binary, WAM backend, release mode)

| Case | Exit code | Elapsed | Verdict |
|------|-----------|---------|---------|
| permutations K=8 (WAM) | 124 | >10s | TIMEOUT |

Command: `timeout 10 /home/hi-z-k/Projects/mork-metta/.scratch/wam-golden-parity/diagnostics/baseline-bin --wam examples/permutations.metta`

Exit code 124 = timeout. **WAM cannot complete the permutations test within 10 seconds.**

The same pattern on VM completes (from prior T04 benchmark data, WAM `match-2048` took 0.4674s but permutations at K=8 with 362880 results times out).

---

## Analysis

### Why WAM times out

`space_match_all_` executes `findall(Patterns, space_match_each_(S, Patterns), Matches)` which:

1. Enumerates **all** matches of the conjunction pattern against the space
2. Collects them into a list `Matches`
3. Then iterates via `member(Patterns, Matches)`

For permutations with 8 variables (`$_1`..`$_8`) taking values 1-8, all distinct:
- Total permutations: 8! = 40,320
- `$state` ranges 1..9 (from `E` facts at lines 5-13)
- Total expected results: 40,320 × 9 = 362,880 (matches the test expectation)

`space_match_all_` must **materialize all 362,880 matches** via `findall` before `member` can return the first one and `state1` filtering can apply. This is O(N) memory and O(N) time just to materialize, where N = 362,880.

By contrast, `space_match_each_` would stream one match at a time, allowing `state1` to filter early and avoiding materialization of the full result set.

### Hypothesis (unproven without fix)

If `stream_multi` were set to `true` AND `is_simple_data_template(tmpl)` returned true for `(state1 $state)`, WAM would use `space_match_each_` and stream results one at a time, potentially avoiding full materialization. However:

1. `b_match` currently hardcodes `stream_multi = false`
2. Even if changed, `is_simple_data_template` must return true for `(state1 $state)` — this needs verification

---

## Files referenced

| File | Purpose |
|------|---------|
| `examples/permutations.metta` | Test case with conjunction match, expects 362880 results |
| `src/wam/lower.rs:1817-1861` | `b_match` / `b_match_mode` — `stream_multi` hardcoded to `false` |
| `src/wam/lower.rs:2497-2515` | Unit test confirming `space_match_all_` for all conjunction patterns |
| `src/wam/lower.rs:2529-2563` | Unit test confirming `space_match_all_` even for simple templates |
| `src/wam/prelude.pl:283-286` | `space_match_all_` — `findall` materializes all matches |
| `.scratch/wam-golden-parity/diagnostics/baseline-bin` | Release binary used for probe |

## Verification commands

```
# 1. Verify timeout (WAM cannot complete permutations within 10s)
timeout 10 /home/hi-z-k/Projects/mork-metta/.scratch/wam-golden-parity/diagnostics/baseline-bin --wam examples/permutations.metta; echo "EXIT: $?"

# 2. Verify dump uses space_match_all_ (uses smaller timeout since program is slow)
timeout 5 env MORK_WAM_DUMP=1 /home/hi-z-k/Projects/mork-metta/.scratch/wam-golden-parity/diagnostics/baseline-bin --wam examples/permutations.metta 2>&1 | grep -c "space_match_all_"
```

Expected results: exit code 124 (timeout), grep count > 0 (space_match_all_ present in dump).

## Correction after lowerer update (2026-12-04)

The audit above described the pre-optimization implementation. Current `src/wam/lower.rs` routes direct matches inside `collapse` through `body_for_aggregation`, which calls `b_match_mode(..., true)`. For `permutations.metta`, `is_simple_data_template` accepts `(state1 $state)`: `state1` is not a builtin or MeTTa definition and its argument is a simple variable. The current lowerer therefore selects `space_match_each_`; it does not use `space_match_all_` for this direct collapse. The three focused streaming/fallback tests passed.

The final 103-case golden still times out on `permutations` at 10 seconds after this change. The program expects 362,880 results, and `collapse` still has to collect those results. This points to full result generation/collection as the remaining measured workload; the earlier intermediate snapshot materialization explanation is superseded. A 6/7/8-size result-count timing series is still needed to isolate its growth rate. The earlier `baseline-bin` dump cannot establish the current predicate selection because it predates the lowerer change.
