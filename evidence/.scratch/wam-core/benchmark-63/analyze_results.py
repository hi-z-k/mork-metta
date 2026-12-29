#!/usr/bin/env python3
"""Reproducible statistical analysis for Ticket 63/64/67 VM vs WAM benchmarks.

Reads a frozen manifest (`manifest.json`) and completed runner results
(`results.jsonl`, optional `run_metadata.json`), strictly separates 10s primary
and 120s diagnostic caps, excludes warmup invocations (`pair == 0` /
`is_warmup == True`), computes paired runtime ratios strictly over paired
correct complete (`PASS`) measurements, performs block-resampled paired
bootstrapping with a reproducible seed, evaluates against the protocol's
practical equivalence band, and writes descriptive JSON (`analysis.json`) and
Markdown (`ANALYSIS.md`) to a user-provided new output directory.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import random
import statistics
import sys
import tempfile
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

DEFAULT_BOOTSTRAP_SEED = 20261263
DEFAULT_BOOTSTRAP_RESAMPLES = 10000
DEFAULT_PRACTICAL_MARGIN_PCT = 5.0
MIN_CONFIRMATORY_PAIRS = 10
MIN_CONFIRMATORY_BLOCKS = 5
SHORT_CASE_WALL_S = 0.1
INTERFERENCE_LOADAVG_THRESHOLD = 2.0
INTERFERENCE_INFLATION_FACTOR = 3.0
INTERFERENCE_CPU_RATIO_MAX = 0.5
INTERFERENCE_REPLACEMENT_UNSUPPORTED_REASON = (
    "No documented valid replacement block is available; this analyzer does not implement PROTOCOL.md 3.4 "
    "replacement-block substitution."
)
EXECUTION_ORDER_LIMITATION = (
    "Runner records lack per-sample timestamps or sequence IDs; execution order is inferred "
    "from input record sequence when available and cannot detect post-hoc file reordering or "
    "determine order for single-sided pairs."
)


def sha256_file(path: Path) -> str:
    """Compute SHA-256 hex digest of a file."""
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def derive_case_seed(base_seed: int, case_id: str, salt: str = "") -> int:
    """Derive a deterministic per-case integer seed independent of case ordering."""
    payload = f"{base_seed}:{case_id}:{salt}".encode("utf-8")
    digest = hashlib.sha256(payload).digest()
    return int.from_bytes(digest[:8], "big")


def percentile_linear(sorted_vals: list[float], p: float) -> float:
    """Compute Type-7 linear-interpolation percentile for p in [0, 100]."""
    if not sorted_vals:
        raise ValueError("Cannot compute percentile of empty sequence")
    if len(sorted_vals) == 1:
        return float(sorted_vals[0])
    pos = (p / 100.0) * (len(sorted_vals) - 1)
    lo = math.floor(pos)
    hi = math.ceil(pos)
    frac = pos - lo
    return float(sorted_vals[lo] * (1.0 - frac) + sorted_vals[hi] * frac)


def compute_distribution_stats(values: list[float]) -> dict[str, Any] | None:
    """Compute median, quartiles, IQR, MAD, min, max, mean, stdev, and CV%."""
    if not values:
        return None
    s = sorted(float(v) for v in values)
    n = len(s)
    med = percentile_linear(s, 50.0)
    q25 = percentile_linear(s, 25.0)
    q75 = percentile_linear(s, 75.0)
    iqr = q75 - q25
    abs_devs = sorted(abs(v - med) for v in s)
    mad = percentile_linear(abs_devs, 50.0)
    mean_v = statistics.fmean(s)
    stdev_v = statistics.stdev(s) if n >= 2 else 0.0
    cv_pct = (100.0 * stdev_v / mean_v) if (n >= 2 and mean_v > 0.0) else None
    return {
        "n": n,
        "median": round(med, 6),
        "q25": round(q25, 6),
        "q75": round(q75, 6),
        "iqr": round(iqr, 6),
        "mad": round(mad, 6),
        "min": round(s[0], 6),
        "max": round(s[-1], 6),
        "mean": round(mean_v, 6),
        "stdev": round(stdev_v, 6),
        "cv_pct": round(cv_pct, 3) if cv_pct is not None else None,
    }


def _is_valid_positive_finite(val: Any) -> bool:
    """Return True if val is a finite real number > 0.0 (excluding bool)."""
    return not isinstance(val, bool) and isinstance(val, (int, float)) and math.isfinite(val) and float(val) > 0.0


def _is_valid_nonnegative_finite(val: Any) -> bool:
    """Return True if val is a finite real number >= 0.0 (excluding bool)."""
    return not isinstance(val, bool) and isinstance(val, (int, float)) and math.isfinite(val) and float(val) >= 0.0


def _median_fast(vals: list[float]) -> float:
    """Fast median for non-empty list of floats."""
    s = sorted(vals)
    n = len(s)
    mid = n // 2
    if n % 2 == 1:
        return s[mid]
    return 0.5 * (s[mid - 1] + s[mid])


def block_bootstrap_median_ci(
    paired_blocks: list[list[float]],
    *,
    seed: int,
    resamples: int,
    expected_n_blocks: int | None = None,
    absent_block_ids: list[int] | None = None,
) -> dict[str, Any]:
    """Run deterministic paired-block bootstrap on median paired VM/WAM ratio.

    Each block in `paired_blocks` corresponds to an independent balanced 2-pair
    block `(pair - 1) // 2` from the schedule. Resampling whole blocks preserves
    block-level order balance and within-block temporal correlation.
    """
    n_blocks = len(paired_blocks)
    exp_blocks = expected_n_blocks if expected_n_blocks is not None else n_blocks
    abs_ids = sorted(set(absent_block_ids)) if absent_block_ids is not None else []
    block_sizes = [len(blk) for blk in paired_blocks]
    complete_2pair_blocks = sum(1 for sz in block_sizes if sz == 2)
    incomplete_blocks = sum(1 for sz in block_sizes if sz != 2)
    has_incomplete_blocks = incomplete_blocks > 0
    has_absent_blocks = len(abs_ids) > 0
    all_ratios = [r for blk in paired_blocks for r in blk]
    n_pairs = len(all_ratios)
    if n_pairs < 2 or n_blocks < 2:
        return {
            "computable": False,
            "reason": "fewer than 2 valid paired blocks or pairs",
            "n_pairs": n_pairs,
            "n_blocks": n_blocks,
            "expected_n_blocks": exp_blocks,
            "absent_blocks": len(abs_ids),
            "absent_block_ids": abs_ids,
            "has_absent_blocks": has_absent_blocks,
            "block_sizes": block_sizes,
            "complete_2pair_blocks": complete_2pair_blocks,
            "incomplete_blocks": incomplete_blocks,
            "has_incomplete_blocks": has_incomplete_blocks,
            "resamples": resamples,
            "seed": seed,
            "ci95_low": None,
            "ci95_high": None,
            "bootstrap_median_of_medians": None,
        }

    rng = random.Random(seed)
    boot_medians: list[float] = []
    block_indices = range(n_blocks)
    for _ in range(resamples):
        chosen = rng.choices(block_indices, k=n_blocks)
        sample_vals: list[float] = []
        for idx in chosen:
            sample_vals.extend(paired_blocks[idx])
        boot_medians.append(_median_fast(sample_vals))

    boot_medians.sort()
    ci_low = percentile_linear(boot_medians, 2.5)
    ci_high = percentile_linear(boot_medians, 97.5)
    boot_med = percentile_linear(boot_medians, 50.0)
    return {
        "computable": True,
        "reason": None,
        "n_pairs": n_pairs,
        "n_blocks": n_blocks,
        "expected_n_blocks": exp_blocks,
        "absent_blocks": len(abs_ids),
        "absent_block_ids": abs_ids,
        "has_absent_blocks": has_absent_blocks,
        "block_sizes": block_sizes,
        "complete_2pair_blocks": complete_2pair_blocks,
        "incomplete_blocks": incomplete_blocks,
        "has_incomplete_blocks": has_incomplete_blocks,
        "resamples": resamples,
        "seed": seed,
        "ci95_low": round(ci_low, 6),
        "ci95_high": round(ci_high, 6),
        "bootstrap_median_of_medians": round(boot_med, 6),
    }


def is_warmup_record(rec: dict[str, Any]) -> bool:
    """Return True if a sample record is a warmup invocation to exclude from estimates."""
    if rec.get("is_warmup") is True:
        return True
    if rec.get("sample_kind") in ("warmup", "session_warmup"):
        return True
    pair = rec.get("pair")
    if isinstance(pair, int) and pair == 0:
        return True
    return False


def detect_interference(
    measured_records: list[dict[str, Any]],
) -> dict[tuple[str, int, str], list[str]]:
    """Flag measured samples suspected of machine interference per PROTOCOL.md 3.4.

    Criteria:
    1. `loadavg_1m_pre >= 2.0`
    2. Single-sample wall inflation > 3x the non-high-load PASS median for that
       `(case_id, backend)` combined with `cpu_s / wall_s < 0.5`.
    """
    reasons_by_key: dict[tuple[str, int, str], list[str]] = {}
    clean_walls: dict[tuple[str, str], list[float]] = defaultdict(list)

    for rec in measured_records:
        key = (str(rec["case_id"]), int(rec["pair"]), str(rec["backend"]))
        load1 = rec.get("loadavg_1m_pre")
        reasons: list[str] = []
        if _is_valid_nonnegative_finite(load1) and float(load1) >= INTERFERENCE_LOADAVG_THRESHOLD:
            reasons.append(f"loadavg_1m_pre={float(load1):.2f}>={INTERFERENCE_LOADAVG_THRESHOLD}")
        if reasons:
            reasons_by_key[key] = reasons
        elif rec.get("verdict") == "PASS" and rec.get("ok") is True and rec.get("timed_out") is not True:
            wall_s = rec.get("wall_s")
            if _is_valid_positive_finite(wall_s):
                clean_walls[(str(rec["case_id"]), str(rec["backend"]))].append(float(wall_s))

    baseline_med: dict[tuple[str, str], float] = {
        k: _median_fast(v) for k, v in clean_walls.items() if len(v) >= 3
    }

    for rec in measured_records:
        if rec.get("verdict") != "PASS" or rec.get("ok") is not True or rec.get("timed_out") is True:
            continue
        wall_s = rec.get("wall_s")
        cpu_s = rec.get("cpu_s")
        if not (_is_valid_positive_finite(wall_s) and _is_valid_nonnegative_finite(cpu_s)):
            continue
        cb_key = (str(rec["case_id"]), str(rec["backend"]))
        med = baseline_med.get(cb_key)
        if med is None or med <= 0.0:
            continue
        if wall_s > INTERFERENCE_INFLATION_FACTOR * med and (cpu_s / wall_s) < INTERFERENCE_CPU_RATIO_MAX:
            key = (str(rec["case_id"]), int(rec["pair"]), str(rec["backend"]))
            reasons = reasons_by_key.setdefault(key, [])
            reasons.append(
                f"wall_inflation={wall_s / med:.2f}x_with_cpu_ratio={cpu_s / wall_s:.2f}"
            )

    return reasons_by_key


def _build_interference_gate(
    *,
    flagged_pairs: list[int],
    expected_pairs: int,
    replacement_blocks_supported: bool = False,
) -> dict[str, Any]:
    """Summarize whether interference flags block confirmatory cell-level labels.

    PROTOCOL.md 3.4 requires a fresh balanced replacement block when interference
    invalidates a block. This analyzer does not implement or infer replacement
    blocks, so a flagged cell has no documented valid replacement support and its
    estimates remain provisional/descriptive rather than confirmatory.
    """
    pairs = sorted({int(p) for p in flagged_pairs})
    expected_blocks = (expected_pairs + 1) // 2 if expected_pairs > 0 else 0
    flagged_blocks = sorted({(p - 1) // 2 for p in pairs})
    missing_replacement = bool(pairs) and not replacement_blocks_supported
    return {
        "flagged_pairs": pairs,
        "flagged_pair_count": len(pairs),
        "flagged_block_ids": flagged_blocks,
        "flagged_block_count": len(flagged_blocks),
        "expected_pairs": expected_pairs,
        "expected_block_count": expected_blocks,
        "replacement_blocks_supported": replacement_blocks_supported,
        "replacement_support_reason": (
            INTERFERENCE_REPLACEMENT_UNSUPPORTED_REASON
            if missing_replacement
            else (None if not pairs else "Documented valid replacement blocks are available.")
        ),
        "missing_replacement_support": missing_replacement,
        "confirmatory_label_suppressed": missing_replacement,
        "estimates_qualification": "provisional_descriptive" if missing_replacement else "primary_estimate",
    }


def classify_margin(
    *,
    ci_low: float | None,
    ci_high: float | None,
    margin_low: float,
    margin_high: float,
    n_paired_correct: int,
    n_blocks: int,
) -> str:
    """Classify 95% CI of paired VM/WAM ratio relative to practical equivalence band."""
    if n_paired_correct == 0:
        return "incomparable"
    if ci_low is None or ci_high is None or n_paired_correct < 2 or n_blocks < 2:
        return "insufficient_data"
    if ci_high < margin_low:
        return "vm_faster"
    if ci_low > margin_high:
        return "wam_faster"
    if ci_low >= margin_low and ci_high <= margin_high:
        return "equivalent_within_margin"
    return "inconclusive_overlaps_margin"


def _summarize_backend_samples(
    *,
    case_id: str,
    backend: str,
    expected_pairs: int,
    records_by_pair: dict[int, dict[str, Any]],
    interference_reasons: dict[tuple[str, int, str], list[str]],
    exclude_interference: bool = False,
    extra_pairs: list[int] | None = None,
    invalid_cap_pairs: list[int] | None = None,
    selected_in_run: bool = True,
) -> dict[str, Any]:
    """Compute counts and correct-complete-only descriptive stats for one backend over declared pairs 1..expected_pairs."""
    pass_recs: list[dict[str, Any]] = []
    valid_wall_pass_recs: list[dict[str, Any]] = []
    fail_recs: list[dict[str, Any]] = []
    timeout_recs: list[dict[str, Any]] = []
    crash_recs: list[dict[str, Any]] = []
    other_recs: list[dict[str, Any]] = []
    flagged_pairs: list[int] = []
    excluded_interference_pairs: list[int] = []
    invalid_wall_pairs: list[int] = []

    expected_set = set(range(1, expected_pairs + 1))
    declared_records = {p: r for p, r in records_by_pair.items() if p in expected_set}
    undeclared_observed = sorted(p for p in records_by_pair if p not in expected_set)
    combined_extra = sorted(set(extra_pairs or []) | set(undeclared_observed))
    combined_invalid_cap = sorted(set(invalid_cap_pairs or []))
    invalid_cap_declared = set(combined_invalid_cap) & expected_set

    for pair_idx in sorted(declared_records):
        rec = declared_records[pair_idx]
        if (case_id, pair_idx, backend) in interference_reasons:
            flagged_pairs.append(pair_idx)
            if exclude_interference:
                excluded_interference_pairs.append(pair_idx)
                continue
        verdict = rec.get("verdict")
        ok = rec.get("ok") is True
        timed_out = rec.get("timed_out") is True
        if verdict == "PASS" and ok and not timed_out:
            pass_recs.append(rec)
            if _is_valid_positive_finite(rec.get("wall_s")):
                valid_wall_pass_recs.append(rec)
            else:
                invalid_wall_pairs.append(pair_idx)
        elif verdict == "TIMEOUT" or timed_out:
            timeout_recs.append(rec)
        elif verdict == "FAIL":
            fail_recs.append(rec)
        elif verdict == "CRASH":
            crash_recs.append(rec)
        else:
            other_recs.append(rec)

    observed_set = set(declared_records.keys())
    # Exclude intentionally unselected cases and invalid-cap exclusions from missing-pair counts.
    if selected_in_run:
        missing_pairs = sorted(expected_set - observed_set - invalid_cap_declared)
    else:
        missing_pairs = []

    measured_count = len(pass_recs) + len(fail_recs) + len(timeout_recs) + len(crash_recs) + len(other_recs)
    pass_count = len(pass_recs)
    valid_wall_pass_count = len(valid_wall_pass_recs)

    wall_vals = [float(r["wall_s"]) for r in valid_wall_pass_recs]
    cpu_vals = [float(r["cpu_s"]) for r in valid_wall_pass_recs if _is_valid_nonnegative_finite(r.get("cpu_s"))]
    user_vals = [float(r["user_s"]) for r in valid_wall_pass_recs if _is_valid_nonnegative_finite(r.get("user_s"))]
    sys_vals = [float(r["sys_s"]) for r in valid_wall_pass_recs if _is_valid_nonnegative_finite(r.get("sys_s"))]
    rss_vals = [float(r["rss_kib"]) for r in valid_wall_pass_recs if _is_valid_nonnegative_finite(r.get("rss_kib"))]

    non_pass_examples = [
        {
            "pair": int(r["pair"]),
            "verdict": r.get("verdict"),
            "exit_code": r.get("exit_code"),
            "timed_out": bool(r.get("timed_out")),
            "termination_signal": r.get("termination_signal"),
            "detail": str(r.get("detail", ""))[:200],
        }
        for r in (fail_recs + timeout_recs + crash_recs + other_recs)[:5]
    ]

    return {
        "expected_pairs": expected_pairs,
        "measured_count": measured_count,
        "pass_count": pass_count,
        "valid_wall_pass_count": valid_wall_pass_count,
        "invalid_wall_count": len(invalid_wall_pairs),
        "invalid_wall_pairs": invalid_wall_pairs,
        "fail_count": len(fail_recs),
        "timeout_count": len(timeout_recs),
        "crash_count": len(crash_recs),
        "other_verdict_count": len(other_recs),
        "missing_count": len(missing_pairs),
        "missing_pairs": missing_pairs,
        "extra_pair_count": len(combined_extra),
        "extra_pairs": combined_extra,
        "invalid_cap_count": len(combined_invalid_cap),
        "invalid_cap_pairs": combined_invalid_cap,
        "interference_flagged_count": len(flagged_pairs),
        "interference_flagged_pairs": flagged_pairs,
        "interference_excluded_pairs": excluded_interference_pairs,
        "pass_rate_of_attempted": round(pass_count / measured_count, 6) if measured_count > 0 else None,
        "pass_rate_of_expected": (round(pass_count / expected_pairs, 6) if expected_pairs > 0 else None) if selected_in_run else None,
        "correct_complete_stats": {
            "wall_s": compute_distribution_stats(wall_vals),
            "cpu_s": compute_distribution_stats(cpu_vals),
            "user_s": compute_distribution_stats(user_vals),
            "sys_s": compute_distribution_stats(sys_vals),
            "rss_kib": compute_distribution_stats(rss_vals),
        },
        "non_pass_examples": non_pass_examples,
    }


def _validate_case_schedule_and_blocks(
    *,
    case: dict[str, Any],
    expected_pairs: int,
    vm_by_pair: dict[int, dict[str, Any]],
    wam_by_pair: dict[int, dict[str, Any]],
    paired_pass_pairs: list[int],
    vm_first_paired: int,
    wam_first_paired: int,
    vm_seq_by_pair: dict[int, int] | None = None,
    wam_seq_by_pair: dict[int, int] | None = None,
    record_sequence_source: str | None = None,
    exclude_interference: bool = False,
) -> dict[str, Any]:
    """Validate manifest order_schedule block balance, order_mode alignment, and sequence-derived execution order."""
    errors: list[str] = []
    sched = case.get("order_schedule")
    manifest_block_balanced = False
    manifest_vm_first = 0
    manifest_wam_first = 0
    observed_matches_manifest = True
    seq_available = vm_seq_by_pair is not None and wam_seq_by_pair is not None
    seq_vm_first = 0
    seq_wam_first = 0
    seq_undetermined = 0
    seq_matches_order_mode = True
    seq_matches_manifest = True
    non_adjacent_pairs: list[int] = []

    if not isinstance(sched, list):
        errors.append("manifest case missing order_schedule list")
    else:
        if len(sched) != expected_pairs:
            errors.append(f"manifest order_schedule length ({len(sched)}) != expected pairs ({expected_pairs})")
        bad_entries = [idx + 1 for idx, m in enumerate(sched) if m not in ("vm-first", "wam-first")]
        if bad_entries:
            errors.append(f"manifest order_schedule has invalid entries at pair(s) {bad_entries}")
        manifest_vm_first = sum(1 for m in sched if m == "vm-first")
        manifest_wam_first = sum(1 for m in sched if m == "wam-first")

        n_full_blocks = min(len(sched), expected_pairs) // 2
        unbalanced_blocks: list[int] = []
        for blk_idx in range(n_full_blocks):
            pair_modes = {sched[2 * blk_idx], sched[2 * blk_idx + 1]}
            if pair_modes != {"vm-first", "wam-first"}:
                unbalanced_blocks.append(blk_idx)
        if unbalanced_blocks:
            errors.append(f"manifest order_schedule has unbalanced 2-pair block(s) {unbalanced_blocks}")
        elif not bad_entries and len(sched) == expected_pairs:
            manifest_block_balanced = True

        if len(sched) == expected_pairs and abs(manifest_vm_first - manifest_wam_first) > (expected_pairs % 2):
            errors.append(
                f"manifest order_schedule overall imbalanced (vm-first={manifest_vm_first}, wam-first={manifest_wam_first})"
            )

    expected_set = set(range(1, expected_pairs + 1))
    observed_pairs = sorted((set(vm_by_pair) | set(wam_by_pair)) & expected_set)
    for pair_idx in observed_pairs:
        vm_rec = vm_by_pair.get(pair_idx)
        wam_rec = wam_by_pair.get(pair_idx)
        vm_mode = vm_rec.get("order_mode") if vm_rec is not None else None
        wam_mode = wam_rec.get("order_mode") if wam_rec is not None else None
        for bname, mode in (("vm", vm_mode), ("wam", wam_mode)):
            if mode is not None and mode not in ("vm-first", "wam-first"):
                errors.append(f"pair {pair_idx} ({bname}) invalid order_mode={mode!r}")
                observed_matches_manifest = False
        if vm_rec is not None and wam_rec is not None and vm_mode != wam_mode:
            errors.append(f"pair {pair_idx} vm/wam order_mode mismatch ({vm_mode!r} vs {wam_mode!r})")
            observed_matches_manifest = False
        if isinstance(sched, list) and 1 <= pair_idx <= len(sched):
            expected_mode = sched[pair_idx - 1]
            if vm_rec is not None and vm_mode != expected_mode:
                errors.append(f"pair {pair_idx} (vm) order_mode={vm_mode!r} != manifest {expected_mode!r}")
                observed_matches_manifest = False
            if wam_rec is not None and wam_mode != expected_mode:
                errors.append(f"pair {pair_idx} (wam) order_mode={wam_mode!r} != manifest {expected_mode!r}")
                observed_matches_manifest = False

        vm_seq = vm_seq_by_pair.get(pair_idx) if vm_seq_by_pair is not None else None
        wam_seq = wam_seq_by_pair.get(pair_idx) if wam_seq_by_pair is not None else None
        if vm_seq is not None and wam_seq is not None and vm_seq != wam_seq:
            derived_mode = "vm-first" if vm_seq < wam_seq else "wam-first"
            if derived_mode == "vm-first":
                seq_vm_first += 1
            else:
                seq_wam_first += 1
            if abs(vm_seq - wam_seq) != 1:
                non_adjacent_pairs.append(pair_idx)
            if (vm_mode is not None and derived_mode != vm_mode) or (wam_mode is not None and derived_mode != wam_mode):
                errors.append(
                    f"pair {pair_idx} record sequence order ({derived_mode!r}) contradicts recorded order_mode "
                    f"(vm={vm_mode!r}, wam={wam_mode!r})"
                )
                seq_matches_order_mode = False
            if isinstance(sched, list) and 1 <= pair_idx <= len(sched):
                expected_mode = sched[pair_idx - 1]
                if derived_mode != expected_mode:
                    errors.append(
                        f"pair {pair_idx} record sequence order ({derived_mode!r}) != manifest {expected_mode!r}"
                    )
                    seq_matches_manifest = False
        else:
            seq_undetermined += 1

    if non_adjacent_pairs:
        errors.append(f"non-adjacent vm/wam record sequence at pair(s) {non_adjacent_pairs}")

    n_paired = len(paired_pass_pairs)
    allowed_imbalance = 0 if (expected_pairs % 2 == 0 and n_paired == expected_pairs) else 1
    paired_order_balanced = abs(vm_first_paired - wam_first_paired) <= allowed_imbalance
    if not exclude_interference and n_paired == expected_pairs and not paired_order_balanced:
        errors.append(
            f"complete paired set has unbalanced order_mode counts (vm-first={vm_first_paired}, wam-first={wam_first_paired})"
        )

    return {
        "valid": len(errors) == 0,
        "errors": errors,
        "manifest_vm_first": manifest_vm_first,
        "manifest_wam_first": manifest_wam_first,
        "manifest_block_balanced": manifest_block_balanced,
        "observed_matches_manifest": observed_matches_manifest,
        "paired_vm_first": vm_first_paired,
        "paired_wam_first": wam_first_paired,
        "paired_order_balanced": paired_order_balanced,
        "sequence_order_available": seq_available,
        "sequence_source": record_sequence_source,
        "sequence_vm_first": seq_vm_first,
        "sequence_wam_first": seq_wam_first,
        "sequence_undetermined": seq_undetermined,
        "sequence_matches_order_mode": seq_matches_order_mode,
        "sequence_matches_manifest": seq_matches_manifest,
        "non_adjacent_pairs": non_adjacent_pairs,
        "sequence_order_limitations": EXECUTION_ORDER_LIMITATION,
    }


def _build_caveats(
    *,
    cap_s: float,
    category: str,
    expected_pairs: int,
    n_paired: int,
    n_blocks: int,
    ci_info: dict[str, Any],
    vm_stats: dict[str, Any],
    wam_stats: dict[str, Any],
    unpaired_pairs: list[int],
    excluded_invalid_cap_pairs: list[int],
    invalid_wall_pairs: list[int],
    interference_pairs: list[int],
    interference_gate: dict[str, Any],
    sched_val: dict[str, Any],
    selected_in_run: bool,
    exclude_interference: bool,
) -> list[str]:
    """Collect explicit methodological, integrity, and small-sample caveats for a cell."""
    caveats: list[str] = []
    if exclude_interference:
        caveats.append(
            "Post-hoc descriptive sensitivity estimate with interference-flagged pairs excluded without replacement "
            "(protocol replacement blocks are unsupported); schedule completeness is altered and not confirmatory."
        )
    if not selected_in_run:
        caveats.append("Case was not included in run_metadata selected_case_ids.")
        if vm_stats["measured_count"] == 0 and wam_stats["measured_count"] == 0:
            return caveats
    if cap_s == 120 or category == "diagnostic_120s":
        caveats.append(
            f"120s diagnostic cap (N={expected_pairs}, {n_blocks} block(s)): exploratory only, kept separate from 10s matrix."
        )
    if n_paired == 0:
        caveats.append("No paired correct complete measurements available.")
    elif n_paired < MIN_CONFIRMATORY_PAIRS or n_blocks < MIN_CONFIRMATORY_BLOCKS:
        caveats.append(
            f"Small sample: n_paired={n_paired} (<{MIN_CONFIRMATORY_PAIRS}) across n_blocks={n_blocks} (<{MIN_CONFIRMATORY_BLOCKS}); block bootstrap tail quantiles are coarse."
        )
    elif n_blocks == 5:
        caveats.append(
            "Finite 5-block bootstrap (5^5=3125 ordered draws; 126 unique multisets) yields quantized 2.5%/97.5% tails."
        )
    if ci_info.get("has_absent_blocks"):
        caveats.append(
            f"Wholly absent bootstrap block(s): {ci_info['absent_blocks']}/{ci_info['expected_n_blocks']} expected block(s) "
            f"have 0 paired PASS samples (absent block_ids={ci_info['absent_block_ids']}); "
            f"bootstrap resamples only the {n_blocks} observed block(s)."
        )
    if ci_info.get("has_incomplete_blocks"):
        caveats.append(
            f"Incomplete bootstrap block(s): {ci_info['incomplete_blocks']}/{n_blocks} block(s) have !=2 paired PASS samples "
            f"(block sizes={ci_info['block_sizes']}); block resampling mixes unequal block weights and breaks 2-pair order balance."
        )
    if (
        vm_stats["fail_count"] + vm_stats["timeout_count"] + vm_stats["crash_count"] + vm_stats["other_verdict_count"]
        + wam_stats["fail_count"] + wam_stats["timeout_count"] + wam_stats["crash_count"] + wam_stats["other_verdict_count"]
    ) > 0:
        caveats.append("Partial or failed runs present; runtime medians and paired ratios exclude FAIL/TIMEOUT/CRASH samples.")
    if vm_stats["missing_count"] > 0 or wam_stats["missing_count"] > 0 or unpaired_pairs:
        caveats.append(
            f"Incomplete pairs present (vm_missing={vm_stats['missing_count']}, wam_missing={wam_stats['missing_count']}, unpaired={len(unpaired_pairs)})."
        )
    if invalid_wall_pairs or vm_stats["invalid_wall_count"] > 0 or wam_stats["invalid_wall_count"] > 0:
        caveats.append(
            f"Invalid wall_s exclusions on PASS samples (vm={vm_stats['invalid_wall_pairs']}, wam={wam_stats['invalid_wall_pairs']}, paired_excluded={invalid_wall_pairs})."
        )
    if vm_stats["extra_pair_count"] > 0 or wam_stats["extra_pair_count"] > 0:
        caveats.append(
            f"Undeclared extra pairs outside 1..{expected_pairs} excluded from primary analysis (protocol replacement blocks unsupported; vm={vm_stats['extra_pairs']}, wam={wam_stats['extra_pairs']})."
        )
    if vm_stats["invalid_cap_count"] > 0 or wam_stats["invalid_cap_count"] > 0 or excluded_invalid_cap_pairs:
        caveats.append(
            f"Per-sample cap_s mismatch excluded (vm={vm_stats['invalid_cap_pairs']}, wam={wam_stats['invalid_cap_pairs']}, paired_excluded={excluded_invalid_cap_pairs})."
        )
    if not sched_val["valid"]:
        caveats.append(f"Schedule/block balance validation failed: {'; '.join(sched_val['errors'][:3])}")
    elif n_paired > 0 and sched_val["paired_vm_first"] != sched_val["paired_wam_first"] and not (
        expected_pairs % 2 == 1 and n_paired == expected_pairs and abs(sched_val["paired_vm_first"] - sched_val["paired_wam_first"]) == 1
    ):
        caveats.append(
            f"Order imbalance in surviving paired PASS samples (vm-first={sched_val['paired_vm_first']}, wam-first={sched_val['paired_wam_first']})."
        )
    if interference_gate.get("confirmatory_label_suppressed") and not exclude_interference:
        caveats.append(
            f"Interference suspected on pair(s) {interference_gate['flagged_pairs']} affecting "
            f"{interference_gate['flagged_block_count']}/{interference_gate['expected_block_count']} block(s); "
            "no documented valid replacement blocks are available (PROTOCOL.md 3.4 replacement blocks unsupported), "
            "so confirmatory vm_advantage/wam_advantage/equivalence labels are suppressed and estimates remain "
            "provisional/descriptive. See the interference-filtered sensitivity view for a non-confirmatory alternative."
        )
    elif interference_pairs and not exclude_interference:
        caveats.append(
            f"Interference suspected on pair(s) {interference_pairs}; see descriptive interference-filtered sensitivity view (replacement blocks unsupported)."
        )
    if category == "component":
        caveats.append("Exploratory component cell (Ticket 67): unadjusted per-cell 95% interval.")
    vm_wall = vm_stats["correct_complete_stats"]["wall_s"]
    wam_wall = wam_stats["correct_complete_stats"]["wall_s"]
    if vm_wall and wam_wall and min(vm_wall["median"], wam_wall["median"]) < SHORT_CASE_WALL_S:
        caveats.append(
            f"Sub-{int(SHORT_CASE_WALL_S * 1000)}ms invocation: wall time includes process launch, dynamic linking, and runtime init."
        )
    return caveats


def _derive_cell_conclusion(
    *,
    margin_class: str,
    cap_s: float,
    category: str,
    expected_pairs: int,
    n_paired: int,
    n_blocks: int,
    ci_info: dict[str, Any] | None = None,
    vm_stats: dict[str, Any],
    wam_stats: dict[str, Any],
    run_integrity_valid: bool = True,
    case_integrity_valid: bool = True,
    selected_in_run: bool = True,
    exclude_interference: bool = False,
    interference_gate: dict[str, Any] | None = None,
) -> str:
    """Combine margin classification, completeness, integrity, and sample-size thresholds into conservative verdict."""
    if (
        interference_gate is not None
        and interference_gate.get("confirmatory_label_suppressed")
        and not exclude_interference
    ):
        base_conclusion = _derive_cell_conclusion(
            margin_class=margin_class,
            cap_s=cap_s,
            category=category,
            expected_pairs=expected_pairs,
            n_paired=n_paired,
            n_blocks=n_blocks,
            ci_info=ci_info,
            vm_stats=vm_stats,
            wam_stats=wam_stats,
            run_integrity_valid=run_integrity_valid,
            case_integrity_valid=case_integrity_valid,
            selected_in_run=selected_in_run,
            exclude_interference=False,
            interference_gate=None,
        )
        is_diag = cap_s == 120 or category == "diagnostic_120s"
        neutral_base = {
            "vm_advantage": "margin_vm_faster",
            "wam_advantage": "margin_wam_faster",
            "equivalent_within_margin": "margin_within_equivalence_band",
        }.get(base_conclusion, base_conclusion)
        prefix = (
            "diagnostic_provisional_descriptive_interference_suspected"
            if is_diag
            else "provisional_descriptive_interference_suspected"
        )
        return (
            f"{prefix} ({neutral_base}; "
            f"flagged_pairs={interference_gate['flagged_pair_count']}/{expected_pairs}; "
            f"flagged_blocks={interference_gate['flagged_block_count']}/{interference_gate['expected_block_count']}; "
            "replacement_blocks=unsupported)"
        )

    if exclude_interference:
        if n_paired == 0:
            return "descriptive_sensitivity_only (no_paired_pass)"
        return f"descriptive_sensitivity_only ({margin_class} on {n_paired}/{expected_pairs} unflagged pairs)"

    if not selected_in_run and vm_stats["measured_count"] == 0 and wam_stats["measured_count"] == 0:
        return "not_selected"

    if n_paired == 0:
        vm_pass = vm_stats["pass_count"]
        wam_pass = wam_stats["pass_count"]
        if vm_stats["measured_count"] == 0 and wam_stats["measured_count"] == 0:
            return "missing"
        if vm_pass > 0 and wam_pass == 0:
            return "incomparable_vm_only_passed"
        if wam_pass > 0 and vm_pass == 0:
            return "incomparable_wam_only_passed"
        return "incomparable_no_paired_pass"

    both_complete_pass = (
        vm_stats["pass_count"] == expected_pairs
        and wam_stats["pass_count"] == expected_pairs
        and vm_stats["invalid_wall_count"] == 0
        and wam_stats["invalid_wall_count"] == 0
        and n_paired == expected_pairs
    )
    is_diag = cap_s == 120 or category == "diagnostic_120s"
    complete_2pair_blocks = ci_info.get("complete_2pair_blocks", n_blocks) if ci_info else n_blocks
    has_absent_blocks = ci_info.get("has_absent_blocks", False) if ci_info else False
    has_incomplete_blocks = ci_info.get("has_incomplete_blocks", False) if ci_info else False
    meets_sample_floor = (
        n_paired >= MIN_CONFIRMATORY_PAIRS
        and n_blocks >= MIN_CONFIRMATORY_BLOCKS
        and complete_2pair_blocks >= MIN_CONFIRMATORY_BLOCKS
        and not has_absent_blocks
        and not has_incomplete_blocks
    )

    if not run_integrity_valid or not case_integrity_valid:
        prefix = "diagnostic_inconclusive_integrity_invalid" if is_diag else "inconclusive_integrity_invalid"
        return f"{prefix} ({margin_class} on {n_paired}/{expected_pairs} pairs)"
    if not both_complete_pass:
        prefix = "diagnostic_incomplete_or_failed" if is_diag else "inconclusive_incomplete_or_failed"
        return f"{prefix} ({margin_class} on {n_paired}/{expected_pairs} pairs)"
    if is_diag:
        return f"diagnostic_{margin_class}"
    if not meets_sample_floor:
        return f"preliminary_small_sample ({margin_class})"
    if margin_class == "vm_faster":
        return "vm_advantage"
    if margin_class == "wam_faster":
        return "wam_advantage"
    return margin_class


def analyze_case(
    *,
    case: dict[str, Any],
    vm_by_pair: dict[int, dict[str, Any]],
    wam_by_pair: dict[int, dict[str, Any]],
    warmup_records: list[dict[str, Any]],
    interference_reasons: dict[tuple[str, int, str], list[str]],
    bootstrap_seed: int,
    bootstrap_resamples: int,
    margin_pct: float,
    exclude_interference: bool = False,
    extra_vm_pairs: list[int] | None = None,
    extra_wam_pairs: list[int] | None = None,
    invalid_cap_vm_pairs: list[int] | None = None,
    invalid_cap_wam_pairs: list[int] | None = None,
    duplicate_pairs: list[tuple[str, int]] | None = None,
    vm_seq_by_pair: dict[int, int] | None = None,
    wam_seq_by_pair: dict[int, int] | None = None,
    record_sequence_source: str | None = None,
    run_integrity_valid: bool = True,
    selected_in_run: bool = True,
) -> tuple[dict[str, Any], list[str]]:
    """Analyze a single manifest case and return its summary dictionary plus any integrity warnings."""
    cid = str(case["id"])
    cap_s = float(case["cap_s"])
    expected_pairs = int(case["pairs"])
    category = str(case["category"])
    margin = margin_pct / 100.0
    margin_low = 1.0 - margin
    margin_high = 1.0 + margin
    warnings: list[str] = []

    expected_set = set(range(1, expected_pairs + 1))
    vm_declared = {p: r for p, r in vm_by_pair.items() if p in expected_set}
    wam_declared = {p: r for p, r in wam_by_pair.items() if p in expected_set}
    vm_undeclared = sorted(p for p in vm_by_pair if p not in expected_set)
    wam_undeclared = sorted(p for p in wam_by_pair if p not in expected_set)
    all_extra_vm = sorted(set(extra_vm_pairs or []) | set(vm_undeclared))
    all_extra_wam = sorted(set(extra_wam_pairs or []) | set(wam_undeclared))
    if vm_undeclared:
        warnings.append(f"{cid} (vm): undeclared extra pair(s) {vm_undeclared} outside 1..{expected_pairs} excluded from primary analysis")
    if wam_undeclared:
        warnings.append(f"{cid} (wam): undeclared extra pair(s) {wam_undeclared} outside 1..{expected_pairs} excluded from primary analysis")

    vm_stats = _summarize_backend_samples(
        case_id=cid,
        backend="vm",
        expected_pairs=expected_pairs,
        records_by_pair=vm_declared,
        interference_reasons=interference_reasons,
        exclude_interference=exclude_interference,
        extra_pairs=all_extra_vm,
        invalid_cap_pairs=invalid_cap_vm_pairs,
        selected_in_run=selected_in_run,
    )
    wam_stats = _summarize_backend_samples(
        case_id=cid,
        backend="wam",
        expected_pairs=expected_pairs,
        records_by_pair=wam_declared,
        interference_reasons=interference_reasons,
        exclude_interference=exclude_interference,
        extra_pairs=all_extra_wam,
        invalid_cap_pairs=invalid_cap_wam_pairs,
        selected_in_run=selected_in_run,
    )

    if not exclude_interference:
        for bname, bstats, bmap in (("vm", vm_stats, vm_declared), ("wam", wam_stats, wam_declared)):
            for p_bad in bstats["invalid_wall_pairs"]:
                raw_wall = bmap[p_bad].get("wall_s")
                warnings.append(
                    f"{cid} ({bname}) pair {p_bad}: invalid wall_s={raw_wall!r} on PASS record excluded from stats and ratios"
                )

    invalid_cap_declared_set = (set(invalid_cap_vm_pairs or []) | set(invalid_cap_wam_pairs or [])) & expected_set
    all_pair_ids = sorted(set(vm_declared.keys()) | set(wam_declared.keys()) | invalid_cap_declared_set)
    paired_wall_ratios: list[float] = []
    paired_cpu_ratios: list[float] = []
    paired_rss_ratios: list[float] = []
    blocks_map: dict[int, list[float]] = defaultdict(list)
    unpaired_pairs: list[int] = []
    excluded_invalid_cap_pairs: list[int] = []
    excluded_non_pass_pairs: list[int] = []
    invalid_wall_pairs: list[int] = []
    paired_pass_pairs: list[int] = []
    vm_first_paired = 0
    wam_first_paired = 0
    vm_first_ratios: list[float] = []
    wam_first_ratios: list[float] = []
    seq_vm_first_paired = 0
    seq_wam_first_paired = 0
    seq_undetermined_paired = 0
    seq_vm_first_ratios: list[float] = []
    seq_wam_first_ratios: list[float] = []
    interference_pairs_in_case: set[int] = set()

    for pair_idx in all_pair_ids:
        vm_flagged = (cid, pair_idx, "vm") in interference_reasons
        wam_flagged = (cid, pair_idx, "wam") in interference_reasons
        if vm_flagged or wam_flagged:
            interference_pairs_in_case.add(pair_idx)
            if exclude_interference:
                continue

        vm_rec = vm_declared.get(pair_idx)
        wam_rec = wam_declared.get(pair_idx)
        if vm_rec is None or wam_rec is None:
            if pair_idx in invalid_cap_declared_set:
                excluded_invalid_cap_pairs.append(pair_idx)
            else:
                unpaired_pairs.append(pair_idx)
            continue

        vm_ok = vm_rec.get("verdict") == "PASS" and vm_rec.get("ok") is True and vm_rec.get("timed_out") is False
        wam_ok = wam_rec.get("verdict") == "PASS" and wam_rec.get("ok") is True and wam_rec.get("timed_out") is False
        if not (vm_ok and wam_ok):
            excluded_non_pass_pairs.append(pair_idx)
            continue

        vm_wall = vm_rec.get("wall_s")
        wam_wall = wam_rec.get("wall_s")
        if not (_is_valid_positive_finite(vm_wall) and _is_valid_positive_finite(wam_wall)):
            invalid_wall_pairs.append(pair_idx)
            continue

        ratio = float(vm_wall) / float(wam_wall)
        paired_wall_ratios.append(ratio)
        paired_pass_pairs.append(pair_idx)
        block_id = (pair_idx - 1) // 2
        blocks_map[block_id].append(ratio)

        vm_seq = vm_seq_by_pair.get(pair_idx) if vm_seq_by_pair is not None else None
        wam_seq = wam_seq_by_pair.get(pair_idx) if wam_seq_by_pair is not None else None
        if vm_seq is not None and wam_seq is not None and vm_seq != wam_seq:
            seq_mode = "vm-first" if vm_seq < wam_seq else "wam-first"
            if seq_mode == "vm-first":
                seq_vm_first_paired += 1
                seq_vm_first_ratios.append(ratio)
            else:
                seq_wam_first_paired += 1
                seq_wam_first_ratios.append(ratio)
        else:
            seq_mode = None
            seq_undetermined_paired += 1

        vm_mode = vm_rec.get("order_mode")
        wam_mode = wam_rec.get("order_mode")
        order_mode = vm_mode if vm_mode == wam_mode else None
        if order_mode is None and seq_mode is not None:
            order_mode = seq_mode
        if order_mode == "vm-first":
            vm_first_paired += 1
            vm_first_ratios.append(ratio)
        elif order_mode == "wam-first":
            wam_first_paired += 1
            wam_first_ratios.append(ratio)

        vm_cpu = vm_rec.get("cpu_s")
        wam_cpu = wam_rec.get("cpu_s")
        if _is_valid_nonnegative_finite(vm_cpu) and _is_valid_positive_finite(wam_cpu):
            paired_cpu_ratios.append(float(vm_cpu) / float(wam_cpu))

        vm_rss = vm_rec.get("rss_kib")
        wam_rss = wam_rec.get("rss_kib")
        if _is_valid_nonnegative_finite(vm_rss) and _is_valid_positive_finite(wam_rss):
            paired_rss_ratios.append(float(vm_rss) / float(wam_rss))

    expected_n_blocks = (expected_pairs + 1) // 2 if expected_pairs > 0 else 0
    absent_block_ids = [b for b in range(expected_n_blocks) if b not in blocks_map] if selected_in_run else []
    paired_blocks = [blocks_map[k] for k in sorted(blocks_map)]
    case_seed = derive_case_seed(bootstrap_seed, cid, "filtered" if exclude_interference else "raw")
    ci_info = block_bootstrap_median_ci(
        paired_blocks,
        seed=case_seed,
        resamples=bootstrap_resamples,
        expected_n_blocks=expected_n_blocks,
        absent_block_ids=absent_block_ids,
    )
    ratio_dist = compute_distribution_stats(paired_wall_ratios)
    interference_gate = _build_interference_gate(
        flagged_pairs=sorted(interference_pairs_in_case),
        expected_pairs=expected_pairs,
        replacement_blocks_supported=False,
    )

    sched_val = _validate_case_schedule_and_blocks(
        case=case,
        expected_pairs=expected_pairs,
        vm_by_pair=vm_declared,
        wam_by_pair=wam_declared,
        paired_pass_pairs=paired_pass_pairs,
        vm_first_paired=vm_first_paired,
        wam_first_paired=wam_first_paired,
        vm_seq_by_pair=vm_seq_by_pair,
        wam_seq_by_pair=wam_seq_by_pair,
        record_sequence_source=record_sequence_source,
        exclude_interference=exclude_interference,
    )
    if not exclude_interference and not sched_val["valid"]:
        for err in sched_val["errors"]:
            warnings.append(f"{cid}: schedule/block validation error: {err}")

    case_integrity_valid = (
        sched_val["valid"]
        and not duplicate_pairs
        and vm_stats["extra_pair_count"] == 0
        and wam_stats["extra_pair_count"] == 0
        and vm_stats["invalid_cap_count"] == 0
        and wam_stats["invalid_cap_count"] == 0
        and vm_stats["invalid_wall_count"] == 0
        and wam_stats["invalid_wall_count"] == 0
        and not invalid_wall_pairs
        and (selected_in_run or (vm_stats["measured_count"] == 0 and wam_stats["measured_count"] == 0))
    )

    margin_class = classify_margin(
        ci_low=ci_info["ci95_low"],
        ci_high=ci_info["ci95_high"],
        margin_low=margin_low,
        margin_high=margin_high,
        n_paired_correct=len(paired_wall_ratios),
        n_blocks=len(paired_blocks),
    )
    conclusion = _derive_cell_conclusion(
        margin_class=margin_class,
        cap_s=cap_s,
        category=category,
        expected_pairs=expected_pairs,
        n_paired=len(paired_wall_ratios),
        n_blocks=len(paired_blocks),
        ci_info=ci_info,
        vm_stats=vm_stats,
        wam_stats=wam_stats,
        run_integrity_valid=run_integrity_valid,
        case_integrity_valid=case_integrity_valid,
        selected_in_run=selected_in_run,
        exclude_interference=exclude_interference,
        interference_gate=interference_gate,
    )
    caveats = _build_caveats(
        cap_s=cap_s,
        category=category,
        expected_pairs=expected_pairs,
        n_paired=len(paired_wall_ratios),
        n_blocks=len(paired_blocks),
        ci_info=ci_info,
        vm_stats=vm_stats,
        wam_stats=wam_stats,
        unpaired_pairs=unpaired_pairs,
        excluded_invalid_cap_pairs=excluded_invalid_cap_pairs,
        invalid_wall_pairs=invalid_wall_pairs,
        interference_pairs=sorted(interference_pairs_in_case),
        interference_gate=interference_gate,
        sched_val=sched_val,
        selected_in_run=selected_in_run,
        exclude_interference=exclude_interference,
    )

    result = {
        "case_id": cid,
        "group": str(case["group"]),
        "category": category,
        "cap_s": cap_s,
        "notes": str(case.get("notes", "")),
        "oracle_kind": str(case.get("oracle_kind", "")),
        "expected_pairs": expected_pairs,
        "selected_in_run": selected_in_run,
        "descriptive_only": exclude_interference,
        "interference_gate": interference_gate,
        "confirmatory_labels_suppressed": interference_gate["confirmatory_label_suppressed"],
        "provisional_estimates": interference_gate["confirmatory_label_suppressed"],
        "case_integrity_valid": case_integrity_valid,
        "warmup_excluded_count": len(warmup_records),
        "schedule_validation": sched_val,
        "paired_correct_complete": {
            "count": len(paired_wall_ratios),
            "pair_indices": paired_pass_pairs,
            "n_blocks": len(paired_blocks),
            "unpaired_pairs": unpaired_pairs,
            "excluded_invalid_cap_pairs": excluded_invalid_cap_pairs,
            "excluded_non_pass_pairs": excluded_non_pass_pairs,
            "invalid_wall_pairs": invalid_wall_pairs,
            "order_balance": {
                "vm_first_count": vm_first_paired,
                "wam_first_count": wam_first_paired,
                "vm_first_median_ratio": round(_median_fast(vm_first_ratios), 6) if vm_first_ratios else None,
                "wam_first_median_ratio": round(_median_fast(wam_first_ratios), 6) if wam_first_ratios else None,
                "derived_from_sequence": {
                    "available": vm_seq_by_pair is not None and wam_seq_by_pair is not None,
                    "source": record_sequence_source,
                    "vm_first_count": seq_vm_first_paired,
                    "wam_first_count": seq_wam_first_paired,
                    "undetermined_count": seq_undetermined_paired,
                    "vm_first_median_ratio": round(_median_fast(seq_vm_first_ratios), 6) if seq_vm_first_ratios else None,
                    "wam_first_median_ratio": round(_median_fast(seq_wam_first_ratios), 6) if seq_wam_first_ratios else None,
                    "limitation": EXECUTION_ORDER_LIMITATION,
                },
            },
            "wall_ratio_vm_over_wam": ratio_dist,
            "bootstrap_95_ci": ci_info,
            "cpu_ratio_vm_over_wam": compute_distribution_stats(paired_cpu_ratios),
            "rss_ratio_vm_over_wam": compute_distribution_stats(paired_rss_ratios),
        },
        "backends": {
            "vm": vm_stats,
            "wam": wam_stats,
        },
        "practical_margin": {
            "threshold_pct": margin_pct,
            "equivalence_band": [round(margin_low, 6), round(margin_high, 6)],
            "margin_classification": margin_class,
        },
        "conclusion": conclusion,
        "small_sample_caveat": selected_in_run and (
            len(paired_wall_ratios) < MIN_CONFIRMATORY_PAIRS
            or len(paired_blocks) < MIN_CONFIRMATORY_BLOCKS
            or ci_info["complete_2pair_blocks"] < MIN_CONFIRMATORY_BLOCKS
        ),
        "incomplete_block_caveat": selected_in_run and ci_info["has_incomplete_blocks"],
        "absent_block_caveat": selected_in_run and ci_info["has_absent_blocks"],
        "caveats": caveats,
    }
    return result, warnings


def _summarize_cap_bucket(case_results: list[dict[str, Any]]) -> dict[str, Any]:
    """Aggregate verdict and sample counts within a single timeout-cap bucket."""
    conclusion_counts: dict[str, int] = defaultdict(int)
    margin_counts: dict[str, int] = defaultdict(int)
    totals = {
        "cases": len(case_results),
        "selected_cases": 0,
        "unselected_cases": 0,
        "cases_both_full_pass": 0,
        "cases_integrity_invalid": 0,
        "cases_with_any_fail": 0,
        "cases_with_any_timeout": 0,
        "cases_with_any_crash": 0,
        "cases_with_missing_or_unpaired": 0,
        "cases_with_invalid_cap": 0,
        "cases_with_interference_flag": 0,
        "cases_with_interference_confirmatory_suppressed": 0,
        "warmup_excluded": 0,
        "paired_correct_complete": 0,
        "invalid_wall_exclusions": 0,
        "undeclared_extra_pairs": 0,
        "invalid_cap_samples": 0,
        "interference_flagged_blocks": 0,
        "vm_measured": 0,
        "vm_pass": 0,
        "vm_fail": 0,
        "vm_timeout": 0,
        "vm_crash": 0,
        "vm_missing": 0,
        "wam_measured": 0,
        "wam_pass": 0,
        "wam_fail": 0,
        "wam_timeout": 0,
        "wam_crash": 0,
        "wam_missing": 0,
        "interference_flagged_samples": 0,
    }
    for c in case_results:
        conclusion_counts[c["conclusion"]] += 1
        margin_counts[c["practical_margin"]["margin_classification"]] += 1
        if c.get("selected_in_run", True):
            totals["selected_cases"] += 1
        else:
            totals["unselected_cases"] += 1
        vm = c["backends"]["vm"]
        wam = c["backends"]["wam"]
        exp = c["expected_pairs"]
        paired_n = c["paired_correct_complete"]["count"]
        if not c.get("case_integrity_valid", True):
            totals["cases_integrity_invalid"] += 1
        if (
            vm["pass_count"] == exp
            and wam["pass_count"] == exp
            and vm["invalid_wall_count"] == 0
            and wam["invalid_wall_count"] == 0
            and paired_n == exp
        ):
            totals["cases_both_full_pass"] += 1
        if vm["fail_count"] + wam["fail_count"] > 0:
            totals["cases_with_any_fail"] += 1
        if vm["timeout_count"] + wam["timeout_count"] > 0:
            totals["cases_with_any_timeout"] += 1
        if vm["crash_count"] + wam["crash_count"] > 0:
            totals["cases_with_any_crash"] += 1
        if vm["missing_count"] + wam["missing_count"] + len(c["paired_correct_complete"]["unpaired_pairs"]) > 0:
            totals["cases_with_missing_or_unpaired"] += 1
        if vm["invalid_cap_count"] + wam["invalid_cap_count"] > 0:
            totals["cases_with_invalid_cap"] += 1
        if vm["interference_flagged_count"] + wam["interference_flagged_count"] > 0:
            totals["cases_with_interference_flag"] += 1
        gate = c.get("interference_gate") or {}
        if gate.get("confirmatory_label_suppressed"):
            totals["cases_with_interference_confirmatory_suppressed"] += 1
        totals["interference_flagged_blocks"] += int(gate.get("flagged_block_count", 0))

        totals["warmup_excluded"] += c["warmup_excluded_count"]
        totals["paired_correct_complete"] += paired_n
        totals["invalid_wall_exclusions"] += len(c["paired_correct_complete"]["invalid_wall_pairs"])
        totals["undeclared_extra_pairs"] += vm["extra_pair_count"] + wam["extra_pair_count"]
        totals["invalid_cap_samples"] += vm["invalid_cap_count"] + wam["invalid_cap_count"]
        for prefix, b in (("vm", vm), ("wam", wam)):
            totals[f"{prefix}_measured"] += b["measured_count"]
            totals[f"{prefix}_pass"] += b["pass_count"]
            totals[f"{prefix}_fail"] += b["fail_count"]
            totals[f"{prefix}_timeout"] += b["timeout_count"]
            totals[f"{prefix}_crash"] += b["crash_count"]
            totals[f"{prefix}_missing"] += b["missing_count"]
            totals["interference_flagged_samples"] += b["interference_flagged_count"]

    return {
        **totals,
        "by_conclusion": dict(sorted(conclusion_counts.items())),
        "by_margin_classification": dict(sorted(margin_counts.items())),
    }


def _read_json_object(path: Path, label: str) -> tuple[dict[str, Any] | None, str | None]:
    """Read a JSON object file, returning `(obj, error_message)`."""
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        return None, f"{label} ({path}) could not be parsed: {exc}"
    if not isinstance(data, dict):
        return None, f"{label} ({path}) is not a JSON object (got {type(data).__name__})"
    return data, None


def _merge_run_and_results_metadata(
    run_meta: dict[str, Any] | None,
    json_meta: dict[str, Any] | None,
    results_label: str,
) -> tuple[dict[str, Any] | None, list[str], bool]:
    """Merge run_metadata with sibling/embedded results.json metadata and check for conflicts."""
    if json_meta is None:
        return (dict(run_meta) if run_meta is not None else None), [], False
    if run_meta is None:
        return dict(json_meta), [], False

    merged = dict(run_meta)
    warnings: list[str] = []
    corrupt = False
    for key in (
        "protocol_version",
        "manifest_sha256",
        "binary_sha256",
        "selected_case_ids",
        "session_warmup_id",
        "run_status",
        "completed_samples",
        "finished_at_utc",
    ):
        if key in merged and key in json_meta and merged[key] != json_meta[key]:
            warnings.append(
                f"Metadata mismatch between run_metadata and {results_label} for {key}: "
                f"{merged[key]!r} vs {json_meta[key]!r}"
            )
            corrupt = True
    for key in ("run_status", "completed_samples", "finished_at_utc"):
        if merged.get(key) is None and key in json_meta:
            merged[key] = json_meta[key]
    return merged, warnings, corrupt


def load_results_records(
    results_path: Path,
    *,
    ignore_sibling_meta: bool = False,
) -> tuple[list[dict[str, Any]], dict[str, Any] | None, Path, dict[str, Any]]:
    """Load runner sample records and optional metadata from JSONL, JSON, or run dir.

    When `ignore_sibling_meta` is True, auto-discovery of sibling `run_metadata.json`
    is skipped (e.g. when `--run-metadata` is passed explicitly), while sibling/embedded
    `results.json` metadata is still read into `load_info['results_json_meta']` so status
    and `completed_samples` can be merged and verified.

    Returns `(records, run_meta, actual_file, load_info)` where `load_info` tracks
    exact parsed byte SHA-256, on-disk file SHA-256, truncation recovery, and load warnings.
    """
    resolved = results_path.resolve()
    run_meta: dict[str, Any] | None = None
    results_json_meta: dict[str, Any] | None = None
    results_json_label = "results.json"
    load_warnings: list[str] = []
    corrupt_metadata = False

    if resolved.is_dir():
        jsonl_cand = resolved / "results.jsonl"
        json_cand = resolved / "results.json"
        if jsonl_cand.is_file():
            actual_file = jsonl_cand
        elif json_cand.is_file():
            actual_file = json_cand
        else:
            raise SystemExit(f"No results.jsonl or results.json found in directory: {resolved}")
    else:
        actual_file = resolved
        if not actual_file.is_file():
            raise SystemExit(f"Results file does not exist: {actual_file}")

    source_dir = actual_file.parent
    if not ignore_sibling_meta:
        meta_cand = source_dir / "run_metadata.json"
        if meta_cand.is_file():
            loaded_meta, err = _read_json_object(meta_cand, "run_metadata.json")
            if err:
                load_warnings.append(err)
                corrupt_metadata = True
            else:
                run_meta = loaded_meta

    if actual_file.suffix == ".jsonl":
        sibling_json = source_dir / "results.json"
        if sibling_json.is_file():
            json_payload, err = _read_json_object(sibling_json, "sibling results.json")
            if err:
                load_warnings.append(f"{err}; relying on run_metadata.json and results.jsonl")
            elif json_payload is not None:
                results_json_meta = {k: v for k, v in json_payload.items() if k != "samples"}
                results_json_label = "results.json"
                if not ignore_sibling_meta:
                    run_meta, merge_warnings, merge_corrupt = _merge_run_and_results_metadata(
                        run_meta, results_json_meta, results_json_label
                    )
                    load_warnings.extend(merge_warnings)
                    corrupt_metadata = corrupt_metadata or merge_corrupt

        raw_bytes = actual_file.read_bytes()
        file_sha256 = hashlib.sha256(raw_bytes).hexdigest()
        file_bytes = len(raw_bytes)
        raw_lines = raw_bytes.splitlines(keepends=True)
        last_nonempty_idx = max((i for i, ln in enumerate(raw_lines) if ln.strip()), default=-1)

        records: list[dict[str, Any]] = []
        parsed_chunks: list[bytes] = []
        tail_truncated = False

        for idx, raw_line in enumerate(raw_lines):
            if not raw_line.strip():
                parsed_chunks.append(raw_line)
                continue
            try:
                text = raw_line.decode("utf-8")
                obj = json.loads(text)
                if not isinstance(obj, dict):
                    raise ValueError(f"Expected JSON object, got {type(obj).__name__}")
            except (UnicodeDecodeError, json.JSONDecodeError, ValueError) as exc:
                if idx == last_nonempty_idx:
                    tail_truncated = True
                    load_warnings.append(
                        f"Truncated or invalid final JSONL line {idx + 1} of {actual_file} skipped ({exc}); "
                        f"retained {len(records)} complete record(s)."
                    )
                    break
                raise SystemExit(f"Invalid JSON on line {idx + 1} of {actual_file}: {exc}") from exc
            records.append(obj)
            parsed_chunks.append(raw_line)

        parsed_bytes_data = b"".join(parsed_chunks)
        load_info = {
            "parsed_sha256": hashlib.sha256(parsed_bytes_data).hexdigest(),
            "file_sha256": file_sha256,
            "parsed_bytes": len(parsed_bytes_data),
            "file_bytes": file_bytes,
            "tail_truncated": tail_truncated,
            "corrupt_metadata": corrupt_metadata,
            "warnings": load_warnings,
            "results_json_meta": results_json_meta,
            "results_json_label": results_json_label,
            "record_sequence_source": "jsonl_line_order",
        }
        return records, run_meta, actual_file, load_info

    raw_bytes = actual_file.read_bytes()
    file_sha256 = hashlib.sha256(raw_bytes).hexdigest()
    file_bytes = len(raw_bytes)
    payload = json.loads(raw_bytes.decode("utf-8"))
    load_info = {
        "parsed_sha256": file_sha256,
        "file_sha256": file_sha256,
        "parsed_bytes": file_bytes,
        "file_bytes": file_bytes,
        "tail_truncated": False,
        "corrupt_metadata": corrupt_metadata,
        "warnings": load_warnings,
        "results_json_meta": None,
        "results_json_label": actual_file.name,
        "record_sequence_source": "json_array_order",
    }
    if isinstance(payload, dict) and isinstance(payload.get("samples"), list):
        results_json_meta = {k: v for k, v in payload.items() if k != "samples"}
        load_info["results_json_meta"] = results_json_meta
        load_info["record_sequence_source"] = "json_samples_array_order"
        if not ignore_sibling_meta:
            run_meta, merge_warnings, merge_corrupt = _merge_run_and_results_metadata(
                run_meta, results_json_meta, actual_file.name
            )
            load_warnings.extend(merge_warnings)
            load_info["corrupt_metadata"] = load_info["corrupt_metadata"] or merge_corrupt
        return list(payload["samples"]), run_meta, actual_file, load_info
    if isinstance(payload, list):
        return payload, run_meta, actual_file, load_info
    raise SystemExit(f"Unrecognized results format in {actual_file}")


def analyze_run(
    *,
    manifest_path: Path,
    results_path: Path,
    run_metadata_path: Path | None = None,
    bootstrap_seed: int = DEFAULT_BOOTSTRAP_SEED,
    bootstrap_resamples: int = DEFAULT_BOOTSTRAP_RESAMPLES,
    practical_margin_pct: float | None = None,
    generated_at_utc: str | None = None,
) -> dict[str, Any]:
    """Perform full protocol-compliant analysis of manifest + completed runner records."""
    manifest_file = manifest_path.resolve()
    if not manifest_file.is_file():
        raise SystemExit(f"Manifest file does not exist: {manifest_file}")
    manifest = json.loads(manifest_file.read_text(encoding="utf-8"))
    manifest_sha = sha256_file(manifest_file)

    records, discovered_meta, actual_results_file, load_info = load_results_records(
        results_path,
        ignore_sibling_meta=(run_metadata_path is not None),
    )
    integrity_warnings: list[str] = list(load_info["warnings"])
    integrity_reasons: list[str] = []

    if run_metadata_path is not None:
        rm_file = run_metadata_path.resolve()
        if not rm_file.is_file():
            raise SystemExit(f"Run metadata file does not exist: {rm_file}")
        explicit_meta, meta_err = _read_json_object(rm_file, "run_metadata")
        if meta_err:
            integrity_warnings.append(meta_err)
            integrity_reasons.append("corrupt_run_metadata")
            run_meta = None
        else:
            run_meta, merge_warnings, merge_corrupt = _merge_run_and_results_metadata(
                explicit_meta,
                load_info.get("results_json_meta"),
                str(load_info.get("results_json_label", "results.json")),
            )
            integrity_warnings.extend(merge_warnings)
            if merge_corrupt or load_info["corrupt_metadata"]:
                integrity_reasons.append("corrupt_or_conflicting_run_metadata")
    else:
        run_meta = discovered_meta
        if load_info["corrupt_metadata"]:
            integrity_reasons.append("corrupt_or_conflicting_run_metadata")

    if load_info["tail_truncated"]:
        integrity_reasons.append("results_tail_truncated")

    margin_pct = (
        float(practical_margin_pct)
        if practical_margin_pct is not None
        else float(manifest.get("practical_diff_threshold_pct", DEFAULT_PRACTICAL_MARGIN_PCT))
    )

    manifest_cases = manifest["cases"]
    manifest_by_id = {str(c["id"]): c for c in manifest_cases}
    pins = manifest.get("pins") or {}
    manifest_protocol = manifest.get("protocol_version")
    manifest_bin_sha = pins.get("release_binary_sha256")

    if not manifest_protocol:
        integrity_warnings.append("Manifest missing protocol_version")
        integrity_reasons.append("missing_manifest_protocol_version")

    selected_id_set = set(manifest_by_id.keys())
    selection_is_subset = False
    incomplete_run = False
    run_status: Any = None

    if run_meta is None:
        integrity_warnings.append("Missing run_metadata.json / results metadata; provenance and run_status cannot be verified")
        integrity_reasons.append("missing_run_metadata")
        incomplete_run = True
    else:
        meta_sha = run_meta.get("manifest_sha256")
        if not meta_sha:
            integrity_warnings.append("run_metadata missing manifest_sha256")
            integrity_reasons.append("missing_manifest_sha256")
        elif meta_sha != manifest_sha:
            integrity_warnings.append(
                f"run_metadata manifest_sha256 ({meta_sha}) differs from supplied manifest ({manifest_sha})"
            )
            integrity_reasons.append("manifest_sha256_mismatch")

        run_status = run_meta.get("run_status")
        if run_status is None:
            integrity_warnings.append("run_metadata/results missing run_status (expected 'completed'; run may be incomplete or interrupted)")
            integrity_reasons.append("missing_run_status")
            incomplete_run = True
        elif run_status != "completed":
            integrity_warnings.append(f"run_metadata/results reports run_status={run_status!r} (expected 'completed')")
            integrity_reasons.append(f"incomplete_run_status:{run_status}")
            incomplete_run = True

        if "completed_samples" in run_meta and run_meta.get("completed_samples") is not None:
            completed_samples = run_meta.get("completed_samples")
            if isinstance(completed_samples, bool) or not isinstance(completed_samples, int) or completed_samples < 0:
                integrity_warnings.append(
                    f"run_metadata/results has invalid completed_samples={completed_samples!r}"
                )
                integrity_reasons.append("invalid_completed_samples")
                incomplete_run = True
            elif run_status == "completed" and completed_samples != len(records):
                integrity_warnings.append(
                    f"run_metadata/results completed_samples ({completed_samples}) != actual parsed records ({len(records)})"
                )
                integrity_reasons.append("completed_samples_mismatch")
                incomplete_run = True

        meta_proto = run_meta.get("protocol_version")
        if not meta_proto:
            integrity_warnings.append("run_metadata missing protocol_version")
            integrity_reasons.append("missing_run_protocol_version")
        elif manifest_protocol and meta_proto != manifest_protocol:
            integrity_warnings.append(
                f"run_metadata protocol_version ({meta_proto!r}) differs from manifest ({manifest_protocol!r})"
            )
            integrity_reasons.append("protocol_version_mismatch")

        meta_bin_sha = run_meta.get("binary_sha256")
        if manifest_bin_sha:
            if not meta_bin_sha:
                integrity_warnings.append(
                    f"run_metadata missing binary_sha256 (manifest pins {manifest_bin_sha})"
                )
                integrity_reasons.append("missing_binary_sha256")
            elif meta_bin_sha != manifest_bin_sha:
                integrity_warnings.append(
                    f"run_metadata binary_sha256 ({meta_bin_sha}) differs from manifest pin ({manifest_bin_sha})"
                )
                integrity_reasons.append("binary_sha256_mismatch")
        elif not meta_bin_sha:
            integrity_warnings.append("Both manifest pins and run_metadata lack binary_sha256")
            integrity_reasons.append("missing_binary_sha256")

        selected_raw = run_meta.get("selected_case_ids")
        if selected_raw is None:
            integrity_warnings.append("run_metadata missing selected_case_ids; cannot verify run case selection")
            integrity_reasons.append("missing_selected_case_ids")
        elif not isinstance(selected_raw, list) or any(not isinstance(x, str) for x in selected_raw):
            integrity_warnings.append(f"run_metadata selected_case_ids has invalid format: {selected_raw!r}")
            integrity_reasons.append("invalid_selected_case_ids")
        else:
            if len(selected_raw) != len(set(selected_raw)):
                integrity_warnings.append("run_metadata selected_case_ids contains duplicate case IDs")
                integrity_reasons.append("duplicate_selected_case_ids")
            unknown_sel = sorted(set(selected_raw) - set(manifest_by_id.keys()))
            if unknown_sel:
                integrity_warnings.append(
                    f"run_metadata selected_case_ids contains unknown case ID(s) not in manifest: {unknown_sel}"
                )
                integrity_reasons.append("unknown_selected_case_ids")
            valid_sel = set(selected_raw) & set(manifest_by_id.keys())
            selected_id_set = valid_sel
            if valid_sel != set(manifest_by_id.keys()):
                selection_is_subset = True
                unselected = sorted(set(manifest_by_id.keys()) - valid_sel)
                integrity_warnings.append(
                    f"Partial manifest selection: selected_case_ids covers {len(valid_sel)}/{len(manifest_by_id)} "
                    f"manifest cases (unselected: {unselected[:10]}{'...' if len(unselected) > 10 else ''})"
                )

    warmups_by_case: dict[str, list[dict[str, Any]]] = defaultdict(list)
    session_warmups: list[dict[str, Any]] = []
    measured_records: list[dict[str, Any]] = []
    measured_by_case_backend: dict[str, dict[str, dict[int, dict[str, Any]]]] = defaultdict(
        lambda: {"vm": {}, "wam": {}}
    )
    seq_by_case_backend: dict[str, dict[str, dict[int, int]]] = defaultdict(
        lambda: {"vm": {}, "wam": {}}
    )
    observed_measured_records_by_case: dict[str, int] = defaultdict(int)
    extra_pairs_by_case_backend: dict[str, dict[str, list[int]]] = defaultdict(lambda: {"vm": [], "wam": []})
    invalid_cap_by_case_backend: dict[str, dict[str, list[int]]] = defaultdict(lambda: {"vm": [], "wam": []})
    duplicate_pairs_by_case: dict[str, list[tuple[str, int]]] = defaultdict(list)
    invalid_warmup_cap_cases: set[str] = set()
    unknown_case_records = 0
    unselected_case_records = 0
    unknown_backend_records = 0
    invalid_pair_records = 0
    invalid_cap_records = 0
    extra_pair_records = 0

    for seq_idx, rec in enumerate(records):
        if not isinstance(rec, dict):
            invalid_pair_records += 1
            integrity_warnings.append(f"Skipping non-object record of type {type(rec).__name__}")
            integrity_reasons.append("invalid_record_structure")
            continue
        cid = str(rec.get("case_id", ""))
        if cid not in manifest_by_id:
            unknown_case_records += 1
            integrity_warnings.append(f"Record references unknown case_id {cid!r}")
            continue

        case_obj = manifest_by_id[cid]
        expected_cap = float(case_obj["cap_s"])
        expected_pairs = int(case_obj["pairs"])
        rec_cap = rec.get("cap_s")
        cap_valid = _is_valid_positive_finite(rec_cap) and math.isclose(
            float(rec_cap), expected_cap, rel_tol=0.0, abs_tol=1e-9
        )

        if is_warmup_record(rec):
            if not cap_valid:
                invalid_cap_records += 1
                invalid_warmup_cap_cases.add(cid)
                integrity_warnings.append(
                    f"{cid} (warmup): sample cap_s={rec_cap!r} does not match manifest cap_s={expected_cap}"
                )
            if rec.get("sample_kind") == "session_warmup":
                session_warmups.append(rec)
            else:
                warmups_by_case[cid].append(rec)
            continue

        if cid not in selected_id_set:
            unselected_case_records += 1
            integrity_warnings.append(
                f"{cid}: measured record present for case not in run_metadata selected_case_ids"
            )
            integrity_reasons.append("unselected_case_record")
            continue

        observed_measured_records_by_case[cid] += 1

        backend = str(rec.get("backend", ""))
        if backend not in ("vm", "wam"):
            unknown_backend_records += 1
            integrity_warnings.append(f"{cid}: unknown backend {backend!r}")
            continue

        raw_pair = rec.get("pair")
        if isinstance(raw_pair, bool) or not isinstance(raw_pair, int):
            invalid_pair_records += 1
            integrity_warnings.append(f"{cid} ({backend}): invalid non-integer pair={raw_pair!r}")
            integrity_reasons.append("invalid_pair_field")
            continue
        pair_idx = raw_pair

        if not cap_valid:
            invalid_cap_records += 1
            invalid_cap_by_case_backend[cid][backend].append(pair_idx)
            integrity_warnings.append(
                f"{cid} ({backend}) pair {pair_idx}: sample cap_s={rec_cap!r} does not match manifest cap_s={expected_cap}; excluded"
            )
            continue

        if pair_idx < 1 or pair_idx > expected_pairs:
            extra_pair_records += 1
            extra_pairs_by_case_backend[cid][backend].append(pair_idx)
            integrity_warnings.append(
                f"{cid} ({backend}): undeclared extra pair={pair_idx} outside 1..{expected_pairs} excluded from primary analysis"
            )
            continue

        target = measured_by_case_backend[cid][backend]
        if pair_idx in target:
            duplicate_pairs_by_case[cid].append((backend, pair_idx))
            integrity_warnings.append(
                f"{cid} ({backend}) duplicate measured record for pair={pair_idx}; retaining latest record"
            )
        target[pair_idx] = rec
        seq_by_case_backend[cid][backend][pair_idx] = seq_idx
        measured_records.append(rec)

    if unknown_case_records > 0:
        integrity_reasons.append("unknown_case_records")
    if unknown_backend_records > 0:
        integrity_reasons.append("unknown_backend_records")

    missing_selected_cases = sorted(
        cid for cid in selected_id_set if observed_measured_records_by_case.get(cid, 0) == 0
    )
    if run_meta is not None and isinstance(run_meta.get("selected_case_ids"), list):
        if len(selected_id_set) == 0:
            integrity_warnings.append("run_metadata selected_case_ids selects 0 manifest cases")
            integrity_reasons.append("empty_selected_case_ids")
            if run_status == "completed":
                incomplete_run = True
        elif missing_selected_cases and run_status == "completed":
            integrity_warnings.append(
                f"Claimed completed run has 0 measured records for selected case(s): {missing_selected_cases}"
            )
            integrity_reasons.append("missing_selected_cases")
            incomplete_run = True

    run_integrity_valid = len(integrity_reasons) == 0
    interference_reasons = detect_interference(measured_records)

    case_results: list[dict[str, Any]] = []
    interference_filtered_cases: list[dict[str, Any]] = []

    for case in manifest_cases:
        cid = str(case["id"])
        dup_list = list(duplicate_pairs_by_case.get(cid, []))
        if cid in invalid_warmup_cap_cases:
            dup_list.append(("warmup", 0))
        res, case_warnings = analyze_case(
            case=case,
            vm_by_pair=measured_by_case_backend[cid]["vm"],
            wam_by_pair=measured_by_case_backend[cid]["wam"],
            warmup_records=warmups_by_case.get(cid, []),
            interference_reasons=interference_reasons,
            bootstrap_seed=bootstrap_seed,
            bootstrap_resamples=bootstrap_resamples,
            margin_pct=margin_pct,
            exclude_interference=False,
            extra_vm_pairs=extra_pairs_by_case_backend[cid]["vm"],
            extra_wam_pairs=extra_pairs_by_case_backend[cid]["wam"],
            invalid_cap_vm_pairs=invalid_cap_by_case_backend[cid]["vm"],
            invalid_cap_wam_pairs=invalid_cap_by_case_backend[cid]["wam"],
            duplicate_pairs=dup_list,
            vm_seq_by_pair=seq_by_case_backend[cid]["vm"],
            wam_seq_by_pair=seq_by_case_backend[cid]["wam"],
            record_sequence_source=load_info.get("record_sequence_source"),
            run_integrity_valid=run_integrity_valid,
            selected_in_run=(cid in selected_id_set),
        )
        integrity_warnings.extend(case_warnings)
        case_results.append(res)

        if (
            res["backends"]["vm"]["interference_flagged_count"] > 0
            or res["backends"]["wam"]["interference_flagged_count"] > 0
        ):
            filtered_res, _ = analyze_case(
                case=case,
                vm_by_pair=measured_by_case_backend[cid]["vm"],
                wam_by_pair=measured_by_case_backend[cid]["wam"],
                warmup_records=warmups_by_case.get(cid, []),
                interference_reasons=interference_reasons,
                bootstrap_seed=bootstrap_seed,
                bootstrap_resamples=bootstrap_resamples,
                margin_pct=margin_pct,
                exclude_interference=True,
                extra_vm_pairs=extra_pairs_by_case_backend[cid]["vm"],
                extra_wam_pairs=extra_pairs_by_case_backend[cid]["wam"],
                invalid_cap_vm_pairs=invalid_cap_by_case_backend[cid]["vm"],
                invalid_cap_wam_pairs=invalid_cap_by_case_backend[cid]["wam"],
                duplicate_pairs=dup_list,
                vm_seq_by_pair=seq_by_case_backend[cid]["vm"],
                wam_seq_by_pair=seq_by_case_backend[cid]["wam"],
                record_sequence_source=load_info.get("record_sequence_source"),
                run_integrity_valid=run_integrity_valid,
                selected_in_run=(cid in selected_id_set),
            )
            interference_filtered_cases.append(filtered_res)

    # Strictly separate 10s primary matrix, 120s diagnostic matrix, and any other cap_s.
    cases_by_cap: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for res in case_results:
        cap_val = res["cap_s"]
        cap_key = f"{int(cap_val)}s" if float(cap_val).is_integer() else f"{cap_val}s"
        cases_by_cap[cap_key].append(res)

    summaries_by_cap = {
        cap_key: _summarize_cap_bucket(bucket)
        for cap_key, bucket in sorted(cases_by_cap.items(), key=lambda kv: float(kv[0][:-1]))
    }

    cases_10s = cases_by_cap.get("10s", [])
    summaries_10s_by_category: dict[str, Any] = {}
    if cases_10s:
        by_cat: dict[str, list[dict[str, Any]]] = defaultdict(list)
        for c in cases_10s:
            by_cat[c["category"]].append(c)
        for cat, items in sorted(by_cat.items()):
            summaries_10s_by_category[cat] = _summarize_cap_bucket(items)

    startup_case = next((c for c in case_results if c["case_id"] == "comp_c1_startup_empty"), None)
    startup_floor = None
    if startup_case is not None:
        vm_st = startup_case["backends"]["vm"]["correct_complete_stats"]["wall_s"]
        wam_st = startup_case["backends"]["wam"]["correct_complete_stats"]["wall_s"]
        startup_floor = {
            "case_id": "comp_c1_startup_empty",
            "vm_median_wall_s": vm_st["median"] if vm_st else None,
            "wam_median_wall_s": wam_st["median"] if wam_st else None,
        }

    total_invalid_wall = sum(len(c["paired_correct_complete"]["invalid_wall_pairs"]) for c in case_results)
    total_invalid_wall_backend = sum(
        c["backends"]["vm"]["invalid_wall_count"] + c["backends"]["wam"]["invalid_wall_count"]
        for c in case_results
    )
    interference_suppressed_cases = [
        c for c in case_results if c.get("confirmatory_labels_suppressed") is True
    ]
    interference_confirmatory_gate = {
        "replacement_blocks_supported": False,
        "replacement_support_reason": INTERFERENCE_REPLACEMENT_UNSUPPORTED_REASON,
        "suppressed_case_count": len(interference_suppressed_cases),
        "suppressed_case_ids": [c["case_id"] for c in interference_suppressed_cases],
        "flagged_block_count": sum(
            int(c["interference_gate"]["flagged_block_count"]) for c in interference_suppressed_cases
        ),
        "missing_replacement_support_case_count": sum(
            1 for c in interference_suppressed_cases if c["interference_gate"]["missing_replacement_support"]
        ),
        "policy": (
            "Any interference_suspected pair in a cell without documented valid replacement blocks prevents "
            "confirmatory vm_advantage/wam_advantage/equivalent_within_margin labels; estimates remain "
            "provisional/descriptive."
        ),
    }

    return {
        "schema_version": "analyze_results-v1",
        "report_stage": "intermediate",
        "generated_at_utc": generated_at_utc or datetime.now(timezone.utc).isoformat(),
        "integrity_status": {
            "valid": run_integrity_valid,
            "incomplete_run": incomplete_run,
            "tail_truncated": load_info["tail_truncated"],
            "selection_is_subset": selection_is_subset,
            "run_status": run_status,
            "completed_samples_reported": run_meta.get("completed_samples") if run_meta else None,
            "actual_total_records": len(records),
            "missing_selected_case_ids": missing_selected_cases,
            "reasons": sorted(set(integrity_reasons)),
            "cases_integrity_invalid": sum(1 for c in case_results if not c["case_integrity_valid"]),
        },
        "provenance": {
            "protocol_version": manifest_protocol,
            "run_metadata_protocol_version": run_meta.get("protocol_version") if run_meta else None,
            "manifest_path": str(manifest_file),
            "manifest_sha256": manifest_sha,
            "results_path": str(actual_results_file),
            "results_sha256": load_info["parsed_sha256"],
            "results_parsed_sha256": load_info["parsed_sha256"],
            "results_file_sha256": load_info["file_sha256"],
            "results_parsed_bytes": load_info["parsed_bytes"],
            "results_file_bytes": load_info["file_bytes"],
            "results_tail_truncated": load_info["tail_truncated"],
            "run_status": run_status,
            "binary_sha256": run_meta.get("binary_sha256") if run_meta else None,
            "manifest_binary_sha256": manifest_bin_sha,
            "selected_case_ids": sorted(selected_id_set) if selection_is_subset else (run_meta.get("selected_case_ids") if run_meta else None),
            "pins": pins,
            "run_metadata": run_meta,
        },
        "methodology": {
            "warmup_exclusion": "All records with is_warmup=True, pair=0, or sample_kind in ('warmup', 'session_warmup') are excluded from descriptive statistics and paired ratios.",
            "paired_completeness_rule": "Paired runtime ratios (vm_wall_s / wam_wall_s) are computed strictly over declared measured pairs (1 <= pair <= expected_pairs) where both VM and WAM match case cap_s, have ok=True, verdict='PASS', timed_out=False, and positive finite wall_s.",
            "backend_stats_rule": "Per-backend medians and dispersion (IQR, MAD, min, max, mean, stdev, CV%) are computed over that backend's correct complete (PASS) measured samples with valid positive finite wall_s only; FAIL, TIMEOUT, CRASH, and invalid wall_s exclusions are reported separately.",
            "bootstrap_method": "Percentile 95% confidence interval (Type-7 linear interpolation at 2.5% and 97.5%) via resampling independent 2-pair balanced blocks (block_id = (pair - 1) // 2) with replacement.",
            "bootstrap_resamples": bootstrap_resamples,
            "bootstrap_seed": bootstrap_seed,
            "per_case_seed_derivation": "SHA-256(f'{bootstrap_seed}:{case_id}:{mode}')[:8] big-endian uint64.",
            "practical_margin_pct": margin_pct,
            "practical_equivalence_band": [round(1.0 - margin_pct / 100.0, 6), round(1.0 + margin_pct / 100.0, 6)],
            "cap_separation": "10s primary matrix and 120s diagnostic cells are analyzed and summarized strictly separately.",
            "execution_order_derivation": EXECUTION_ORDER_LIMITATION,
            "interference_confirmatory_label_policy": (
                "Per PROTOCOL.md 3.4, any cell containing an interference_suspected pair and lacking documented valid "
                "replacement blocks cannot receive confirmatory vm_advantage, wam_advantage, or equivalent_within_margin "
                "labels. Its paired estimates are retained as provisional/descriptive, and the affected flagged block "
                "counts plus the missing replacement support are reported."
            ),
            "replacement_blocks_policy": (
                "Protocol replacement blocks (PROTOCOL.md 3.4.4 appended balanced 2-pair blocks beyond 1..expected_pairs) "
                "are NOT supported by this analyzer and are never silently substituted; any records with pair > expected_pairs "
                "are treated as undeclared extra pairs and excluded, and interference sensitivity only drops flagged pairs descriptively."
            ),
            "confirmatory_sample_floor": {
                "min_paired_correct": MIN_CONFIRMATORY_PAIRS,
                "min_blocks": MIN_CONFIRMATORY_BLOCKS,
                "require_complete_2pair_blocks": True,
            },
            "small_sample_disclosures": [
                "Frozen primary 10s matrix requires N=10 paired PASS samples across 5 complete 2-pair blocks for confirmatory conclusions; cells with fewer pairs or blocks are downgraded to preliminary_small_sample or incomplete_or_failed.",
                "Main 10s matrix (N=10, 5 balanced 2-pair blocks) has 5^5=3125 ordered block resamples (126 unique multisets), quantizing 2.5%/97.5% percentile tails.",
                "Diagnostic 120s cells (N=3, 2 blocks: 1x2-pair + 1x1-pair) have only 2^2=4 ordered block resamples (3 unique multisets) and are strictly exploratory.",
                "Incomplete bootstrap blocks (size != 2 from odd pair counts or missing/failed pairs) carry unequal resample weights and break 2-pair order balance.",
                "Wholly absent bootstrap blocks (where both pairs of a 2-pair block are missing/failed/excluded) are omitted from bootstrap draws, reducing effective n_blocks below expected_n_blocks.",
                "Protocol replacement blocks (PROTOCOL.md 3.4.4) are unsupported; extra pairs outside 1..expected_pairs are excluded rather than substituted.",
                "Any interference_suspected pair in a cell without documented valid replacement blocks suppresses confirmatory advantage/equivalence labels; estimates remain provisional/descriptive and flagged block counts are disclosed.",
                EXECUTION_ORDER_LIMITATION,
                "Component cases (20 cells) are exploratory with unadjusted per-cell 95% intervals.",
                f"Short invocations (<{int(SHORT_CASE_WALL_S * 1000)}ms) reflect process launch, dynamic linking, and runtime initialization overhead.",
            ],
        },
        "record_accounting": {
            "total_input_records": len(records),
            "measured_records": len(measured_records),
            "per_case_warmup_records_excluded": sum(len(v) for v in warmups_by_case.values()),
            "session_warmup_records_excluded": len(session_warmups),
            "unknown_case_records": unknown_case_records,
            "unselected_case_records": unselected_case_records,
            "unknown_backend_records": unknown_backend_records,
            "invalid_pair_records": invalid_pair_records,
            "invalid_cap_records_excluded": invalid_cap_records,
            "undeclared_extra_pair_records_excluded": extra_pair_records,
            "invalid_wall_paired_exclusions": total_invalid_wall,
            "invalid_wall_backend_samples": total_invalid_wall_backend,
            "interference_flagged_records": len(interference_reasons),
        },
        "integrity_warnings": integrity_warnings,
        "startup_floor": startup_floor,
        "summaries_by_cap": summaries_by_cap,
        "summaries_10s_by_category": summaries_10s_by_category,
        "cases_by_cap": cases_by_cap,
        "interference_confirmatory_gate": interference_confirmatory_gate,
        "interference_filtered_sensitivity": {
            "triggered": len(interference_filtered_cases) > 0,
            "descriptive_only": True,
            "replacement_blocks_supported": False,
            "disclaimer": (
                "Post-hoc descriptive sensitivity view after excluding interference-flagged pairs without replacement; "
                "protocol replacement blocks (PROTOCOL.md 3.4.4) are unsupported and not silently substituted. "
                "Not a primary or confirmatory conclusion."
            ),
            "flagged_case_count": len(interference_filtered_cases),
            "cases": interference_filtered_cases,
        },
    }


def _fmt_num(val: float | None, digits: int = 4) -> str:
    if val is None:
        return "—"
    return f"{val:.{digits}f}"


def _fmt_stat(stat: dict[str, Any] | None, digits: int = 4) -> str:
    if not stat:
        return "—"
    return f"{stat['median']:.{digits}f} ({stat['iqr']:.{digits}f})"


def _fmt_rss(stat: dict[str, Any] | None) -> str:
    if not stat:
        return "—"
    return f"{int(round(stat['median']))} ({int(round(stat['iqr']))})"


def _fmt_ratio_ci(c: dict[str, Any]) -> str:
    pcc = c["paired_correct_complete"]
    r_stat = pcc["wall_ratio_vm_over_wam"]
    ci = pcc["bootstrap_95_ci"]
    if not r_stat:
        return "—"
    med = f"{r_stat['median']:.4f}"
    if ci["computable"]:
        return f"{med} [{ci['ci95_low']:.4f}, {ci['ci95_high']:.4f}]"
    return f"{med} [CI n/a]"


def _render_case_table(cases: list[dict[str, Any]], *, last_col_header: str = "Conclusion") -> list[str]:
    """Render a compact Markdown table for a list of analyzed cases."""
    lines = [
        f"| Case ID | Group | Paired/Exp | VM P/F/T/C/M | WAM P/F/T/C/M | VM Wall Med (IQR) s | WAM Wall Med (IQR) s | VM RSS Med (IQR) KiB | WAM RSS Med (IQR) KiB | Paired Ratio VM/WAM [95% CI] | {last_col_header} |",
        "| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |",
    ]
    for c in cases:
        vm = c["backends"]["vm"]
        wam = c["backends"]["wam"]
        pcc = c["paired_correct_complete"]
        vm_pftcm = f"{vm['pass_count']}/{vm['fail_count']}/{vm['timeout_count']}/{vm['crash_count']}/{vm['missing_count']}"
        wam_pftcm = f"{wam['pass_count']}/{wam['fail_count']}/{wam['timeout_count']}/{wam['crash_count']}/{wam['missing_count']}"
        vm_w = _fmt_stat(vm["correct_complete_stats"]["wall_s"])
        wam_w = _fmt_stat(wam["correct_complete_stats"]["wall_s"])
        vm_r = _fmt_rss(vm["correct_complete_stats"]["rss_kib"])
        wam_r = _fmt_rss(wam["correct_complete_stats"]["rss_kib"])
        ratio_ci = _fmt_ratio_ci(c)
        lines.append(
            f"| `{c['case_id']}` | `{c['group']}` | {pcc['count']}/{c['expected_pairs']} | "
            f"{vm_pftcm} | {wam_pftcm} | {vm_w} | {wam_w} | {vm_r} | {wam_r} | {ratio_ci} | `{c['conclusion']}` |"
        )
    return lines


def render_markdown(analysis: dict[str, Any]) -> str:
    """Render human-readable intermediate Markdown report from the descriptive analysis dictionary."""
    prov = analysis["provenance"]
    meth = analysis["methodology"]
    acc = analysis["record_accounting"]
    integ = analysis.get("integrity_status") or {}
    pins = prov.get("pins", {})
    run_meta = prov.get("run_metadata") or {}
    band = meth["practical_equivalence_band"]

    results_hash_str = f"`sha256:{prov.get('results_sha256')}` ({prov.get('results_parsed_bytes', '?')} parsed bytes)"
    if prov.get("results_tail_truncated"):
        results_hash_str += (
            f" — **TRUNCATED TAIL SKIPPED** (on-disk file `sha256:{prov.get('results_file_sha256')}`, "
            f"{prov.get('results_file_bytes', '?')} bytes)"
        )

    sel_ids = prov.get("selected_case_ids")
    sel_desc = f"{len(sel_ids)} case(s)" if isinstance(sel_ids, list) else "unknown/missing"
    if integ.get("selection_is_subset"):
        sel_desc += " (partial manifest subset)"

    lines: list[str] = [
        "# [INTERMEDIATE] VM vs WAM Benchmark Analysis (Ticket 63 / 64 / 67)",
        "",
        "> **Status: INTERMEDIATE ANALYSIS** — Machine-generated descriptive report from `analyze_results.py`. "
        "Verify run completion, provenance integrity, and per-cell caveats before treating any cell as final.",
        "",
    ]
    if not integ.get("valid", True) or integ.get("incomplete_run", False):
        lines.extend([
            f"> **WARNING — INTEGRITY / COMPLETENESS CHECK FAILED** (`reasons={integ.get('reasons', [])}`): "
            "Conclusions are conservatively downgraded (`inconclusive_integrity_invalid` / `incomplete_or_failed`) and must NOT be interpreted as final advantage claims.",
            "",
        ])

    lines.extend([
        "## 1. Provenance & Methodology",
        "",
        "- **Report Status:** Intermediate",
        f"- **Run Status:** `{prov.get('run_status')}` | **Integrity Valid:** `{integ.get('valid')}`",
        f"- **Protocol version:** `{prov.get('protocol_version')}` (run metadata: `{prov.get('run_metadata_protocol_version')}`)",
        f"- **Manifest:** `{prov.get('manifest_path')}` (`sha256:{prov.get('manifest_sha256')}`)",
        f"- **Results:** `{prov.get('results_path')}` ({results_hash_str})",
        f"- **Binary SHA-256:** `{prov.get('binary_sha256') or 'missing'}` (manifest pin: `{prov.get('manifest_binary_sha256') or 'unset'}`)",
        f"- **Selected cases:** {sel_desc}",
        f"- **App / WAM-Core / MORK revisions:** `{pins.get('app_rev', 'n/a')}` / `{pins.get('wam_core_rev', 'n/a')}` / `{pins.get('mork_rev', 'n/a')}`",
        f"- **Scaling governor / CPU affinity:** `{run_meta.get('scaling_governor', 'unknown')}` / `{run_meta.get('cpu_affinity', pins.get('cpu_affinity', 'unknown'))}`",
        f"- **Analysis generated (UTC):** `{analysis['generated_at_utc']}`",
        f"- **Record accounting:** {acc['total_input_records']} total records "
        f"({acc['measured_records']} measured, {acc['per_case_warmup_records_excluded']} per-case warmup excluded, "
        f"{acc['session_warmup_records_excluded']} session warmup excluded, "
        f"{acc['interference_flagged_records']} interference-flagged, "
        f"{acc.get('undeclared_extra_pair_records_excluded', 0)} undeclared extra pairs excluded, "
        f"{acc.get('invalid_cap_records_excluded', 0)} invalid-cap records excluded, "
        f"{acc.get('invalid_wall_paired_exclusions', 0)} paired invalid-wall exclusions).",
        "",
        "### Statistical Method & Practical Threshold",
        "",
        f"- **Ratio definition:** Paired `VM / WAM` wall-time ratio (`< {band[0]:.2f}` indicates VM is faster; `> {band[1]:.2f}` indicates WAM is faster), computed **only** over declared paired measured invocations (`1 <= pair <= expected_pairs`, `is_warmup = false`, matching `cap_s`) where **both** backends achieved `PASS` (`ok = true`, `timed_out = false`, positive finite `wall_s`).",
        f"- **Per-backend metrics:** Wall/CPU/RSS medians and IQRs are computed over each backend's correct complete (`PASS`) samples with valid positive finite `wall_s` only; `FAIL`, `TIMEOUT`, `CRASH`, `MISSING`, and invalid `wall_s` exclusions are reported separately.",
        f"- **Bootstrap 95% CI:** Paired-block percentile bootstrap (`B = {meth['bootstrap_resamples']}` resamples, base seed `{meth['bootstrap_seed']}`, per-case SHA-256-derived seed) resampling independent 2-pair balanced blocks `(pair - 1) // 2` with replacement (Type-7 linear interpolation at 2.5% and 97.5%). Frozen primary confirmatory floor requires `10` pairs and `5` complete 2-pair blocks.",
        f"- **Execution order & limitations:** Actual execution order is derived from input record sequence when available and cross-checked against `order_mode` and manifest `order_schedule`. Limitation: {meth.get('execution_order_derivation', EXECUTION_ORDER_LIMITATION)}",
        f"- **Interference confirmatory-label gate:** {meth.get('interference_confirmatory_label_policy', '')}",
        f"- **Replacement blocks:** Unsupported (`protocol_version` 64-v2 replacement blocks are never silently substituted; pairs outside `1..expected_pairs` are excluded as undeclared extra pairs).",
        f"- **Practical equivalence band:** `±{meth['practical_margin_pct']}%` around `1.0` -> `[{band[0]:.4f}, {band[1]:.4f}]`.",
        "",
        "### Small-Sample & Validity Caveats",
        "",
    ])
    for disc in meth["small_sample_disclosures"]:
        lines.append(f"- {disc}")

    if analysis["startup_floor"] is not None:
        sf = analysis["startup_floor"]
        lines.append(
            f"- **Measured startup floor (`{sf['case_id']}`):** "
            f"VM median `{_fmt_num(sf['vm_median_wall_s'])}s`, WAM median `{_fmt_num(sf['wam_median_wall_s'])}s`."
        )

    if analysis["integrity_warnings"]:
        lines.extend(["", "### Integrity Warnings", ""])
        for w in analysis["integrity_warnings"]:
            lines.append(f"- {w}")

    lines.extend(["", "## 2. Rollup by Timeout Cap (10s vs 120s Strictly Separate)", ""])
    lines.extend([
        "| Cap Bucket | Cases | Both Full PASS | Integrity Invalid | Paired PASS Samples | VM P/F/T/C/M | WAM P/F/T/C/M | Flagged Interference | Flagged Blocks | Confirmatory Suppressed | Conclusions |",
        "| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |",
    ])
    for cap_key, s in analysis["summaries_by_cap"].items():
        vm_s = f"{s['vm_pass']}/{s['vm_fail']}/{s['vm_timeout']}/{s['vm_crash']}/{s['vm_missing']}"
        wam_s = f"{s['wam_pass']}/{s['wam_fail']}/{s['wam_timeout']}/{s['wam_crash']}/{s['wam_missing']}"
        conc_str = ", ".join(f"{k}: {v}" for k, v in s["by_conclusion"].items())
        lines.append(
            f"| `{cap_key}` | {s['cases']} | {s['cases_both_full_pass']} | {s.get('cases_integrity_invalid', 0)} | {s['paired_correct_complete']} | "
            f"{vm_s} | {wam_s} | {s['interference_flagged_samples']} | {s.get('interference_flagged_blocks', 0)} | "
            f"{s.get('cases_with_interference_confirmatory_suppressed', 0)} | {conc_str} |"
        )

    # 10s primary sections by category
    cases_10s = analysis["cases_by_cap"].get("10s", [])
    if cases_10s:
        lines.extend(["", "## 3. Primary 10s-Cap Matrix", ""])
        cat_order = ["workload", "workload_golden", "component", "edge"]
        seen_cats = set()
        for cat in cat_order + sorted({c["category"] for c in cases_10s} - set(cat_order)):
            if cat in seen_cats:
                continue
            subset = [c for c in cases_10s if c["category"] == cat]
            if not subset:
                continue
            seen_cats.add(cat)
            lines.append(f"### 3.{len(seen_cats)} Category: `{cat}` ({len(subset)} cases)")
            lines.append("")
            if cat == "component":
                lines.append("> Note: Component cells are exploratory (Ticket 67); 95% intervals are unadjusted across 20 cells.")
                lines.append("")
            lines.extend(_render_case_table(subset))
            lines.append("")

    # 120s diagnostic section strictly separate
    cases_120s = analysis["cases_by_cap"].get("120s", [])
    if cases_120s:
        lines.extend([
            "## 4. Separate 120s Diagnostic Cap (`diagnostic_120s`)",
            "",
            "> **Small-sample caveat:** 120s diagnostic cells use `N = 3` pairs (2 blocks: one 2-pair block + one 1-pair block -> only 4 distinct ordered block-bootstrap draws). Kept strictly separate from the 10s primary matrix and treated as exploratory.",
            "",
        ])
        lines.extend(_render_case_table(cases_120s))
        lines.append("")

    # Any other non-10s/non-120s buckets (e.g. custom manifests)
    for cap_key, bucket in analysis["cases_by_cap"].items():
        if cap_key in ("10s", "120s"):
            continue
        lines.extend([f"## Cap Bucket `{cap_key}`", ""])
        lines.extend(_render_case_table(bucket))
        lines.append("")

    # Failures, Timeouts, Crashes, Missing Samples, and Invalid Exclusions
    all_cases = [c for bucket in analysis["cases_by_cap"].values() for c in bucket]
    non_clean = [
        c for c in all_cases
        if (
            c.get("selected_in_run", True)
            or c["backends"]["vm"]["measured_count"] > 0
            or c["backends"]["wam"]["measured_count"] > 0
            or not c.get("case_integrity_valid", True)
        )
        and (
            c["backends"]["vm"]["fail_count"]
            + c["backends"]["vm"]["timeout_count"]
            + c["backends"]["vm"]["crash_count"]
            + c["backends"]["vm"]["missing_count"]
            + c["backends"]["vm"]["invalid_wall_count"]
            + c["backends"]["vm"]["extra_pair_count"]
            + c["backends"]["vm"]["invalid_cap_count"]
            + c["backends"]["wam"]["fail_count"]
            + c["backends"]["wam"]["timeout_count"]
            + c["backends"]["wam"]["crash_count"]
            + c["backends"]["wam"]["missing_count"]
            + c["backends"]["wam"]["invalid_wall_count"]
            + c["backends"]["wam"]["extra_pair_count"]
            + c["backends"]["wam"]["invalid_cap_count"]
            + len(c["paired_correct_complete"]["unpaired_pairs"])
            + len(c["paired_correct_complete"].get("excluded_invalid_cap_pairs", []))
            + len(c["paired_correct_complete"]["invalid_wall_pairs"])
            + (0 if c.get("case_integrity_valid", True) else 1)
        ) > 0
    ]
    lines.extend(["## 5. Correctness Failures, Timeouts, Crashes, and Missing Samples", ""])
    if not non_clean:
        if integ.get("selection_is_subset"):
            lines.append("All selected cases completed with 100% PASS, zero missing/unpaired records, and zero invalid exclusions (unselected cases omitted).")
        else:
            lines.append("All cases completed with 100% PASS, zero missing/unpaired records, and zero invalid exclusions.")
    else:
        lines.extend([
            "| Case ID | Cap | VM P/F/T/C/M | WAM P/F/T/C/M | Unpaired | Sample Failure / Timeout / Crash / Exclusion Detail |",
            "| --- | --- | --- | --- | --- | --- |",
        ])
        for c in non_clean:
            vm = c["backends"]["vm"]
            wam = c["backends"]["wam"]
            vm_pftcm = f"{vm['pass_count']}/{vm['fail_count']}/{vm['timeout_count']}/{vm['crash_count']}/{vm['missing_count']}"
            wam_pftcm = f"{wam['pass_count']}/{wam['fail_count']}/{wam['timeout_count']}/{wam['crash_count']}/{wam['missing_count']}"
            details: list[str] = []
            for bname, b in (("vm", vm), ("wam", wam)):
                for ex in b["non_pass_examples"][:2]:
                    details.append(f"{bname} p{ex['pair']} {ex['verdict']} (rc={ex['exit_code']}): {ex['detail'][:80]}")
                if b["missing_pairs"]:
                    details.append(f"{bname} missing pairs {b['missing_pairs']}")
                if b["invalid_wall_pairs"]:
                    details.append(f"{bname} invalid wall_s pairs {b['invalid_wall_pairs']}")
                if b["extra_pairs"]:
                    details.append(f"{bname} undeclared extra pairs {b['extra_pairs']}")
                if b["invalid_cap_pairs"]:
                    details.append(f"{bname} invalid cap_s pairs {b['invalid_cap_pairs']}")
            if c["paired_correct_complete"].get("excluded_invalid_cap_pairs"):
                details.append(f"paired invalid cap_s exclusions {c['paired_correct_complete']['excluded_invalid_cap_pairs']}")
            if c["paired_correct_complete"]["invalid_wall_pairs"]:
                details.append(f"paired invalid wall_s exclusions {c['paired_correct_complete']['invalid_wall_pairs']}")
            ci_obj = c["paired_correct_complete"]["bootstrap_95_ci"]
            if c.get("selected_in_run", True) and ci_obj.get("has_absent_blocks"):
                details.append(f"absent bootstrap blocks {ci_obj['absent_block_ids']}")
            if not c["schedule_validation"]["valid"]:
                details.append(f"schedule error: {c['schedule_validation']['errors'][0][:80]}")
            detail_str = "; ".join(details).replace("|", "\\|") if details else "—"
            lines.append(
                f"| `{c['case_id']}` | {int(c['cap_s'])}s | {vm_pftcm} | {wam_pftcm} | "
                f"{len(c['paired_correct_complete']['unpaired_pairs'])} | {detail_str} |"
            )
    lines.append("")

    # Interference confirmatory-label gate and sensitivity disclosure
    sens = analysis["interference_filtered_sensitivity"]
    all_cases_flat = [c for bucket in analysis["cases_by_cap"].values() for c in bucket]
    flagged_primary = [
        c for c in all_cases_flat
        if (c.get("interference_gate") or {}).get("confirmatory_label_suppressed")
    ]
    if sens["triggered"] or flagged_primary:
        lines.extend([
            "## 6. Interference-Filtered Sensitivity Disclosure",
            "",
        ])
        if flagged_primary:
            gate_summary = analysis.get("interference_confirmatory_gate") or {}
            lines.extend([
                "### 6.1 Confirmatory-Label Gate (Primary Estimates Retained as Provisional/Descriptive)",
                "",
                "> **Confirmatory labels suppressed:** Cells below contain interference_suspected pair(s) and have no documented "
                "valid replacement blocks. Per PROTOCOL.md 3.4, `vm_advantage`, `wam_advantage`, and `equivalent_within_margin` "
                "labels are not permitted; paired estimates remain provisional/descriptive and are retained here for transparency.",
                "",
                f"**Gate summary:** {gate_summary.get('suppressed_case_count', len(flagged_primary))} affected cell(s), "
                f"{gate_summary.get('flagged_block_count', sum(c['interference_gate']['flagged_block_count'] for c in flagged_primary))} "
                f"flagged block(s), replacement blocks supported: `{gate_summary.get('replacement_blocks_supported', False)}`.",
                "",
                "| Case ID | Cap | Flagged Pairs | Flagged Blocks / Expected | Replacement Blocks | Paired PASS Retained | Conclusion |",
                "| --- | --- | --- | --- | --- | --- | --- |",
            ])
            for c in flagged_primary:
                gate = c["interference_gate"]
                flagged_pairs_str = ", ".join(str(p) for p in gate["flagged_pairs"]) or "—"
                lines.append(
                    f"| `{c['case_id']}` | {int(c['cap_s'])}s | {flagged_pairs_str} | "
                    f"{gate['flagged_block_count']}/{gate['expected_block_count']} | unsupported | "
                    f"{c['paired_correct_complete']['count']}/{c['expected_pairs']} | `{c['conclusion']}` |"
                )
            lines.append("")
        if sens["triggered"]:
            lines.extend([
                "### 6.2 Interference-Filtered Sensitivity (Non-Confirmatory)",
                "",
                "> **Descriptive sensitivity view only (non-confirmatory):** Flagged samples are preserved in primary totals above. "
                "The table below reports post-hoc descriptive statistics after excluding pairs with `interference_suspected` without replacement; "
                "protocol replacement blocks (PROTOCOL.md 3.4.4) are **unsupported** and not silently substituted. Do not treat as a primary or confirmatory verdict.",
                "",
            ])
            lines.extend(_render_case_table(sens["cases"], last_col_header="Descriptive Sensitivity Summary"))
            for sc in sens["cases"]:
                sc_ci = sc["paired_correct_complete"]["bootstrap_95_ci"]
                if sc_ci.get("has_absent_blocks") or sc_ci.get("has_incomplete_blocks"):
                    lines.append(
                        f"- `{sc['case_id']}` sensitivity bootstrap coverage: "
                        f"`{sc_ci['n_blocks']}/{sc_ci['expected_n_blocks']}` block(s) "
                        f"(absent={sc_ci['absent_block_ids']}, block_sizes={sc_ci['block_sizes']})."
                    )
            lines.append("")
        else:
            lines.append("")

    return "\n".join(lines)


def write_outputs(analysis: dict[str, Any], output_dir: Path) -> tuple[Path, Path]:
    """Write `analysis.json` and `ANALYSIS.md` into a newly created `output_dir`."""
    out_dir = output_dir.resolve()
    if out_dir.exists():
        raise SystemExit(f"Refusing to overwrite existing output directory: {out_dir}")
    out_dir.mkdir(parents=True)

    json_path = out_dir / "analysis.json"
    md_path = out_dir / "ANALYSIS.md"
    json_path.write_text(json.dumps(analysis, indent=2) + "\n", encoding="utf-8")
    md_path.write_text(render_markdown(analysis), encoding="utf-8")
    return json_path, md_path


def _make_synthetic_case(
    cid: str,
    *,
    category: str = "workload",
    group: str = "compute",
    cap_s: int = 10,
    pairs: int = 10,
    order_schedule: list[str] | None = None,
) -> dict[str, Any]:
    sched = (
        list(order_schedule)
        if order_schedule is not None
        else ["vm-first" if (i % 2 == 0) else "wam-first" for i in range(pairs)]
    )
    return {
        "id": cid,
        "group": group,
        "category": category,
        "cap_s": cap_s,
        "pairs": pairs,
        "order_schedule": sched,
        "oracle_kind": "exact_scalar",
        "notes": "synthetic",
    }


def _make_synthetic_sample(
    *,
    case_id: str,
    group: str = "compute",
    category: str = "workload",
    pair: int,
    backend: str,
    wall_s: float,
    cpu_s: float | None = None,
    rss_kib: int = 12000,
    verdict: str = "PASS",
    ok: bool = True,
    timed_out: bool = False,
    exit_code: int = 0,
    cap_s: int = 10,
    is_warmup: bool = False,
    sample_kind: str = "measured",
    order_mode: str = "vm-first",
    loadavg_1m_pre: float = 0.25,
    detail: str = "ok",
) -> dict[str, Any]:
    c_val = wall_s * 0.95 if cpu_s is None else cpu_s
    return {
        "case_id": case_id,
        "group": group,
        "category": category,
        "pair": pair,
        "order_mode": order_mode,
        "backend": backend,
        "cap_s": cap_s,
        "exit_code": exit_code,
        "timed_out": timed_out,
        "termination_signal": "SIGTERM" if timed_out else None,
        "verdict": verdict,
        "ok": ok,
        "is_warmup": is_warmup,
        "sample_kind": sample_kind,
        "wall_s": wall_s,
        "user_s": c_val * 0.8,
        "sys_s": c_val * 0.2,
        "cpu_s": c_val,
        "rss_kib": rss_kib,
        "loadavg_1m_pre": loadavg_1m_pre,
        "detail": detail,
    }


def run_self_test() -> int:
    """Execute synthetic end-to-end verification tests with known values, failures, timeouts, crashes, and missing data."""
    checks: list[tuple[str, bool, str]] = []

    def check(name: str, cond: bool, msg: str = "") -> None:
        checks.append((name, bool(cond), msg))

    with tempfile.TemporaryDirectory(prefix="analyze_results_selftest_") as tmp:
        root = Path(tmp)
        cases = [
            _make_synthetic_case("c_vm_faster", pairs=10, cap_s=10),
            _make_synthetic_case("c_wam_faster", pairs=10, cap_s=10),
            _make_synthetic_case("c_equiv", pairs=10, cap_s=10),
            _make_synthetic_case("c_inconclusive", pairs=10, cap_s=10),
            _make_synthetic_case("c_mixed_failures", pairs=10, cap_s=10),
            _make_synthetic_case("c_missing_unpaired", pairs=10, cap_s=10),
            _make_synthetic_case("c_one_sided_timeout", pairs=10, cap_s=10),
            _make_synthetic_case("c_interference", pairs=10, cap_s=10),
            _make_synthetic_case("c_diag_120", category="diagnostic_120s", group="scaling", cap_s=120, pairs=3),
        ]
        manifest = {
            "protocol_version": "64-v2",
            "manifest_seed": 20261208,
            "schedule_seed": 640632026,
            "main_pairs": 10,
            "diag_pairs": 3,
            "practical_diff_threshold_pct": 5.0,
            "pins": {"app_rev": "deadbeef", "release_binary_sha256": "abc123"},
            "cases": cases,
        }
        manifest_path = root / "manifest.json"
        manifest_path.write_text(json.dumps(manifest), encoding="utf-8")

        records: list[dict[str, Any]] = []
        # Session warmup + per-case warmups with extreme bogus times/failures that MUST be excluded.
        records.append(
            _make_synthetic_sample(
                case_id="c_vm_faster",
                pair=0,
                backend="vm",
                wall_s=99.0,
                verdict="FAIL",
                ok=False,
                is_warmup=True,
                sample_kind="session_warmup",
                order_mode="warmup",
            )
        )
        for c in cases:
            for b in ("vm", "wam"):
                records.append(
                    _make_synthetic_sample(
                        case_id=c["id"],
                        category=c["category"],
                        group=c["group"],
                        cap_s=c["cap_s"],
                        pair=0,
                        backend=b,
                        wall_s=88.0,
                        verdict="TIMEOUT",
                        ok=False,
                        timed_out=True,
                        is_warmup=True,
                        sample_kind="warmup",
                        order_mode="warmup",
                    )
                )

        def add_pair(cid: str, p: int, vm_w: float, wam_w: float, **kw: Any) -> None:
            mode = "vm-first" if p % 2 == 1 else "wam-first"
            cat = kw.pop("category", "workload")
            grp = kw.pop("group", "compute")
            cap = kw.pop("cap_s", 10)
            pair_order = ("vm", "wam") if mode == "vm-first" else ("wam", "vm")
            for b in pair_order:
                records.append(
                    _make_synthetic_sample(
                        case_id=cid,
                        pair=p,
                        backend=b,
                        wall_s=vm_w if b == "vm" else wam_w,
                        order_mode=mode,
                        category=cat,
                        group=grp,
                        cap_s=cap,
                        **kw,
                    )
                )

        # 1. VM faster: exact known VM=0.5s, WAM=1.0s => ratio=0.500000
        for p in range(1, 11):
            add_pair("c_vm_faster", p, 0.50 + 0.001 * (p % 3), 1.00)

        # 2. WAM faster: VM=2.0s, WAM=1.0s => ratio=2.0
        for p in range(1, 11):
            add_pair("c_wam_faster", p, 2.00 + 0.002 * (p % 3), 1.00)

        # 3. Equivalent within [0.95, 1.05]: ratio in [0.99, 1.02]
        for p in range(1, 11):
            add_pair("c_equiv", p, 1.00 + 0.01 * ((p % 3) - 1), 1.00)

        # 4. Inconclusive overlapping margin: blocks alternate between ~0.85 and ~1.15
        for p in range(1, 11):
            r = 0.85 if ((p - 1) // 2) % 2 == 0 else 1.15
            add_pair("c_inconclusive", p, r, 1.00)

        # 5. Mixed failures:
        # pair 1: VM=PASS, WAM=FAIL (0.001s wrong answer)
        # pair 2: VM=TIMEOUT (10.0s), WAM=PASS
        # pair 3: VM=PASS, WAM=CRASH (exit=-6)
        # pairs 4..10: both PASS with exact VM=0.6s, WAM=0.3s => ratio=2.0 (7 valid pairs)
        records.append(_make_synthetic_sample(case_id="c_mixed_failures", pair=1, backend="vm", wall_s=0.4, order_mode="vm-first"))
        records.append(_make_synthetic_sample(case_id="c_mixed_failures", pair=1, backend="wam", wall_s=0.001, verdict="FAIL", ok=False, detail="wrong answer", order_mode="vm-first"))
        records.append(_make_synthetic_sample(case_id="c_mixed_failures", pair=2, backend="wam", wall_s=0.3, order_mode="wam-first"))
        records.append(_make_synthetic_sample(case_id="c_mixed_failures", pair=2, backend="vm", wall_s=10.0, verdict="TIMEOUT", ok=False, timed_out=True, exit_code=-15, detail="deadline", order_mode="wam-first"))
        records.append(_make_synthetic_sample(case_id="c_mixed_failures", pair=3, backend="vm", wall_s=0.5, order_mode="vm-first"))
        records.append(_make_synthetic_sample(case_id="c_mixed_failures", pair=3, backend="wam", wall_s=0.2, verdict="CRASH", ok=False, exit_code=-6, detail="SIGABRT", order_mode="vm-first"))
        for p in range(4, 11):
            add_pair("c_mixed_failures", p, 0.60, 0.30)

        # 6. Missing / unpaired: pairs 1..5 paired PASS (VM=0.2, WAM=0.4 => ratio=0.5), pair 6 VM only, pairs 7..10 missing
        for p in range(1, 6):
            add_pair("c_missing_unpaired", p, 0.20, 0.40)
        records.append(_make_synthetic_sample(case_id="c_missing_unpaired", pair=6, backend="vm", wall_s=0.20, order_mode="wam-first"))

        # 7. One-sided timeout: VM passes all 10 (0.5s), WAM times out all 10 (10.0s)
        for p in range(1, 11):
            mode = "vm-first" if p % 2 == 1 else "wam-first"
            for b in (("vm", "wam") if mode == "vm-first" else ("wam", "vm")):
                if b == "vm":
                    records.append(_make_synthetic_sample(case_id="c_one_sided_timeout", pair=p, backend="vm", wall_s=0.50, order_mode=mode))
                else:
                    records.append(_make_synthetic_sample(case_id="c_one_sided_timeout", pair=p, backend="wam", wall_s=10.0, verdict="TIMEOUT", ok=False, timed_out=True, exit_code=-15, order_mode=mode))

        # 8. Interference: pairs 1..8 clean (VM=0.5, WAM=1.0), pairs 9..10 VM has loadavg=3.5 and inflated wall=2.5s
        for p in range(1, 9):
            add_pair("c_interference", p, 0.50, 1.00)
        for p in (9, 10):
            mode = "vm-first" if p % 2 == 1 else "wam-first"
            for b in (("vm", "wam") if mode == "vm-first" else ("wam", "vm")):
                if b == "vm":
                    records.append(_make_synthetic_sample(case_id="c_interference", pair=p, backend="vm", wall_s=2.50, cpu_s=0.50, loadavg_1m_pre=3.5, order_mode=mode))
                else:
                    records.append(_make_synthetic_sample(case_id="c_interference", pair=p, backend="wam", wall_s=1.00, loadavg_1m_pre=0.3, order_mode=mode))

        # 9. Diagnostic 120s (N=3): pairs 1..3 VM=15.0s, WAM=30.0s => ratio=0.5
        for p in range(1, 4):
            add_pair("c_diag_120", p, 15.0, 30.0, category="diagnostic_120s", group="scaling", cap_s=120)

        results_path = root / "results.jsonl"
        results_path.write_text("\n".join(json.dumps(r) for r in records) + "\n", encoding="utf-8")
        meta_path = root / "run_metadata.json"
        meta_path.write_text(
            json.dumps({
                "protocol_version": "64-v2",
                "manifest_sha256": sha256_file(manifest_path),
                "binary_sha256": "abc123",
                "scaling_governor": "powersave",
                "cpu_affinity": [0],
                "selected_case_ids": [c["id"] for c in cases],
                "run_status": "completed",
            }),
            encoding="utf-8",
        )

        a1 = analyze_run(manifest_path=manifest_path, results_path=results_path, generated_at_utc="2026-12-08T00:00:00+00:00")
        a2 = analyze_run(manifest_path=manifest_path, results_path=results_path, generated_at_utc="2026-12-08T00:00:00+00:00")
        check("reproducible_identical_json", json.dumps(a1, sort_keys=True) == json.dumps(a2, sort_keys=True))
        check("baseline_integrity_valid", a1["integrity_status"]["valid"] is True, str(a1["integrity_status"]))

        by_id = {c["case_id"]: c for bucket in a1["cases_by_cap"].values() for c in bucket}

        # Verify warmups excluded
        check("warmup_accounting", a1["record_accounting"]["per_case_warmup_records_excluded"] == 18 and a1["record_accounting"]["session_warmup_records_excluded"] == 1)

        # Verify conclusions & known values
        check("vm_faster_conclusion", by_id["c_vm_faster"]["conclusion"] == "vm_advantage", by_id["c_vm_faster"]["conclusion"])
        check("wam_faster_conclusion", by_id["c_wam_faster"]["conclusion"] == "wam_advantage", by_id["c_wam_faster"]["conclusion"])
        check("equiv_conclusion", by_id["c_equiv"]["conclusion"] == "equivalent_within_margin", by_id["c_equiv"]["conclusion"])
        check("inconclusive_conclusion", by_id["c_inconclusive"]["conclusion"] == "inconclusive_overlaps_margin", by_id["c_inconclusive"]["conclusion"])

        # Verify mixed failure/timeout/crash separation and paired-only ratio
        mf = by_id["c_mixed_failures"]
        check(
            "mixed_vm_counts",
            mf["backends"]["vm"]["pass_count"] == 9
            and mf["backends"]["vm"]["fail_count"] == 0
            and mf["backends"]["vm"]["timeout_count"] == 1
            and mf["backends"]["vm"]["crash_count"] == 0,
            str(mf["backends"]["vm"]),
        )
        check(
            "mixed_wam_counts",
            mf["backends"]["wam"]["pass_count"] == 8
            and mf["backends"]["wam"]["fail_count"] == 1
            and mf["backends"]["wam"]["timeout_count"] == 0
            and mf["backends"]["wam"]["crash_count"] == 1,
            str(mf["backends"]["wam"]),
        )
        check(
            "mixed_paired_only_7",
            mf["paired_correct_complete"]["count"] == 7
            and mf["paired_correct_complete"]["wall_ratio_vm_over_wam"]["median"] == 2.0
            and mf["backends"]["vm"]["correct_complete_stats"]["wall_s"]["median"] == 0.6
            and mf["backends"]["wam"]["correct_complete_stats"]["wall_s"]["median"] == 0.3,
            str(mf["paired_correct_complete"]),
        )
        check("mixed_not_promoted_to_advantage", "incomplete_or_failed" in mf["conclusion"], mf["conclusion"])
        check(
            "incomplete_bootstrap_blocks_caveat",
            mf["incomplete_block_caveat"] is True
            and mf["paired_correct_complete"]["bootstrap_95_ci"]["has_incomplete_blocks"] is True
            and any("Incomplete bootstrap block" in cv for cv in mf["caveats"])
            and by_id["c_diag_120"]["incomplete_block_caveat"] is True
            and any("Incomplete bootstrap block" in cv for cv in by_id["c_diag_120"]["caveats"]),
            str(mf["caveats"]),
        )

        # Verify missing & unpaired
        mu = by_id["c_missing_unpaired"]
        check(
            "missing_and_unpaired",
            mu["paired_correct_complete"]["count"] == 5
            and mu["paired_correct_complete"]["unpaired_pairs"] == [6]
            and mu["backends"]["vm"]["missing_count"] == 4
            and mu["backends"]["wam"]["missing_count"] == 5
            and mu["small_sample_caveat"] is True,
            str(mu["backends"]),
        )

        # Verify one-sided timeout
        ost = by_id["c_one_sided_timeout"]
        check(
            "one_sided_timeout",
            ost["paired_correct_complete"]["count"] == 0
            and ost["paired_correct_complete"]["wall_ratio_vm_over_wam"] is None
            and ost["conclusion"] == "incomparable_vm_only_passed"
            and ost["backends"]["vm"]["correct_complete_stats"]["wall_s"]["median"] == 0.5
            and ost["backends"]["wam"]["correct_complete_stats"]["wall_s"] is None,
            ost["conclusion"],
        )

        # Verify interference disclosure is strictly descriptive and confirmatory primary labels are suppressed
        sens_by_id = {c["case_id"]: c for c in a1["interference_filtered_sensitivity"]["cases"]}
        check(
            "interference_flagged_and_filtered_descriptive",
            by_id["c_interference"]["backends"]["vm"]["interference_flagged_count"] == 2
            and by_id["c_interference"]["conclusion"].startswith("provisional_descriptive_interference_suspected")
            and "vm_advantage" not in by_id["c_interference"]["conclusion"]
            and by_id["c_interference"]["confirmatory_labels_suppressed"] is True
            and by_id["c_interference"]["interference_gate"]["flagged_pairs"] == [9, 10]
            and by_id["c_interference"]["interference_gate"]["flagged_block_ids"] == [4]
            and by_id["c_interference"]["interference_gate"]["flagged_block_count"] == 1
            and by_id["c_interference"]["interference_gate"]["expected_block_count"] == 5
            and by_id["c_interference"]["interference_gate"]["missing_replacement_support"] is True
            and by_id["c_interference"]["paired_correct_complete"]["count"] == 10
            and a1["interference_filtered_sensitivity"]["descriptive_only"] is True
            and "c_interference" in sens_by_id
            and sens_by_id["c_interference"]["descriptive_only"] is True
            and sens_by_id["c_interference"]["conclusion"].startswith("descriptive_sensitivity_only")
            and sens_by_id["c_interference"]["paired_correct_complete"]["count"] == 8
            and sens_by_id["c_interference"]["paired_correct_complete"]["wall_ratio_vm_over_wam"]["median"] == 0.5,
            str(sens_by_id.get("c_interference", {}).get("conclusion")),
        )

        # Verify 10s vs 120s strict separation
        check(
            "cap_10s_vs_120s_separated",
            list(a1["summaries_by_cap"].keys()) == ["10s", "120s"]
            and a1["summaries_by_cap"]["10s"]["cases"] == 8
            and a1["summaries_by_cap"]["120s"]["cases"] == 1
            and by_id["c_diag_120"]["small_sample_caveat"] is True
            and by_id["c_diag_120"]["conclusion"] == "diagnostic_vm_faster",
            str(a1["summaries_by_cap"]),
        )

        # Verify file output + intermediate labeling + refuse-overwrite guard
        out_dir = root / "analysis_out"
        j_path, m_path = write_outputs(a1, out_dir)
        check("outputs_created", j_path.is_file() and m_path.is_file())
        md_text = m_path.read_text(encoding="utf-8")
        check(
            "markdown_sections_and_intermediate_label",
            "[INTERMEDIATE]" in md_text
            and "**Status: INTERMEDIATE ANALYSIS**" in md_text
            and "**Report Status:** Intermediate" in md_text
            and "## 2. Rollup by Timeout Cap (10s vs 120s Strictly Separate)" in md_text
            and "## 3. Primary 10s-Cap Matrix" in md_text
            and "## 4. Separate 120s Diagnostic Cap" in md_text
            and "## 5. Correctness Failures, Timeouts, Crashes, and Missing Samples" in md_text
            and "## 6. Interference-Filtered Sensitivity Disclosure" in md_text
            and "Descriptive sensitivity view only" in md_text
            and "Descriptive Sensitivity Summary" in md_text,
        )
        overwrite_blocked = False
        try:
            write_outputs(a1, out_dir)
        except SystemExit:
            overwrite_blocked = True
        check("refuse_overwrite_existing_dir", overwrite_blocked)

        # Regression 1: Incomplete diagnostic pairs must NOT be labeled advantage / diagnostic_vm_faster
        reg_diag_dir = root / "reg_diag_incomplete"
        reg_diag_dir.mkdir()
        diag_case = _make_synthetic_case("c_diag_inc", category="diagnostic_120s", group="scaling", cap_s=120, pairs=3)
        diag_manifest = {**manifest, "cases": [diag_case]}
        diag_m_path = reg_diag_dir / "manifest.json"
        diag_m_path.write_text(json.dumps(diag_manifest), encoding="utf-8")
        diag_recs = [
            _make_synthetic_sample(case_id="c_diag_inc", category="diagnostic_120s", group="scaling", cap_s=120, pair=1, backend="vm", wall_s=10.0, order_mode="vm-first"),
            _make_synthetic_sample(case_id="c_diag_inc", category="diagnostic_120s", group="scaling", cap_s=120, pair=1, backend="wam", wall_s=30.0, order_mode="vm-first"),
            _make_synthetic_sample(case_id="c_diag_inc", category="diagnostic_120s", group="scaling", cap_s=120, pair=2, backend="wam", wall_s=120.0, verdict="TIMEOUT", ok=False, timed_out=True, exit_code=-15, order_mode="wam-first"),
            _make_synthetic_sample(case_id="c_diag_inc", category="diagnostic_120s", group="scaling", cap_s=120, pair=2, backend="vm", wall_s=10.0, order_mode="wam-first"),
            _make_synthetic_sample(case_id="c_diag_inc", category="diagnostic_120s", group="scaling", cap_s=120, pair=3, backend="vm", wall_s=10.0, order_mode="vm-first"),
            _make_synthetic_sample(case_id="c_diag_inc", category="diagnostic_120s", group="scaling", cap_s=120, pair=3, backend="wam", wall_s=30.0, order_mode="vm-first"),
        ]
        (reg_diag_dir / "results.jsonl").write_text("\n".join(json.dumps(r) for r in diag_recs) + "\n", encoding="utf-8")
        (reg_diag_dir / "run_metadata.json").write_text(
            json.dumps({
                "protocol_version": "64-v2",
                "manifest_sha256": sha256_file(diag_m_path),
                "binary_sha256": "abc123",
                "selected_case_ids": ["c_diag_inc"],
                "run_status": "completed",
            }),
            encoding="utf-8",
        )
        a_diag_inc = analyze_run(manifest_path=diag_m_path, results_path=reg_diag_dir, generated_at_utc="2026-12-08T00:00:00+00:00")
        diag_inc_res = a_diag_inc["cases_by_cap"]["120s"][0]
        check(
            "regression_incomplete_diag_not_advantage",
            diag_inc_res["conclusion"].startswith("diagnostic_incomplete_or_failed")
            and "advantage" not in diag_inc_res["conclusion"]
            and diag_inc_res["incomplete_block_caveat"] is True,
            diag_inc_res["conclusion"],
        )

        # Regression 2: JSONL directory with missing run_status and interrupted run_status
        reg_jsonl_missing = root / "reg_jsonl_missing_status"
        reg_jsonl_missing.mkdir()
        clean_case = _make_synthetic_case("c_clean", pairs=10, cap_s=10)
        clean_manifest = {**manifest, "cases": [clean_case]}
        clean_m_path = reg_jsonl_missing / "manifest.json"
        clean_m_path.write_text(json.dumps(clean_manifest), encoding="utf-8")
        clean_recs: list[dict[str, Any]] = []
        for p in range(1, 11):
            mode = "vm-first" if p % 2 == 1 else "wam-first"
            for b in (("vm", "wam") if mode == "vm-first" else ("wam", "vm")):
                clean_recs.append(
                    _make_synthetic_sample(
                        case_id="c_clean",
                        pair=p,
                        backend=b,
                        wall_s=0.5 if b == "vm" else 1.0,
                        order_mode=mode,
                    )
                )
        jsonl_bytes = ("\n".join(json.dumps(r) for r in clean_recs) + "\n").encode("utf-8")
        (reg_jsonl_missing / "results.jsonl").write_bytes(jsonl_bytes)
        (reg_jsonl_missing / "run_metadata.json").write_text(
            json.dumps({
                "protocol_version": "64-v2",
                "manifest_sha256": sha256_file(clean_m_path),
                "binary_sha256": "abc123",
                "selected_case_ids": ["c_clean"],
            }),
            encoding="utf-8",
        )
        a_missing_st = analyze_run(manifest_path=clean_m_path, results_path=reg_jsonl_missing, generated_at_utc="2026-12-08T00:00:00+00:00")
        c_missing_st = a_missing_st["cases_by_cap"]["10s"][0]
        check(
            "regression_jsonl_dir_missing_run_status",
            a_missing_st["integrity_status"]["valid"] is False
            and a_missing_st["integrity_status"]["incomplete_run"] is True
            and "missing_run_status" in a_missing_st["integrity_status"]["reasons"]
            and c_missing_st["conclusion"].startswith("inconclusive_integrity_invalid"),
            str(a_missing_st["integrity_status"]) + " -> " + c_missing_st["conclusion"],
        )

        # Sibling results.json reports interrupted even though run_metadata.json has no run_status
        (reg_jsonl_missing / "results.json").write_text(
            json.dumps({
                "protocol_version": "64-v2",
                "manifest_sha256": sha256_file(clean_m_path),
                "binary_sha256": "abc123",
                "selected_case_ids": ["c_clean"],
                "run_status": "interrupted",
                "samples": clean_recs,
            }),
            encoding="utf-8",
        )
        a_interrupted = analyze_run(manifest_path=clean_m_path, results_path=reg_jsonl_missing, generated_at_utc="2026-12-08T00:00:00+00:00")
        c_interrupted = a_interrupted["cases_by_cap"]["10s"][0]
        check(
            "regression_jsonl_dir_interrupted_run_status",
            a_interrupted["integrity_status"]["valid"] is False
            and "incomplete_run_status:interrupted" in a_interrupted["integrity_status"]["reasons"]
            and c_interrupted["conclusion"].startswith("inconclusive_integrity_invalid"),
            str(a_interrupted["integrity_status"]),
        )

        # Regression 3: Truncated final JSONL line retains complete records, warns, and hashes exact parsed bytes
        reg_trunc = root / "reg_truncated_jsonl"
        reg_trunc.mkdir()
        (reg_trunc / "results.jsonl").write_bytes(jsonl_bytes + b'{"case_id": "c_clean", "pair": 99')
        (reg_trunc / "run_metadata.json").write_text(
            json.dumps({
                "protocol_version": "64-v2",
                "manifest_sha256": sha256_file(clean_m_path),
                "binary_sha256": "abc123",
                "selected_case_ids": ["c_clean"],
                "run_status": "completed",
            }),
            encoding="utf-8",
        )
        a_trunc = analyze_run(manifest_path=clean_m_path, results_path=reg_trunc, generated_at_utc="2026-12-08T00:00:00+00:00")
        expected_parsed_sha = hashlib.sha256(jsonl_bytes).hexdigest()
        expected_file_sha = sha256_file(reg_trunc / "results.jsonl")
        check(
            "regression_truncated_jsonl_retains_and_hashes_parsed_bytes",
            a_trunc["record_accounting"]["total_input_records"] == 20
            and a_trunc["provenance"]["results_tail_truncated"] is True
            and a_trunc["provenance"]["results_parsed_sha256"] == expected_parsed_sha
            and a_trunc["provenance"]["results_sha256"] == expected_parsed_sha
            and a_trunc["provenance"]["results_file_sha256"] == expected_file_sha
            and a_trunc["provenance"]["results_parsed_sha256"] != expected_file_sha
            and any("Truncated or invalid final JSONL line" in w for w in a_trunc["integrity_warnings"])
            and a_trunc["integrity_status"]["valid"] is False
            and a_trunc["cases_by_cap"]["10s"][0]["conclusion"].startswith("inconclusive_integrity_invalid"),
            str(a_trunc["integrity_warnings"]),
        )

        # Regression 4: Undeclared extra pairs excluded from primary stats/ratios
        reg_extra = root / "reg_extra_pairs"
        reg_extra.mkdir()
        extra_recs = [r for r in clean_recs if r["pair"] != 10]
        extra_recs.append(_make_synthetic_sample(case_id="c_clean", pair=11, backend="vm", wall_s=999.0, order_mode="vm-first"))
        extra_recs.append(_make_synthetic_sample(case_id="c_clean", pair=11, backend="wam", wall_s=0.1, order_mode="vm-first"))
        extra_recs.append(_make_synthetic_sample(case_id="c_clean", pair=-1, backend="vm", wall_s=999.0, order_mode="vm-first"))
        (reg_extra / "results.jsonl").write_text("\n".join(json.dumps(r) for r in extra_recs) + "\n", encoding="utf-8")
        (reg_extra / "run_metadata.json").write_text(
            json.dumps({
                "protocol_version": "64-v2",
                "manifest_sha256": sha256_file(clean_m_path),
                "binary_sha256": "abc123",
                "selected_case_ids": ["c_clean"],
                "run_status": "completed",
            }),
            encoding="utf-8",
        )
        a_extra = analyze_run(manifest_path=clean_m_path, results_path=reg_extra, generated_at_utc="2026-12-08T00:00:00+00:00")
        c_extra = a_extra["cases_by_cap"]["10s"][0]
        check(
            "regression_undeclared_extra_pairs_excluded",
            c_extra["backends"]["vm"]["pass_count"] == 9
            and c_extra["backends"]["wam"]["pass_count"] == 9
            and c_extra["paired_correct_complete"]["count"] == 9
            and c_extra["paired_correct_complete"]["wall_ratio_vm_over_wam"]["median"] == 0.5
            and c_extra["backends"]["vm"]["extra_pairs"] == [-1, 11]
            and c_extra["backends"]["wam"]["extra_pairs"] == [11]
            and c_extra["case_integrity_valid"] is False
            and c_extra["conclusion"].startswith("inconclusive_integrity_invalid"),
            str(c_extra["conclusion"]),
        )

        # Regression 5: Schedule and block balance validation (unbalanced manifest + observed mismatch)
        reg_sched = root / "reg_schedule_bad"
        reg_sched.mkdir()
        bad_sched_case = _make_synthetic_case(
            "c_bad_sched",
            pairs=10,
            cap_s=10,
            order_schedule=["vm-first", "vm-first"] + ["vm-first", "wam-first"] * 4,
        )
        bad_sched_m = {**manifest, "cases": [bad_sched_case]}
        bad_sched_m_path = reg_sched / "manifest.json"
        bad_sched_m_path.write_text(json.dumps(bad_sched_m), encoding="utf-8")
        bad_sched_recs: list[dict[str, Any]] = []
        for p in range(1, 11):
            bad_sched_recs.append(_make_synthetic_sample(case_id="c_bad_sched", pair=p, backend="vm", wall_s=0.5, order_mode="vm-first"))
            bad_sched_recs.append(_make_synthetic_sample(case_id="c_bad_sched", pair=p, backend="wam", wall_s=1.0, order_mode="wam-first"))
        (reg_sched / "results.jsonl").write_text("\n".join(json.dumps(r) for r in bad_sched_recs) + "\n", encoding="utf-8")
        (reg_sched / "run_metadata.json").write_text(
            json.dumps({
                "protocol_version": "64-v2",
                "manifest_sha256": sha256_file(bad_sched_m_path),
                "binary_sha256": "abc123",
                "selected_case_ids": ["c_bad_sched"],
                "run_status": "completed",
            }),
            encoding="utf-8",
        )
        a_sched = analyze_run(manifest_path=bad_sched_m_path, results_path=reg_sched, generated_at_utc="2026-12-08T00:00:00+00:00")
        c_sched = a_sched["cases_by_cap"]["10s"][0]
        check(
            "regression_schedule_and_block_balance_validated",
            c_sched["schedule_validation"]["valid"] is False
            and c_sched["schedule_validation"]["manifest_block_balanced"] is False
            and c_sched["schedule_validation"]["observed_matches_manifest"] is False
            and c_sched["case_integrity_valid"] is False
            and c_sched["conclusion"].startswith("inconclusive_integrity_invalid"),
            str(c_sched["schedule_validation"]),
        )

        # Regression 6: Provenance verification (binary hash, protocol, selected_case_ids) & per-sample cap
        reg_prov = root / "reg_provenance_and_cap"
        reg_prov.mkdir()
        prov_recs = list(clean_recs)
        prov_recs[0] = _make_synthetic_sample(case_id="c_clean", pair=1, backend="vm", wall_s=0.5, order_mode="vm-first", cap_s=120)
        (reg_prov / "results.jsonl").write_text("\n".join(json.dumps(r) for r in prov_recs) + "\n", encoding="utf-8")
        (reg_prov / "run_metadata.json").write_text(
            json.dumps({
                "protocol_version": "64-v1",
                "manifest_sha256": sha256_file(clean_m_path),
                "binary_sha256": "wrong_bin_sha",
                "selected_case_ids": ["c_clean", "c_nonexistent"],
                "run_status": "completed",
            }),
            encoding="utf-8",
        )
        a_prov = analyze_run(manifest_path=clean_m_path, results_path=reg_prov, generated_at_utc="2026-12-08T00:00:00+00:00")
        c_prov = a_prov["cases_by_cap"]["10s"][0]
        check(
            "regression_provenance_and_per_sample_cap",
            a_prov["integrity_status"]["valid"] is False
            and "protocol_version_mismatch" in a_prov["integrity_status"]["reasons"]
            and "binary_sha256_mismatch" in a_prov["integrity_status"]["reasons"]
            and "unknown_selected_case_ids" in a_prov["integrity_status"]["reasons"]
            and a_prov["record_accounting"]["invalid_cap_records_excluded"] == 1
            and c_prov["backends"]["vm"]["invalid_cap_pairs"] == [1]
            and c_prov["case_integrity_valid"] is False
            and c_prov["conclusion"].startswith("inconclusive_integrity_invalid"),
            str(a_prov["integrity_status"]),
        )

        # Regression 7: Invalid wall_s exclusions on PASS samples reported and conservative
        reg_wall = root / "reg_invalid_wall"
        reg_wall.mkdir()
        wall_recs = list(clean_recs)
        for idx, rec in enumerate(wall_recs):
            if rec["backend"] == "vm" and rec["pair"] == 1:
                wall_recs[idx] = _make_synthetic_sample(case_id="c_clean", pair=1, backend="vm", wall_s=0.0, order_mode=rec["order_mode"])
            elif rec["backend"] == "vm" and rec["pair"] == 2:
                wall_recs[idx] = _make_synthetic_sample(case_id="c_clean", pair=2, backend="vm", wall_s=-1.0, order_mode=rec["order_mode"])
            elif rec["backend"] == "vm" and rec["pair"] == 3:
                wall_recs[idx] = _make_synthetic_sample(case_id="c_clean", pair=3, backend="vm", wall_s=True, order_mode=rec["order_mode"])  # type: ignore[arg-type]
        (reg_wall / "results.jsonl").write_text("\n".join(json.dumps(r) for r in wall_recs) + "\n", encoding="utf-8")
        (reg_wall / "run_metadata.json").write_text(
            json.dumps({
                "protocol_version": "64-v2",
                "manifest_sha256": sha256_file(clean_m_path),
                "binary_sha256": "abc123",
                "selected_case_ids": ["c_clean"],
                "run_status": "completed",
            }),
            encoding="utf-8",
        )
        a_wall = analyze_run(manifest_path=clean_m_path, results_path=reg_wall, generated_at_utc="2026-12-08T00:00:00+00:00")
        c_wall = a_wall["cases_by_cap"]["10s"][0]
        wall_md = render_markdown(a_wall)
        check(
            "regression_invalid_wall_exclusions_reported",
            c_wall["backends"]["vm"]["invalid_wall_pairs"] == [1, 2, 3]
            and c_wall["paired_correct_complete"]["invalid_wall_pairs"] == [1, 2, 3]
            and c_wall["paired_correct_complete"]["count"] == 7
            and a_wall["record_accounting"]["invalid_wall_paired_exclusions"] == 3
            and c_wall["case_integrity_valid"] is False
            and c_wall["conclusion"].startswith("inconclusive_integrity_invalid")
            and "invalid wall_s pairs [1, 2, 3]" in wall_md,
            str(c_wall["paired_correct_complete"]["invalid_wall_pairs"]),
        )

        # Regression 8: Runner-shaped metadata + explicit --run-metadata merges sibling results.json status & completed_samples
        reg_runner = root / "reg_runner_shaped"
        reg_runner.mkdir()
        runner_recs = [
            _make_synthetic_sample(
                case_id="c_clean", pair=0, backend="vm", wall_s=0.6, is_warmup=True, sample_kind="warmup", order_mode="warmup"
            ),
            _make_synthetic_sample(
                case_id="c_clean", pair=0, backend="wam", wall_s=1.2, is_warmup=True, sample_kind="warmup", order_mode="warmup"
            ),
        ] + list(clean_recs)
        (reg_runner / "results.jsonl").write_text("\n".join(json.dumps(r) for r in runner_recs) + "\n", encoding="utf-8")
        runner_base_meta = {
            "protocol_version": "64-v2",
            "manifest_path": str(clean_m_path),
            "manifest_sha256": sha256_file(clean_m_path),
            "binary_path": "/bench/bin/mork-metta",
            "binary_sha256": "abc123",
            "machine": "x86_64",
            "scaling_governor": "powersave",
            "cpu_affinity": [0],
            "kill_grace_s": 5.0,
            "warmup_policy": "per_case",
            "session_warmup_id": None,
            "selected_case_ids": ["c_clean"],
            "started_at_utc": "2026-12-08T00:00:00+00:00",
        }
        runner_meta_path = reg_runner / "run_metadata.json"
        runner_meta_path.write_text(json.dumps(runner_base_meta), encoding="utf-8")
        (reg_runner / "results.json").write_text(
            json.dumps({
                **runner_base_meta,
                "run_status": "completed",
                "completed_samples": len(runner_recs),
                "finished_at_utc": "2026-12-08T00:01:00+00:00",
                "samples": runner_recs,
            }),
            encoding="utf-8",
        )
        a_runner_explicit = analyze_run(
            manifest_path=clean_m_path,
            results_path=reg_runner / "results.jsonl",
            run_metadata_path=runner_meta_path,
            generated_at_utc="2026-12-08T00:02:00+00:00",
        )
        a_runner_json_explicit = analyze_run(
            manifest_path=clean_m_path,
            results_path=reg_runner / "results.json",
            run_metadata_path=runner_meta_path,
            generated_at_utc="2026-12-08T00:02:00+00:00",
        )
        check(
            "regression_runner_shaped_explicit_run_metadata_merges_status",
            a_runner_explicit["integrity_status"]["valid"] is True
            and a_runner_explicit["integrity_status"]["incomplete_run"] is False
            and a_runner_explicit["integrity_status"]["run_status"] == "completed"
            and a_runner_explicit["integrity_status"]["completed_samples_reported"] == len(runner_recs)
            and a_runner_explicit["integrity_status"]["actual_total_records"] == len(runner_recs)
            and a_runner_explicit["cases_by_cap"]["10s"][0]["conclusion"] == "vm_advantage"
            and a_runner_json_explicit["integrity_status"]["valid"] is True
            and a_runner_json_explicit["cases_by_cap"]["10s"][0]["conclusion"] == "vm_advantage",
            str(a_runner_explicit["integrity_status"]),
        )

        # completed_samples mismatch on claimed completed run fails integrity even with explicit --run-metadata
        reg_runner_mismatch = root / "reg_runner_completed_samples_mismatch"
        reg_runner_mismatch.mkdir()
        (reg_runner_mismatch / "results.jsonl").write_text("\n".join(json.dumps(r) for r in runner_recs) + "\n", encoding="utf-8")
        mismatch_meta_path = reg_runner_mismatch / "run_metadata.json"
        mismatch_meta_path.write_text(json.dumps(runner_base_meta), encoding="utf-8")
        (reg_runner_mismatch / "results.json").write_text(
            json.dumps({
                **runner_base_meta,
                "run_status": "completed",
                "completed_samples": len(runner_recs) - 2,
                "finished_at_utc": "2026-12-08T00:01:00+00:00",
                "samples": runner_recs[:-2],
            }),
            encoding="utf-8",
        )
        a_cs_mismatch = analyze_run(
            manifest_path=clean_m_path,
            results_path=reg_runner_mismatch / "results.jsonl",
            run_metadata_path=mismatch_meta_path,
            generated_at_utc="2026-12-08T00:02:00+00:00",
        )
        check(
            "regression_completed_samples_mismatch_flagged",
            a_cs_mismatch["integrity_status"]["valid"] is False
            and a_cs_mismatch["integrity_status"]["incomplete_run"] is True
            and "completed_samples_mismatch" in a_cs_mismatch["integrity_status"]["reasons"],
            str(a_cs_mismatch["integrity_status"]),
        )

        # Regression 9: Subset selection excludes intentionally unselected cases from missing counts & failure sections
        reg_subset = root / "reg_subset_selection"
        reg_subset.mkdir()
        sub_cases = [
            _make_synthetic_case("c_sub_sel", pairs=10, cap_s=10),
            _make_synthetic_case("c_sub_unsel_10", pairs=10, cap_s=10),
            _make_synthetic_case("c_sub_unsel_120", category="diagnostic_120s", group="scaling", cap_s=120, pairs=3),
        ]
        sub_m_path = reg_subset / "manifest.json"
        sub_m_path.write_text(json.dumps({**manifest, "cases": sub_cases}), encoding="utf-8")
        sub_recs: list[dict[str, Any]] = [
            _make_synthetic_sample(
                case_id="c_sub_sel", pair=0, backend="vm", wall_s=0.6, is_warmup=True, sample_kind="warmup", order_mode="warmup"
            ),
            _make_synthetic_sample(
                case_id="c_sub_sel", pair=0, backend="wam", wall_s=1.2, is_warmup=True, sample_kind="warmup", order_mode="warmup"
            ),
        ]
        for p in range(1, 11):
            mode = "vm-first" if p % 2 == 1 else "wam-first"
            for b in (("vm", "wam") if mode == "vm-first" else ("wam", "vm")):
                sub_recs.append(
                    _make_synthetic_sample(
                        case_id="c_sub_sel", pair=p, backend=b, wall_s=0.5 if b == "vm" else 1.0, order_mode=mode
                    )
                )
        (reg_subset / "results.jsonl").write_text("\n".join(json.dumps(r) for r in sub_recs) + "\n", encoding="utf-8")
        sub_meta = {
            **runner_base_meta,
            "manifest_path": str(sub_m_path),
            "manifest_sha256": sha256_file(sub_m_path),
            "selected_case_ids": ["c_sub_sel"],
        }
        (reg_subset / "run_metadata.json").write_text(json.dumps(sub_meta), encoding="utf-8")
        (reg_subset / "results.json").write_text(
            json.dumps({**sub_meta, "run_status": "completed", "completed_samples": len(sub_recs), "samples": sub_recs}),
            encoding="utf-8",
        )
        a_sub = analyze_run(
            manifest_path=sub_m_path,
            results_path=reg_subset / "results.jsonl",
            run_metadata_path=reg_subset / "run_metadata.json",
            generated_at_utc="2026-12-08T00:02:00+00:00",
        )
        sub_by_id = {c["case_id"]: c for bucket in a_sub["cases_by_cap"].values() for c in bucket}
        sub_md = render_markdown(a_sub)
        sec5_body = sub_md.split("## 5. Correctness Failures, Timeouts, Crashes, and Missing Samples", 1)[1]
        check(
            "regression_subset_selection_excludes_unselected_from_missing_and_failures",
            a_sub["integrity_status"]["valid"] is True
            and a_sub["integrity_status"]["selection_is_subset"] is True
            and sub_by_id["c_sub_sel"]["conclusion"] == "vm_advantage"
            and sub_by_id["c_sub_unsel_10"]["conclusion"] == "not_selected"
            and sub_by_id["c_sub_unsel_10"]["backends"]["vm"]["missing_count"] == 0
            and sub_by_id["c_sub_unsel_10"]["backends"]["wam"]["missing_count"] == 0
            and sub_by_id["c_sub_unsel_120"]["conclusion"] == "not_selected"
            and sub_by_id["c_sub_unsel_120"]["backends"]["vm"]["missing_count"] == 0
            and a_sub["summaries_by_cap"]["10s"]["vm_missing"] == 0
            and a_sub["summaries_by_cap"]["10s"]["wam_missing"] == 0
            and a_sub["summaries_by_cap"]["10s"]["cases_with_missing_or_unpaired"] == 0
            and a_sub["summaries_by_cap"]["120s"]["vm_missing"] == 0
            and "c_sub_unsel_10" not in sec5_body
            and "c_sub_unsel_120" not in sec5_body
            and "unselected cases omitted" in sec5_body,
            str(a_sub["summaries_by_cap"]),
        )

        # Regression 10: Claimed completed run missing selected cases fails selected-case coverage
        reg_missing_case = root / "reg_missing_selected_cases"
        reg_missing_case.mkdir()
        mc_cases = [_make_synthetic_case("c_mc_present", pairs=10, cap_s=10), _make_synthetic_case("c_mc_absent", pairs=10, cap_s=10)]
        mc_m_path = reg_missing_case / "manifest.json"
        mc_m_path.write_text(json.dumps({**manifest, "cases": mc_cases}), encoding="utf-8")
        mc_recs = []
        for p in range(1, 11):
            mode = "vm-first" if p % 2 == 1 else "wam-first"
            for b in (("vm", "wam") if mode == "vm-first" else ("wam", "vm")):
                mc_recs.append(
                    _make_synthetic_sample(
                        case_id="c_mc_present", pair=p, backend=b, wall_s=0.5 if b == "vm" else 1.0, order_mode=mode
                    )
                )
        (reg_missing_case / "results.jsonl").write_text("\n".join(json.dumps(r) for r in mc_recs) + "\n", encoding="utf-8")
        mc_meta = {
            **runner_base_meta,
            "manifest_path": str(mc_m_path),
            "manifest_sha256": sha256_file(mc_m_path),
            "selected_case_ids": ["c_mc_present", "c_mc_absent"],
        }
        (reg_missing_case / "run_metadata.json").write_text(json.dumps(mc_meta), encoding="utf-8")
        (reg_missing_case / "results.json").write_text(
            json.dumps({**mc_meta, "run_status": "completed", "completed_samples": len(mc_recs), "samples": mc_recs}),
            encoding="utf-8",
        )
        a_mc = analyze_run(
            manifest_path=mc_m_path,
            results_path=reg_missing_case / "results.jsonl",
            run_metadata_path=reg_missing_case / "run_metadata.json",
            generated_at_utc="2026-12-08T00:02:00+00:00",
        )
        mc_by_id = {c["case_id"]: c for c in a_mc["cases_by_cap"]["10s"]}
        mc_md = render_markdown(a_mc)
        mc_sec5 = mc_md.split("## 5. Correctness Failures, Timeouts, Crashes, and Missing Samples", 1)[1]
        check(
            "regression_missing_selected_cases_fails_completed_coverage",
            a_mc["integrity_status"]["valid"] is False
            and a_mc["integrity_status"]["incomplete_run"] is True
            and "missing_selected_cases" in a_mc["integrity_status"]["reasons"]
            and a_mc["integrity_status"]["missing_selected_case_ids"] == ["c_mc_absent"]
            and mc_by_id["c_mc_absent"]["conclusion"] == "missing"
            and mc_by_id["c_mc_absent"]["backends"]["vm"]["missing_count"] == 10
            and mc_by_id["c_mc_present"]["conclusion"].startswith("inconclusive_integrity_invalid")
            and "c_mc_absent" in mc_sec5,
            str(a_mc["integrity_status"]),
        )

        # Regression 11: Invalid cap distinguished from missing/unpaired accounting
        reg_icap = root / "reg_invalid_cap_accounting"
        reg_icap.mkdir()
        icap_recs = list(clean_recs)
        icap_recs[0] = _make_synthetic_sample(case_id="c_clean", pair=1, backend="vm", wall_s=0.5, order_mode="vm-first", cap_s=120)
        (reg_icap / "results.jsonl").write_text("\n".join(json.dumps(r) for r in icap_recs) + "\n", encoding="utf-8")
        icap_meta = {
            **runner_base_meta,
            "manifest_path": str(clean_m_path),
            "manifest_sha256": sha256_file(clean_m_path),
            "selected_case_ids": ["c_clean"],
        }
        (reg_icap / "run_metadata.json").write_text(json.dumps(icap_meta), encoding="utf-8")
        (reg_icap / "results.json").write_text(
            json.dumps({**icap_meta, "run_status": "completed", "completed_samples": len(icap_recs), "samples": icap_recs}),
            encoding="utf-8",
        )
        a_icap = analyze_run(manifest_path=clean_m_path, results_path=reg_icap, generated_at_utc="2026-12-08T00:02:00+00:00")
        c_icap = a_icap["cases_by_cap"]["10s"][0]
        icap_md = render_markdown(a_icap)
        check(
            "regression_invalid_cap_not_counted_as_missing_or_unpaired",
            c_icap["backends"]["vm"]["invalid_cap_count"] == 1
            and c_icap["backends"]["vm"]["invalid_cap_pairs"] == [1]
            and c_icap["backends"]["vm"]["missing_count"] == 0
            and c_icap["backends"]["vm"]["missing_pairs"] == []
            and c_icap["backends"]["wam"]["missing_count"] == 0
            and c_icap["paired_correct_complete"]["unpaired_pairs"] == []
            and c_icap["paired_correct_complete"]["excluded_invalid_cap_pairs"] == [1]
            and a_icap["summaries_by_cap"]["10s"]["invalid_cap_samples"] == 1
            and a_icap["summaries_by_cap"]["10s"]["cases_with_invalid_cap"] == 1
            and a_icap["summaries_by_cap"]["10s"]["cases_with_missing_or_unpaired"] == 0
            and a_icap["summaries_by_cap"]["10s"]["vm_missing"] == 0
            and "| `c_clean` | 10s | 9/0/0/0/0 | 10/0/0/0/0 | 0 |" in icap_md,
            str(c_icap["paired_correct_complete"]),
        )

        # Regression 12: Wholly absent bootstrap blocks disclosed, 10-pair/5-block floor enforced, sequence order & replacement disclosure
        reg_blocks = root / "reg_absent_blocks_and_floor"
        reg_blocks.mkdir()
        blk_cases = [
            _make_synthetic_case("c_absent_blk", pairs=10, cap_s=10),
            _make_synthetic_case("c_small_8p", pairs=8, cap_s=10),
            _make_synthetic_case("c_seq_mismatch", pairs=10, cap_s=10),
        ]
        blk_m_path = reg_blocks / "manifest.json"
        blk_m_path.write_text(json.dumps({**manifest, "cases": blk_cases}), encoding="utf-8")
        blk_recs: list[dict[str, Any]] = []
        # c_absent_blk: pairs 1..8 PASS (4 complete blocks), pairs 9..10 FAIL (block 4 wholly absent)
        for p in range(1, 11):
            mode = "vm-first" if p % 2 == 1 else "wam-first"
            for b in (("vm", "wam") if mode == "vm-first" else ("wam", "vm")):
                verdict = "FAIL" if (p >= 9 and b == "wam") else "PASS"
                blk_recs.append(
                    _make_synthetic_sample(
                        case_id="c_absent_blk",
                        pair=p,
                        backend=b,
                        wall_s=0.5 if b == "vm" else 1.0,
                        verdict=verdict,
                        ok=(verdict == "PASS"),
                        order_mode=mode,
                    )
                )
        # c_small_8p: 8/8 PASS (4 blocks) -> below frozen 10-pair/5-block confirmatory floor
        for p in range(1, 9):
            mode = "vm-first" if p % 2 == 1 else "wam-first"
            for b in (("vm", "wam") if mode == "vm-first" else ("wam", "vm")):
                blk_recs.append(
                    _make_synthetic_sample(
                        case_id="c_small_8p",
                        pair=p,
                        backend=b,
                        wall_s=0.5 if b == "vm" else 1.0,
                        order_mode=mode,
                    )
                )
        # c_seq_mismatch: order_mode claims manifest order, but pair 2 sequence is flipped (vm emitted before wam)
        for p in range(1, 11):
            mode = "vm-first" if p % 2 == 1 else "wam-first"
            seq_order = ("vm", "wam") if (p == 2 or mode == "vm-first") else ("wam", "vm")
            for b in seq_order:
                blk_recs.append(
                    _make_synthetic_sample(
                        case_id="c_seq_mismatch",
                        pair=p,
                        backend=b,
                        wall_s=0.5 if b == "vm" else 1.0,
                        order_mode=mode,
                    )
                )
        (reg_blocks / "results.jsonl").write_text("\n".join(json.dumps(r) for r in blk_recs) + "\n", encoding="utf-8")
        blk_meta = {
            **runner_base_meta,
            "manifest_path": str(blk_m_path),
            "manifest_sha256": sha256_file(blk_m_path),
            "selected_case_ids": ["c_absent_blk", "c_small_8p", "c_seq_mismatch"],
        }
        (reg_blocks / "run_metadata.json").write_text(json.dumps(blk_meta), encoding="utf-8")
        (reg_blocks / "results.json").write_text(
            json.dumps({**blk_meta, "run_status": "completed", "completed_samples": len(blk_recs), "samples": blk_recs}),
            encoding="utf-8",
        )
        a_blk = analyze_run(manifest_path=blk_m_path, results_path=reg_blocks, generated_at_utc="2026-12-08T00:02:00+00:00")
        blk_by_id = {c["case_id"]: c for c in a_blk["cases_by_cap"]["10s"]}
        blk_md = render_markdown(a_blk)
        c_ab = blk_by_id["c_absent_blk"]
        c_8p = blk_by_id["c_small_8p"]
        c_seq = blk_by_id["c_seq_mismatch"]
        check(
            "regression_wholly_absent_bootstrap_block_disclosed",
            c_ab["paired_correct_complete"]["bootstrap_95_ci"]["has_absent_blocks"] is True
            and c_ab["paired_correct_complete"]["bootstrap_95_ci"]["absent_blocks"] == 1
            and c_ab["paired_correct_complete"]["bootstrap_95_ci"]["absent_block_ids"] == [4]
            and c_ab["paired_correct_complete"]["bootstrap_95_ci"]["expected_n_blocks"] == 5
            and c_ab["absent_block_caveat"] is True
            and any("Wholly absent bootstrap block" in cv for cv in c_ab["caveats"])
            and "absent bootstrap blocks [4]" in blk_md,
            str(c_ab["paired_correct_complete"]["bootstrap_95_ci"]),
        )
        check(
            "regression_frozen_primary_10_pairs_5_blocks_enforced",
            a_blk["methodology"]["confirmatory_sample_floor"]["min_paired_correct"] == 10
            and a_blk["methodology"]["confirmatory_sample_floor"]["min_blocks"] == 5
            and c_8p["small_sample_caveat"] is True
            and c_8p["conclusion"].startswith("preliminary_small_sample")
            and c_8p["conclusion"] != "vm_advantage"
            and c_8p["paired_correct_complete"]["order_balance"]["derived_from_sequence"]["available"] is True
            and c_8p["paired_correct_complete"]["order_balance"]["derived_from_sequence"]["vm_first_count"] == 4
            and c_8p["paired_correct_complete"]["order_balance"]["derived_from_sequence"]["wam_first_count"] == 4,
            c_8p["conclusion"],
        )
        check(
            "regression_sequence_order_derived_and_limitations_disclosed",
            c_seq["schedule_validation"]["valid"] is False
            and c_seq["schedule_validation"]["sequence_matches_order_mode"] is False
            and c_seq["schedule_validation"]["sequence_matches_manifest"] is False
            and c_seq["case_integrity_valid"] is False
            and c_seq["conclusion"].startswith("inconclusive_integrity_invalid")
            and "timestamps" in a_blk["methodology"]["execution_order_derivation"]
            and "timestamps" in blk_md
            and a_blk["interference_filtered_sensitivity"]["replacement_blocks_supported"] is False
            and "replacement blocks" in a_blk["methodology"]["replacement_blocks_policy"].lower()
            and "replacement blocks" in blk_md.lower()
            and sens_by_id["c_interference"]["absent_block_caveat"] is True
            and sens_by_id["c_interference"]["paired_correct_complete"]["bootstrap_95_ci"]["absent_block_ids"] == [4],
            str(c_seq["schedule_validation"]),
        )

        # Regression 13: Interference on any pair blocks confirmatory advantage/equivalence labels
        reg_int = root / "reg_interference_gate"
        reg_int.mkdir()
        int_cases = [
            _make_synthetic_case("c_int_partial", pairs=10, cap_s=10),
            _make_synthetic_case("c_int_all", pairs=10, cap_s=10),
            _make_synthetic_case("c_int_wam", pairs=10, cap_s=10),
            _make_synthetic_case("c_int_equiv", pairs=10, cap_s=10),
            _make_synthetic_case("c_int_diag", category="diagnostic_120s", group="scaling", cap_s=120, pairs=3),
        ]
        int_m_path = reg_int / "manifest.json"
        int_m_path.write_text(json.dumps({**manifest, "cases": int_cases}), encoding="utf-8")
        int_recs: list[dict[str, Any]] = []

        def add_int_pair(
            cid: str,
            p: int,
            vm_w: float,
            wam_w: float,
            *,
            flag_vm: bool = False,
            flag_wam: bool = False,
            category: str = "workload",
            group: str = "compute",
            cap_s: int = 10,
        ) -> None:
            mode = "vm-first" if p % 2 == 1 else "wam-first"
            for b in (("vm", "wam") if mode == "vm-first" else ("wam", "vm")):
                flagged = flag_vm if b == "vm" else flag_wam
                int_recs.append(
                    _make_synthetic_sample(
                        case_id=cid,
                        pair=p,
                        backend=b,
                        wall_s=vm_w if b == "vm" else wam_w,
                        order_mode=mode,
                        category=category,
                        group=group,
                        cap_s=cap_s,
                        loadavg_1m_pre=3.5 if flagged else 0.25,
                    )
                )

        for p in range(1, 11):
            add_int_pair("c_int_partial", p, 0.50, 1.00, flag_vm=(p == 3))
        for p in range(1, 11):
            add_int_pair("c_int_all", p, 0.50, 1.00, flag_vm=True)
        for p in range(1, 11):
            add_int_pair("c_int_wam", p, 2.00, 1.00, flag_wam=True)
        for p in range(1, 11):
            add_int_pair("c_int_equiv", p, 1.00, 1.00, flag_vm=(p == 3))
        for p in range(1, 4):
            add_int_pair(
                "c_int_diag",
                p,
                15.0,
                30.0,
                flag_vm=(p == 2),
                category="diagnostic_120s",
                group="scaling",
                cap_s=120,
            )

        (reg_int / "results.jsonl").write_text("\n".join(json.dumps(r) for r in int_recs) + "\n", encoding="utf-8")
        int_meta = {
            **runner_base_meta,
            "manifest_path": str(int_m_path),
            "manifest_sha256": sha256_file(int_m_path),
            "selected_case_ids": [c["id"] for c in int_cases],
        }
        (reg_int / "run_metadata.json").write_text(json.dumps(int_meta), encoding="utf-8")
        (reg_int / "results.json").write_text(
            json.dumps({**int_meta, "run_status": "completed", "completed_samples": len(int_recs), "samples": int_recs}),
            encoding="utf-8",
        )
        a_int = analyze_run(
            manifest_path=int_m_path,
            results_path=reg_int,
            generated_at_utc="2026-12-08T00:02:00+00:00",
        )
        int_by_id = {c["case_id"]: c for bucket in a_int["cases_by_cap"].values() for c in bucket}
        int_md = render_markdown(a_int)
        c_partial = int_by_id["c_int_partial"]
        c_all = int_by_id["c_int_all"]
        c_wam = int_by_id["c_int_wam"]
        c_equiv = int_by_id["c_int_equiv"]
        c_diag_int = int_by_id["c_int_diag"]

        check(
            "regression_interference_partial_and_all_suppress_confirmatory",
            c_partial["conclusion"].startswith("provisional_descriptive_interference_suspected")
            and "vm_advantage" not in c_partial["conclusion"]
            and c_partial["interference_gate"]["flagged_pairs"] == [3]
            and c_partial["interference_gate"]["flagged_pair_count"] == 1
            and c_partial["interference_gate"]["flagged_block_ids"] == [1]
            and c_partial["interference_gate"]["flagged_block_count"] == 1
            and c_partial["interference_gate"]["expected_block_count"] == 5
            and c_partial["interference_gate"]["replacement_blocks_supported"] is False
            and c_partial["interference_gate"]["missing_replacement_support"] is True
            and c_partial["interference_gate"]["confirmatory_label_suppressed"] is True
            and c_partial["interference_gate"]["estimates_qualification"] == "provisional_descriptive"
            and c_partial["confirmatory_labels_suppressed"] is True
            and c_partial["provisional_estimates"] is True
            and c_partial["paired_correct_complete"]["count"] == 10
            and c_partial["paired_correct_complete"]["wall_ratio_vm_over_wam"]["median"] == 0.5
            and c_all["conclusion"].startswith("provisional_descriptive_interference_suspected")
            and "vm_advantage" not in c_all["conclusion"]
            and c_all["interference_gate"]["flagged_pairs"] == list(range(1, 11))
            and c_all["interference_gate"]["flagged_pair_count"] == 10
            and c_all["interference_gate"]["flagged_block_ids"] == [0, 1, 2, 3, 4]
            and c_all["interference_gate"]["flagged_block_count"] == 5
            and c_all["interference_gate"]["expected_block_count"] == 5
            and c_all["interference_gate"]["missing_replacement_support"] is True
            and c_all["paired_correct_complete"]["count"] == 10
            and c_all["paired_correct_complete"]["wall_ratio_vm_over_wam"]["median"] == 0.5,
            c_partial["conclusion"] + " | " + c_all["conclusion"],
        )
        check(
            "regression_interference_wam_and_equivalence_suppressed",
            c_wam["conclusion"].startswith("provisional_descriptive_interference_suspected")
            and "wam_advantage" not in c_wam["conclusion"]
            and c_wam["interference_gate"]["flagged_block_ids"] == [0, 1, 2, 3, 4]
            and c_wam["paired_correct_complete"]["count"] == 10
            and c_equiv["conclusion"].startswith("provisional_descriptive_interference_suspected")
            and "equivalent_within_margin" not in c_equiv["conclusion"]
            and c_equiv["interference_gate"]["flagged_pairs"] == [3]
            and c_equiv["interference_gate"]["flagged_block_ids"] == [1]
            and c_equiv["paired_correct_complete"]["count"] == 10
            and c_equiv["paired_correct_complete"]["wall_ratio_vm_over_wam"]["median"] == 1.0,
            c_wam["conclusion"] + " | " + c_equiv["conclusion"],
        )
        check(
            "regression_interference_diagnostic_qualified",
            c_diag_int["conclusion"].startswith("diagnostic_provisional_descriptive_interference_suspected")
            and "advantage" not in c_diag_int["conclusion"]
            and c_diag_int["interference_gate"]["flagged_pairs"] == [2]
            and c_diag_int["interference_gate"]["flagged_block_ids"] == [0]
            and c_diag_int["interference_gate"]["flagged_block_count"] == 1
            and c_diag_int["interference_gate"]["expected_block_count"] == 2
            and c_diag_int["interference_gate"]["missing_replacement_support"] is True
            and c_diag_int["paired_correct_complete"]["count"] == 3,
            c_diag_int["conclusion"],
        )
        check(
            "regression_interference_markdown_reports_flagged_blocks_and_replacement",
            a_int["summaries_by_cap"]["10s"]["cases_with_interference_confirmatory_suppressed"] == 4
            and a_int["summaries_by_cap"]["120s"]["cases_with_interference_confirmatory_suppressed"] == 1
            and a_int["summaries_by_cap"]["10s"]["interference_flagged_blocks"] == 12
            and a_int["summaries_by_cap"]["120s"]["interference_flagged_blocks"] == 1
            and a_int["interference_confirmatory_gate"]["suppressed_case_count"] == 5
            and a_int["interference_confirmatory_gate"]["flagged_block_count"] == 13
            and a_int["interference_confirmatory_gate"]["missing_replacement_support_case_count"] == 5
            and a_int["interference_confirmatory_gate"]["replacement_blocks_supported"] is False
            and "### 6.1 Confirmatory-Label Gate" in int_md
            and "Flagged Blocks / Expected" in int_md
            and "replacement" in int_md.lower()
            and "provisional/descriptive" in int_md
            and "Confirmatory labels suppressed" in int_md
            and all(cid in int_md for cid in ("c_int_partial", "c_int_all", "c_int_wam", "c_int_equiv", "c_int_diag")),
            str(a_int["summaries_by_cap"]),
        )

    failed = [c for c in checks if not c[1]]
    for name, ok, msg in checks:
        status = "PASS" if ok else "FAIL"
        print(f"[{status}] {name}" + (f" ({msg})" if msg and not ok else ""))
    print(f"Self-test summary: {len(checks) - len(failed)}/{len(checks)} passed")
    return 0 if not failed else 1


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    """Parse CLI arguments."""
    parser = argparse.ArgumentParser(
        description="Analyze completed Ticket 63/64/67 VM vs WAM benchmark results."
    )
    parser.add_argument("--self-test", action="store_true", help="Run synthetic self-tests and exit.")
    parser.add_argument("--manifest", type=Path, help="Path to frozen manifest.json.")
    parser.add_argument(
        "--results",
        type=Path,
        help="Path to completed runner results.jsonl, results.json, or run output directory.",
    )
    parser.add_argument(
        "--run-metadata",
        type=Path,
        default=None,
        help="Optional explicit path to run_metadata.json (auto-detected beside results if omitted).",
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        help="New output directory where analysis.json and ANALYSIS.md will be written.",
    )
    parser.add_argument(
        "--bootstrap-seed",
        type=int,
        default=DEFAULT_BOOTSTRAP_SEED,
        help=f"Reproducible base seed for paired-block bootstrap (default: {DEFAULT_BOOTSTRAP_SEED}).",
    )
    parser.add_argument(
        "--bootstrap-resamples",
        type=int,
        default=DEFAULT_BOOTSTRAP_RESAMPLES,
        help=f"Number of paired-block bootstrap resamples per cell (default: {DEFAULT_BOOTSTRAP_RESAMPLES}).",
    )
    parser.add_argument(
        "--practical-margin-pct",
        type=float,
        default=None,
        help="Override manifest practical_diff_threshold_pct (default: read from manifest, else 5.0).",
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint."""
    args = parse_args(argv)
    if args.self_test:
        return run_self_test()

    if not args.manifest or not args.results or not args.output_dir:
        raise SystemExit("Error: --manifest, --results, and --output-dir are required unless --self-test is passed.")
    if args.bootstrap_resamples <= 0:
        raise SystemExit("Error: --bootstrap-resamples must be positive.")

    analysis = analyze_run(
        manifest_path=args.manifest,
        results_path=args.results,
        run_metadata_path=args.run_metadata,
        bootstrap_seed=args.bootstrap_seed,
        bootstrap_resamples=args.bootstrap_resamples,
        practical_margin_pct=args.practical_margin_pct,
    )
    json_path, md_path = write_outputs(analysis, args.output_dir)
    print(f"Wrote {json_path}")
    print(f"Wrote {md_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
