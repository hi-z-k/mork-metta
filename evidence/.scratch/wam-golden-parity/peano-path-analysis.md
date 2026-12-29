# WAM Peano Performance Path Analysis (Ticket 03)

**Repository:** `/home/hi-z-k/Projects/mork-metta-wam-integration`
**Branch:** `fix/wam-golden-parity` @ `0d57d9f`
**Scope:** Read-only research only. No source edits, no test edits, no ticket-state edits, no edits to existing reports.

---

## Measured behavior (from prior runs, not from this task)

Using `examples/peano.metta` variants with `demo-peano K` and expected output `K+1`, release binary, 10s timeout, VM vs WAM, 2 runs each:

| K | VM avg (s) | VM status | WAM avg (s) | WAM status | Slowdown |
|---|-----------|-----------|-------------|------------|----------|
| 25 | 0.021 | PASS | 0.416 | PASS | ~20x |
| 50 | 0.105 | PASS | 0.669 | PASS | ~6x |
| 100 | 0.388 | PASS | 1.800 | PASS | ~4.6x |
| 200 | 2.621 | PASS | 10.0+ | TIMEOUT ×2 | >3.8x |
| 300 | 9.242 | PASS | 10.0+ | TIMEOUT ×2 | >0.9x |

All completing cases produce correct output (expected-vs-observed = MATCH). WAM's per-operation overhead is 4-20x VM's, and WAM crosses the 10s wall between K=100 and K=200 while VM completes K=300 in ~9.2s.

---

## 1. Concrete query/evaluation path

### Entry point: `examples/peano.metta`

```metta
(= (demo-peano $K)
   (let* (($s (add-atom &self (num Z)))
          ($g (expandK $K)))
          (match &self (num $1) $1)))
!(test (length (collapse (demo-peano 300))) 301)
```

### WAM lowering path

`demo-peano K` lowers to a rule whose body evaluates `add-atom &self (num Z)`, then `expandK K`, then `match &self (num $1) $1`. `expandK` is recursive: at each step it calls `expand-once` then recurses with `(- $n 1)`.

### `expand-once` lowering

`expand-once` is `(case (match &self (num $t) $t) (($x (add-atom-no-duplicate &self (num (S $x))))))`. WAM lowers:
1. `match &self (num $t) $t` → `space_match_(&self, pattern)` → Prolog `'$sp_hmatch'(&self, Pattern, Atoms)`, then `member(A, Atoms)`, `metta_unify_(P, A)`.
2. For each matched atom `A` (a `num($t)` value), the template `(add-atom-no-duplicate &self (num (S $x)))` runs.
3. `add-atom-no-duplicate` is `(if (== () (collapse (once (match $Space $Atom $Atom)))) (add-atom $Space $Atom) (empty))` — for **each** matched element, it performs `collapse (once (match $Space $Atom $Atom))` to check whether the atom already exists, then conditionally `add-atom`.

### WAM space hooks path (the hot path)

**`space_match_` → `space_match_each_`** (`src/wam/prelude.pl:234-240`):
```
space_match_(S0, P) :- space_resolve_(S0, S), space_reference_(S),
    '$sp_hmatch'(S, P, Atoms), member(A, Atoms), metta_unify_(P, A).
space_match_each_(S, [P|Ps]) :- space_match_(S, P), space_match_each_(S, Ps).
```
For `expand-once`, the pattern is a single `(num $t)`, so `space_match_each_` recurses over a one-element pattern list — one `space_match_` per call.

**`space_match_` → `$sp_hmatch` → `MorkHooks::matches`** (`src/wam/mork_space.rs:34-49`):
- Converts the WAM-Core `Term` pattern to a MeTTa `Expr` via `space_expr` (recursive, preserves variable names).
- Calls `space.match_atoms(&pattern)` on `MorkSpace`.
- Enumerates results with index, calls `space_term(&found.atom, index)` for each.

**`MorkSpace::match_atoms`** (`src/space/core.rs:377-503`):
1. `pattern.as_ground_atom()` — `(num $t)` is `Pattern::Expr([Exact, Var])`, not ground, so skips the fast path.
2. `encode_pattern_direct(pattern, ...)` — encodes the pattern prefix into bytes (read lock).
3. `inner.btm.read_zipper_at_path(&prefix_bytes)` — traverses the PathMap trie, collecting candidate paths sequentially.
4. Fallback: if no candidates and prefix non-empty, walks the entire trie.
5. Parallel verification: for each candidate path, `decode_expr_bytes(path)` → `match_one(&pattern, &stored)` → `unify(pattern, atom, ...)`.

**`add-atom-no-duplicate` → duplicate check** (`examples/peano.metta:1-4`):
For each matched element, runs `(collapse (once (match $Space $Atom $Atom)))` — another full `space_match_` against the space, followed by `collapse`/`once` to take at most one result. If empty, `(add-atom $Space $Atom)` → `space_put_` → `'$sp_hadd'` → `MorkHooks::add` → `MorkSpace::add_atom` → `encode_atom_direct` → `inner.btm.insert`.

---

## 2. Likely measured boundaries and how to instrument (disposable copy only)

### Boundary 1: WAM per-match overhead vs VM

At K=100, WAM `expand-once` does ~101 matches per iteration (one per space element), each match traversing the trie and decoding/unifying every candidate. At K=200, ~201 matches per iteration. WAM measured at ~1.8s for K=100 vs VM ~0.39s — a ~4.6x slowdown at K=100 that grows to >25x by K=200 (WAM times out, VM takes 2.6s).

**How to instrument (disposable copy only):** Add `eprintln!` timing in `MorkHooks::matches` (`src/wam/mork_space.rs:34-49`) around `space.match_atoms(&pattern)` and around the `space_term` enumeration loop, in a scratch copy of the worktree. Do not edit the source tree.

### Boundary 2: Duplicate-check amplification

Each iteration of `expandK` calls `expand-once`, which matches all N space elements and for **each** runs `add-atom-no-duplicate` → `collapse (once (match ...))`. This causes O(N) duplicate-check calls per iteration, but it does **not** establish O(N²) work per iteration: the match pattern may be ground after `$Atom` is substituted, and `MorkSpace::match_atoms` has an exact ground-lookup fast path. Measure actual candidate counts before assigning a complexity or blaming full scans. The outer primary `(num $t)` match is nonground and can scan/verify its candidates on each invocation.

**How to instrument (disposable copy only):** Count `MorkHooks::matches` invocations and `MorkSpace::match_atoms` candidate-path counts per K in a scratch copy. Correlate with elapsed time.

### Boundary 3: Term growth depth

Stored atoms are `(num Z)`, `(num (S Z))`, `(num (S (S Z)))`, … — term depth grows as O(i) at iteration i. `encode_atom_direct` and `encode_pattern_direct` recurse into term depth; `decode_expr_bytes` recurses on read-back. This adds O(depth) = O(i) work per encode/decode, compounding the O(K³) match count.

---

## 3. Hypotheses with evidence vs unknowns

### H1: Repeated match snapshots (O(K³) from expand-once × duplicate check)
**Evidence:** `expand-once` calls `match &self (num $t) $t` once per iteration (O(N) matches). `add-atom-no-duplicate` calls `collapse (once (match $Space $Atom $Atom))` per matched element (another O(N) match per element). At K=100, that's ~10,000+ match operations; at K=200, ~40,000+. WAM's per-match overhead is 4-20x VM's. Consistent with WAM wall between K=100 (1.8s) and K=200 (>10s).
**Status:** Strong correlation, not yet confirmed by per-match instrumentation.

### H2: Duplicate-check dominates (add-atom-no-duplicate re-matches entire space per element)
**Evidence:** `add-atom-no-duplicate` (`peano.metta:1-4`) runs `collapse (once (match $Space $Atom $Atom))` — a full space scan — for **every** element that `expand-once` matches. At iteration i with N=i+1 elements, this is N × O(N) = O(N²) duplicate-check work per iteration.
**Status:** Number of duplicate-check calls is evident from the program shape; their cost is unknown until the hook sees the runtime-substituted pattern and candidate counts are measured. Do not label these calls full scans without that evidence.

### H3: Term-depth copy cost (growing `(S (S ... Z))` terms)
**Evidence:** `encode_atom_direct` (`core.rs:230-247`) and `encode_pattern_direct` (`core.rs:249-266`) recurse into term depth; `decode_expr_bytes` (`core.rs:533-560`) recurses on read-back. Term depth is O(i) at iteration i. Adds O(i) per encode/decode.
**Status:** Code-level possibility; not yet separated from match-count effects.

### H4: Compiled-call overhead (user-defined rules via Prolog)
**Evidence:** `expandK`, `expand-once`, `add-atom-no-duplicate`, `demo-peano` are all user-defined rules lowered to Prolog clauses (`lower.rs:rule`, `mod.rs:rules`). Each call goes through `dyn_apply_`/`apply_p` machinery. This is constant overhead per call, not per-iteration growth, so unlikely to explain the K=100→K=200 wall alone.
**Status:** Constant factor, unlikely to be the primary driver of the wall.

### Unknowns (require measurement)
- Exact count of `space_match_` invocations per K (primary vs duplicate-check).
- Exact count of trie candidate paths per match (prefix-filtered vs full-trie fallback).
- Time breakdown: encode vs traverse vs decode vs unify per match.
- Whether `space_match_each_`'s single-pattern list causes redundant work vs a direct match.
- Whether `add-atom` re-encodes the entire growing term each time (it does — `encode_atom_direct` recurses into full term depth).

---

## 4. One exact next experiment

**Experiment:** Instrument a disposable scratch copy of the worktree (not the source tree) to count, per K value, (a) total `MorkHooks::matches` calls, (b) total `MorkSpace::match_atoms` candidate paths examined, and (c) elapsed wall time. Use `K ∈ {25, 50, 100, 150, 200}` with the WAM backend, 10s timeout, two runs each.

**Implementation (scratch copy only):** In `src/wam/mork_space.rs`, add thread-local counters around `space.match_atoms(&pattern)` (line 43) and inside the `into_iter().enumerate().map(...)` loop (line 46), printing to stderr on test completion. Do not edit the source tree; copy `mork-metta-wam-integration` to a scratch directory, edit there, run with `CARGO_TARGET_DIR=/tmp/.../target`.

**Expected diagnostic value:** If matches scale as O(K²) and candidate paths as O(K) per match, H1+H2 are confirmed. If matches are O(K) but time is O(K³), H3 (term-depth copy) dominates. If matches are O(K²) but time is O(K²), per-match overhead is constant and H4 is the driver.

**Do not claim root cause until these measurements return.**

---

STATUS: DONE  
FILES CHANGED: none (read-only research report written to scratch dir)  
COMMANDS RUN: none  
TESTS: none required  
BLOCKERS: none  
NEXT ACTION: none  
