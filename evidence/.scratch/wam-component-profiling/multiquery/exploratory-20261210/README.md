# Exploratory multi-answer run (10 Dec 2026)

This directory preserves the exploratory container job that was already queued
and running when the v2 harness work started. It was **not** modified while
executing; it had finished before any harness change was made.

Files (copied from `/tmp` with original bytes):

- `run_mq.py` — the ad-hoc exploratory runner (`sha256 c1e3c33c…` is the output,
  see below for exact file hashes).
- `mq_all.jsonl` — stdout of that run: seven semantic probes against
  `historical_wam`, `current_wam` and `vm`, with binary/input digests at the end.
- `hist_mq.json` — earlier historical-WAM-only probe output.

Hashes:

```
d84881a59cae167c05e410e919894144b137c31084ebd5c9234ce14e6b7c46de  run_mq.py
c1e3c33cd0023b3a4a86e817b277f8bc0fc8d38ffeabd9d30eae0f2f42c7f59d  mq_all.jsonl
42282ae14daf31b4c2f3f7eda779fe7351c1f93a3574b6b2e37bf7b4bca8026b  hist_mq.json
```

Key exploratory observation (kept as-is, not a verdict):

- `historical_wam` preserved duplicates and order on the `collapse (match …)`
  probe: `[(a b b c)]`.
- `current_wam` returned `[(a b c)]` and `[a, b, c]` on that probe: the duplicate
  `b` and the order were not preserved.
- `vm` returned `(a c b)` and only the first answer `a` on the bare
  multi-answer probe, matching its documented single/first-answer CLI limit.

The exploratory runner had no timeout/non-UTF-8/rusage records and did not
enforce an oracle, so it is retained only as prior evidence. The fixed,
versioned harness is `../run_v2.py`; its outputs go to `../artifacts-v2/`.
