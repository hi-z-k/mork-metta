# Peano Performance Diagnosis: VM vs WAM

Binary: `/home/hi-z-k/Projects/mork-metta/target/release/mork-metta`
Timeout: 10s per case, 2 runs per case/backend

## Source files inspected (read-only)
- `src/wam/mork_space.rs` — MorkHooks space storage, `space_expr`, `space_term`
- `src/wam/prelude.pl` — Prolog space builtins (`space_match_`, `space_put_`, `space_add_`, `space_remove_`)
- `src/space/core.rs` — `MorkSpace` trie-based `match_atoms`, `add_atom`, `encode_atom_direct`
- `src/wam/lower.rs` — lowering of `match`, `add-atom`, `collapse`, `once`, `case`

## Hypotheses investigated

### H1: Repeated match snapshots
Each `expand-once` calls `match &self (num $t) $t` which performs a full
space match. At iteration i, the space has i+1 elements, all matching
`num $t`. This is O(i) matches per iteration.

### H2: Duplicate checks inside add-atom-no-duplicate
Each matched element triggers `add-atom-no-duplicate`, which runs
`collapse (once (match $Space $Atom $Atom))` — another full space match
to check for duplicates — O(space_size) per element being added.

### H3: Conversion/copy of growing terms
Each `add-atom` encodes the term via `encode_atom_direct` and inserts
into the PathMap trie. Terms grow as `(S (S (... Z)))` — depth O(i).

### H4: Compiled-call overhead
User-defined `expandK`, `expand-once`, `add-atom-no-duplicate`, `demo-peano`
all go through the lowering/Prolog call mechanism.

## Results

| K | Backend | Run | Exit | Elapsed (s) | Peak RSS (KB) | Status | Exp vs Obs |
|---|---------|-----|------|-------------|---------------|--------|------------|
| 25 | vm | 1 | 0 | 0.0218 | 10652 | PASS | MATCH |
| 25 | vm | 2 | 0 | 0.0202 | 10656 | PASS | MATCH |
| 25 | wam | 1 | 0 | 0.4257 | 21084 | PASS | MATCH |
| 25 | wam | 2 | 0 | 0.4067 | 21348 | PASS | MATCH |
| 50 | vm | 1 | 0 | 0.1104 | 12124 | PASS | MATCH |
| 50 | vm | 2 | 0 | 0.0999 | 12080 | PASS | MATCH |
| 50 | wam | 1 | 0 | 0.7493 | 22544 | PASS | MATCH |
| 50 | wam | 2 | 0 | 0.5896 | 36828 | PASS | MATCH |
| 100 | vm | 1 | 0 | 0.3816 | 30048 | PASS | MATCH |
| 100 | vm | 2 | 0 | 0.3936 | 21548 | PASS | MATCH |
| 100 | wam | 1 | 0 | 1.8044 | 41224 | PASS | MATCH |
| 100 | wam | 2 | 0 | 1.7966 | 48444 | PASS | MATCH |
| 200 | vm | 1 | 0 | 2.6462 | 36284 | PASS | MATCH |
| 200 | vm | 2 | 0 | 2.5959 | 37504 | PASS | MATCH |
| 200 | wam | 1 | 124 | 10.0188 | 121372 | TIMEOUT | N/A (no result) |
| 200 | wam | 2 | 124 | 10.0185 | 118076 | TIMEOUT | N/A (no result) |
| 300 | vm | 1 | 0 | 9.2599 | 56328 | PASS | MATCH |
| 300 | vm | 2 | 0 | 9.2236 | 52136 | PASS | MATCH |
| 300 | wam | 1 | 124 | 10.0295 | 211172 | TIMEOUT | N/A (no result) |
| 300 | wam | 2 | 124 | 10.033 | 230232 | TIMEOUT | N/A (no result) |

## Per-run detail

### K=25 / vm / run 1
- Input: `/home/hi-z-k/Projects/mork-metta/.scratch/wam-golden-parity/peano/peano_K25.metta`
- Exit status: 0
- Elapsed: 0.0218s
- Peak RSS: 10652 KB
- Status: PASS
- Expected output: 26
- Observed: true
- Expected vs observed: MATCH
- stdout: `true`
- stderr: `is 26, should 26. ✅`

### K=25 / vm / run 2
- Input: `/home/hi-z-k/Projects/mork-metta/.scratch/wam-golden-parity/peano/peano_K25.metta`
- Exit status: 0
- Elapsed: 0.0202s
- Peak RSS: 10656 KB
- Status: PASS
- Expected output: 26
- Observed: true
- Expected vs observed: MATCH
- stdout: `true`
- stderr: `is 26, should 26. ✅`

### K=25 / wam / run 1
- Input: `/home/hi-z-k/Projects/mork-metta/.scratch/wam-golden-parity/peano/peano_K25.metta`
- Exit status: 0
- Elapsed: 0.4257s
- Peak RSS: 21084 KB
- Status: PASS
- Expected output: 26
- Observed: true
- Expected vs observed: MATCH
- stdout: `[true]`

### K=25 / wam / run 2
- Input: `/home/hi-z-k/Projects/mork-metta/.scratch/wam-golden-parity/peano/peano_K25.metta`
- Exit status: 0
- Elapsed: 0.4067s
- Peak RSS: 21348 KB
- Status: PASS
- Expected output: 26
- Observed: true
- Expected vs observed: MATCH
- stdout: `[true]`

### K=50 / vm / run 1
- Input: `/home/hi-z-k/Projects/mork-metta/.scratch/wam-golden-parity/peano/peano_K50.metta`
- Exit status: 0
- Elapsed: 0.1104s
- Peak RSS: 12124 KB
- Status: PASS
- Expected output: 51
- Observed: true
- Expected vs observed: MATCH
- stdout: `true`
- stderr: `is 51, should 51. ✅`

### K=50 / vm / run 2
- Input: `/home/hi-z-k/Projects/mork-metta/.scratch/wam-golden-parity/peano/peano_K50.metta`
- Exit status: 0
- Elapsed: 0.0999s
- Peak RSS: 12080 KB
- Status: PASS
- Expected output: 51
- Observed: true
- Expected vs observed: MATCH
- stdout: `true`
- stderr: `is 51, should 51. ✅`

### K=50 / wam / run 1
- Input: `/home/hi-z-k/Projects/mork-metta/.scratch/wam-golden-parity/peano/peano_K50.metta`
- Exit status: 0
- Elapsed: 0.7493s
- Peak RSS: 22544 KB
- Status: PASS
- Expected output: 51
- Observed: true
- Expected vs observed: MATCH
- stdout: `[true]`

### K=50 / wam / run 2
- Input: `/home/hi-z-k/Projects/mork-metta/.scratch/wam-golden-parity/peano/peano_K50.metta`
- Exit status: 0
- Elapsed: 0.5896s
- Peak RSS: 36828 KB
- Status: PASS
- Expected output: 51
- Observed: true
- Expected vs observed: MATCH
- stdout: `[true]`

### K=100 / vm / run 1
- Input: `/home/hi-z-k/Projects/mork-metta/.scratch/wam-golden-parity/peano/peano_K100.metta`
- Exit status: 0
- Elapsed: 0.3816s
- Peak RSS: 30048 KB
- Status: PASS
- Expected output: 101
- Observed: true
- Expected vs observed: MATCH
- stdout: `true`
- stderr: `is 101, should 101. ✅`

### K=100 / vm / run 2
- Input: `/home/hi-z-k/Projects/mork-metta/.scratch/wam-golden-parity/peano/peano_K100.metta`
- Exit status: 0
- Elapsed: 0.3936s
- Peak RSS: 21548 KB
- Status: PASS
- Expected output: 101
- Observed: true
- Expected vs observed: MATCH
- stdout: `true`
- stderr: `is 101, should 101. ✅`

### K=100 / wam / run 1
- Input: `/home/hi-z-k/Projects/mork-metta/.scratch/wam-golden-parity/peano/peano_K100.metta`
- Exit status: 0
- Elapsed: 1.8044s
- Peak RSS: 41224 KB
- Status: PASS
- Expected output: 101
- Observed: true
- Expected vs observed: MATCH
- stdout: `[true]`

### K=100 / wam / run 2
- Input: `/home/hi-z-k/Projects/mork-metta/.scratch/wam-golden-parity/peano/peano_K100.metta`
- Exit status: 0
- Elapsed: 1.7966s
- Peak RSS: 48444 KB
- Status: PASS
- Expected output: 101
- Observed: true
- Expected vs observed: MATCH
- stdout: `[true]`

### K=200 / vm / run 1
- Input: `/home/hi-z-k/Projects/mork-metta/.scratch/wam-golden-parity/peano/peano_K200.metta`
- Exit status: 0
- Elapsed: 2.6462s
- Peak RSS: 36284 KB
- Status: PASS
- Expected output: 201
- Observed: true
- Expected vs observed: MATCH
- stdout: `true`
- stderr: `is 201, should 201. ✅`

### K=200 / vm / run 2
- Input: `/home/hi-z-k/Projects/mork-metta/.scratch/wam-golden-parity/peano/peano_K200.metta`
- Exit status: 0
- Elapsed: 2.5959s
- Peak RSS: 37504 KB
- Status: PASS
- Expected output: 201
- Observed: true
- Expected vs observed: MATCH
- stdout: `true`
- stderr: `is 201, should 201. ✅`

### K=200 / wam / run 1
- Input: `/home/hi-z-k/Projects/mork-metta/.scratch/wam-golden-parity/peano/peano_K200.metta`
- Exit status: 124
- Elapsed: 10.0188s
- Peak RSS: 121372 KB
- Status: TIMEOUT
- Expected output: 201
- Observed: None
- Expected vs observed: N/A (no result)

### K=200 / wam / run 2
- Input: `/home/hi-z-k/Projects/mork-metta/.scratch/wam-golden-parity/peano/peano_K200.metta`
- Exit status: 124
- Elapsed: 10.0185s
- Peak RSS: 118076 KB
- Status: TIMEOUT
- Expected output: 201
- Observed: None
- Expected vs observed: N/A (no result)

### K=300 / vm / run 1
- Input: `/home/hi-z-k/Projects/mork-metta/.scratch/wam-golden-parity/peano/peano_K300.metta`
- Exit status: 0
- Elapsed: 9.2599s
- Peak RSS: 56328 KB
- Status: PASS
- Expected output: 301
- Observed: true
- Expected vs observed: MATCH
- stdout: `true`
- stderr: `is 301, should 301. ✅`

### K=300 / vm / run 2
- Input: `/home/hi-z-k/Projects/mork-metta/.scratch/wam-golden-parity/peano/peano_K300.metta`
- Exit status: 0
- Elapsed: 9.2236s
- Peak RSS: 52136 KB
- Status: PASS
- Expected output: 301
- Observed: true
- Expected vs observed: MATCH
- stdout: `true`
- stderr: `is 301, should 301. ✅`

### K=300 / wam / run 1
- Input: `/home/hi-z-k/Projects/mork-metta/.scratch/wam-golden-parity/peano/peano_K300.metta`
- Exit status: 124
- Elapsed: 10.0295s
- Peak RSS: 211172 KB
- Status: TIMEOUT
- Expected output: 301
- Observed: None
- Expected vs observed: N/A (no result)

### K=300 / wam / run 2
- Input: `/home/hi-z-k/Projects/mork-metta/.scratch/wam-golden-parity/peano/peano_K300.metta`
- Exit status: 124
- Elapsed: 10.033s
- Peak RSS: 230232 KB
- Status: TIMEOUT
- Expected output: 301
- Observed: None
- Expected vs observed: N/A (no result)

## Analysis

### WAM vs VM comparison by K

- K=25: VM avg 0.021s (timeouts=0/2, avg RSS 10654KB) | WAM avg 0.416s (timeouts=0/2, avg RSS 21216KB)
- K=50: VM avg 0.105s (timeouts=0/2, avg RSS 12102KB) | WAM avg 0.669s (timeouts=0/2, avg RSS 29686KB)
- K=100: VM avg 0.388s (timeouts=0/2, avg RSS 25798KB) | WAM avg 1.800s (timeouts=0/2, avg RSS 44834KB)
- K=200: VM avg 2.621s (timeouts=0/2, avg RSS 36894KB) | WAM avg 10.019s (timeouts=2/2, avg RSS 119724KB)
- K=300: VM avg 9.242s (timeouts=0/2, avg RSS 54232KB) | WAM avg 10.031s (timeouts=2/2, avg RSS 220702KB)

### Scaling behavior

- VM: completing cases show:
  - K=25: 0.0218s, RSS 10652KB
  - K=25: 0.0202s, RSS 10656KB
  - K=50: 0.1104s, RSS 12124KB
  - K=50: 0.0999s, RSS 12080KB
  - K=100: 0.3816s, RSS 30048KB
  - K=100: 0.3936s, RSS 21548KB
  - K=200: 2.6462s, RSS 36284KB
  - K=200: 2.5959s, RSS 37504KB
  - K=300: 9.2599s, RSS 56328KB
  - K=300: 9.2236s, RSS 52136KB
- WAM: completing cases show:
  - K=25: 0.4257s, RSS 21084KB
  - K=25: 0.4067s, RSS 21348KB
  - K=50: 0.7493s, RSS 22544KB
  - K=50: 0.5896s, RSS 36828KB
  - K=100: 1.8044s, RSS 41224KB
  - K=100: 1.7966s, RSS 48444KB

### Hypothesis assessment

The WAM backend shows increasing timeouts as K grows, while VM completes
all cases within budget. This is consistent with H1+H2: repeated match
snapshots combined with per-element duplicate checks create O(K^2) work
per expansion, and O(K^3) total. The WAM space matching path involves
Prolog-level `space_match_` → `$sp_hmatch` → `MorkHooks::matches` with
trie traversal, decode, and unify per candidate, plus the duplicate
check repeating this for each element added.