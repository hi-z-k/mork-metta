# Split Wam::load into rule compile and space bootstrap modules

Type: task
Status: ready-for-agent
Parent: [Map WAM costs against the VM](../map.md)
Blocked by: none
Related: [11 bulk fact stack overflow](11-mork-wam-bulk-fact-stack-overflow.md)

## Question

`Wam::load` in [`src/wam/mod.rs`](/home/hi-z-k/Projects/mork-metta/src/wam/mod.rs) is a **shallow orchestrator**: one public entrypoint owns parsing side effects, **Function predicate** compile, dynamic-rule routing, specialization facts, equation-as-data export, and **MORK space** fact bootstrap (the `asserts` → `conjunction` → `run_query` path that overflows on ~20k facts).

Can we deepen this into two **modules** with small **interfaces** so each concern is testable and bugs have **locality**?

## Exploration findings

Current `load` phases (single function, ~190 lines):

| Phase | Output | Failure mode today |
|-------|--------|-------------------|
| CLP module toggle | `use_module(clpz)` | query error |
| Signature harvest | `self.sigs` | parse error |
| Static vs dynamic `=` partition | `defs` / `dyn_defs` | — |
| `collect_dynamic` / `matches_equations` scans | extra asserts | — |
| Top-level facts (non-`=`) | `space_put_` terms in `asserts` | **stack overflow** when \|asserts\| ≳ 19.4k |
| Runnable specialization | more `space_put_` | same |
| `match &self (= ..)` | duplicate equations as facts | same |
| Dynamic equations | `space_add_` goals | separate path |
| Static equations | WAM **Install** via `add_clauses(rules)` | compile error |
| Dynamic call wrappers | extra clauses | — |
| **Bootstrap query** | one `conjunction(asserts)` clause + `run_query` | Rust stack |

`Wam::eval` / `inc_rule_20000` use the **rule + per-query eval** path only; they never stress the bootstrap query.

The **MeTTa compiler** lowerer ([`src/wam/lower.rs`](/home/hi-z-k/Projects/mork-metta/src/wam/lower.rs)) is already a separate module; the gap is **load orchestration** and **space bootstrap**, not lowering itself.

## Proposed shape (design only)

1. **RuleCompile** (interface): inputs = static/dynamic `=` forms + sigs → **Install** clauses on `Machine`; no `space_put_` batching inside.
2. **SpaceBootstrap** (interface): inputs = ground fact `Expr`s + dynamic add/remove intents → atoms in **MORK space**; **must not** build one comma chain unbounded (delegate chunking or bulk API to ticket 11/14).

Orchestration in `Wam::load` becomes: parse once → RuleCompile → SpaceBootstrap → optional auxiliary queries (chunked).

**Deletion test:** Removing `SpaceBootstrap` should not scatter fact-install logic across `eval` or the CLI; removing `RuleCompile` should not hide compile logic in prelude Prolog.

## Acceptance criteria

- Documented internal seams (modules or `mod` files) with one test each: rule-only load, fact-only load, combined load matching today's golden examples.
- `inc_rule_*` and small golden files behave unchanged.
- Space bootstrap errors surface as `WamError` with phase hint (`rule_compile` vs `space_bootstrap`).
- Ticket 11 fix lands behind the **SpaceBootstrap** interface (implementation may be same PR or follow-up).

## Non-goals

- Changing **Oracle** / golden semantics.
- Rewriting prelude.pl `space_match_` (search path).

## Comments

Architecture review candidate: *Split rule compile from space bootstrap* (Worth exploring). No code in this ticket.

## Plan

This ticket splits load work into two modules. Do it after the stack fix has a home, so the split does not move the bug.

### Already done

- `Wam::load` still mixes rule Install and space bootstrap in one function on the main sources.
- The pinned experiment already has `src/wam/space_bootstrap.rs` for the direct-load variant. That file is the starting shape, not the finished split.

### Remaining work

1. On the pinned MORK-WAM tree, move rule Install (equations, dynamic wrappers, aux clauses, `add_clauses`) into one module. Its interface is: parsed equations in, installed predicates out, `WamError` on compile failure. It does not call `space_put_`.
2. Move fact bootstrap into the existing space-bootstrap module. Its interface is: ground facts and dynamic atom edits in, atoms in the `&self` MORK space out. Chunking from ticket 11 and direct batches from ticket 17 stay inside this module.
3. Leave `Wam::load` as the caller: parse once, compile rules, then bootstrap space. A failure names the phase (`rule_compile` or `space_bootstrap`).
4. Tests: rule-only file, fact-only file, and one file with both. `inc_rule_20000` answers stay `2..20001` in order. A compile error must leave the space unchanged.
5. Do not change `space_match_` or golden answer text.

### Done when

Deleting the space-bootstrap module would remove fact install from one place, and the three tests above pass on the pinned tree.
