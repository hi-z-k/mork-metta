# WAM backend: VM-parity bulk fact load (SpaceHooks or host bulk seam)

Type: research
Status: ready-for-agent
Parent: [Map WAM costs against the VM](../map.md)
Blocked by: none
Related: [11 stack overflow](11-mork-wam-bulk-fact-stack-overflow.md), [12 load split](12-wam-load-orchestration-split.md), wam-core [40-mork-hooks](../../wam-core/issues/40-mork-hooks-add-match-ground.md) (superseded scope; hooks still in tree)

## Question

The **VM backend** loads large data files with parallel parse and **`add_atoms_bulk`** into **MORK space** ([`src/eval/io.rs`](/home/hi-z-k/Projects/mork-metta/src/eval/io.rs), [`src/space/core.rs`](/home/hi-z-k/Projects/mork-metta/src/space/core.rs)). The **WAM backend** has no equivalent: ground facts become thousands of `space_put_` goals in one Prolog **conjunction** (ticket 11).

Is there a **deep module** at the **Extension API** seam that matches VM **leverage** (one bulk operation, testable interface) without a giant Prolog term?

## Exploration findings

| Path | State | Notes |
|------|-------|-------|
| Prolog `space_put_` → `$sp_add` | **In use** | Scryer **Core** copies heap term per fact; driven from mega-goal today |
| `SpaceHooks` → `$sp_hadd` / `$sp_hmatch` | **Patch only** | [`patches/scryer/0007-*.patch`](/home/hi-z-k/Projects/mork-metta/patches/scryer/0007-feat-SpaceHooks-host-callbacks-and-sp_hadd-sp_hmatch.patch); `Machine::set_space_hooks`; **no host adapter** in current `src/wam/` (no `mork_space.rs` on `feat/wam-core`) |
| Host `Wam::load` asserts | **In use** | Builds `Vec<Term>` then `conjunction(asserts)` |

Historical wam-core ticket 40 planned `src/wam/hooks.rs` implementing `SpaceHooks` over `MorkSpace` with Term→Expr→Atom (no Prolog text). Marked superseded for tracer-bullet goldens, but the **hook machinery** remains the best **second adapter** at the space seam (Core builtin vs host callback).

**Chunked conjunction** (ticket 11 minimal fix) does not require hooks but keeps facts on the Prolog bootstrap path (shallower **depth**).

## Research deliverables

1. **Decision memo** (in ticket `## Answer` when resolved): recommend one of:
   - **A.** Chunked `space_put_` only (lowest risk).
   - **B.** Host bulk API: `Wam::install_ground_facts(&[Expr])` calling `$sp_add` in a Rust loop (no comma chain).
   - **C.** Wire `SpaceHooks` to **MORK space** for `&self` and route `space_put_` / `space_match_` through hooks (larger seam move; aligns with Extension design).
2. Spike criteria: load 20k `(jn i)` facts; memory and time vs VM bulk loader on same machine; match smoke query from long-probes.
3. List golden / matespace risks if `space_match_` path changes.

## Acceptance criteria

- Written recommendation with tradeoffs (locality, test surface, golden risk).
- If B or C chosen, follow-up implementation ticket(s) with clear **interface** and blocked-by link to 11/12.
- No requirement to implement in this research ticket unless the memo picks A and closes the question.

## Comments

This is the unexplored **alternative** to chunking from the architecture HTML report. VM already proves bulk insert at the **MORK space** layer; WAM should not remain the outlier.
## Progress update — 2026-12-16

A direct ground-fact prototype exists in ../ground-fact-install-17/ for pinned MORK-WAM. The current branch uses a different space store. Integration and semantic review remain.

## Plan

This ticket chooses the store path. Ticket 17 already built one option. Close the choice in writing.

### Already done

- Option A, chunked `space_put_`, is the stack fix.
- Option B, a host bulk write of eligible ground facts into the same `&self` MORK space, is the isolated prototype in `../ground-fact-install-17/`.
- Option C, routing all `space_match_` through SpaceHooks, is not implemented. The pinned tree already uses MORK hooks for add. Match still goes through the existing hook list path.

### Remaining work

1. Write `## Answer` in this ticket. Recommend B for eligible ground facts, with A as the fallback for everything else. Reject C for this round because it changes match, not just load.
2. State the eligibility limit already used: ground symbols of 1 to 63 bytes and `i64` integers, lists within the existing arity and depth caps. Decimals, strings, variables, `cons`, and dynamic rules stay on the chunked Prolog path.
3. State the known non-goal: `(cons ...)` still prints differently on the VM and on MORK-WAM. Do not "fix" that inside the loader.
4. Point implementation and the speed table at ticket 17. Do not start a second prototype.
5. Set this ticket to `resolved` only after the Answer is in the file. Leave 17 open for integration and the multiple-answer test.

### Done when

A reader can see why bulk host install is the chosen seam and which forms still use Prolog.
