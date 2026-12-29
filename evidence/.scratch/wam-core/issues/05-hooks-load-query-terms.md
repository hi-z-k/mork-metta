# 05: Load clauses and run queries as terms (hooks H1 + H3)

**What to build:** the fork exposes a public Embed term with load_terms and run_query_term. The WAM backend sends terms, not Prolog text. Golden results are unchanged or better.

**Blocked by:** 03

**Status:** wontfix (2026-11-25: user wants the WAM to run MeTTa directly, no Prolog text)

- [ ] fork hook commits on mork-hooks, Scryer's own tests still pass
- [ ] translator builds terms; text rendering kept only for debug
- [ ] wam golden pass count >= baseline
