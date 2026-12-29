#!/usr/bin/env python3
"""Deterministic replacement-block planner for PROTOCOL.md section 3.4.

This module is deliberately additive.  It reads the frozen manifest and a
completed primary ``results.jsonl``, asks ``analyze_results.detect_interference``
which measured samples are interference-suspected, and emits a deterministic
replacement plan.  It never edits the manifest, the primary data, or the
analyzer, and it never executes a benchmark.

Selection rules implemented here:

* A flagged measured sample ``(case_id, pair, backend)`` maps to the original
  2-pair block ``block_id = (pair - 1) // 2``.  Every pair in every affected
  block is replaced, even if only one sample in that block was flagged.
* Flagged timeout/crash samples are included whenever ``detect_interference``
  flags them (the load-average criterion applies regardless of verdict).
* A diagnostic case with exactly three pairs is repeated as a whole cell using
  its original schedule, and is marked ``whole_cell_repeat``.
* Two-pair replacement blocks keep the original manifest order schedule, and
  the planner refuses to emit a 2-pair block whose schedule is not
  one ``vm-first`` plus one ``wam-first``.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path
from typing import Any, Callable

sys.path.insert(0, str(Path(__file__).resolve().parent))
import analyze_results

SCHEMA_VERSION = "replacement-plan-v1"
REPLACEMENT_BLOCK_PAIRS = 2
DIAGNOSTIC_WHOLE_CELL_PAIRS = 3
PREFLIGHT_LOADAVG_MAX = 2.0


# ---------------------------------------------------------------------------
# Small shared helpers
# ---------------------------------------------------------------------------


def sha256_file(path: Path) -> str:
    """Compute the SHA-256 hex digest of a file."""
    h = hashlib.sha256()
    with Path(path).open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def validate_pinned_hash(actual: str, expected: str | None, label: str) -> None:
    """Raise ValueError when a pinned hash does not match the observed value."""
    if expected is None:
        return
    if actual != expected:
        raise ValueError(f"{label} SHA-256 mismatch: expected {expected}, got {actual}")


def _is_warmup_record(rec: dict[str, Any]) -> bool:
    """Mirror the analyzer's warmup exclusion rule."""
    if rec.get("is_warmup") is True:
        return True
    if rec.get("sample_kind") in ("warmup", "session_warmup"):
        return True
    pair = rec.get("pair")
    if isinstance(pair, int) and not isinstance(pair, bool) and pair == 0:
        return True
    return False


def load_jsonl(path: Path) -> list[dict[str, Any]]:
    """Load a JSONL file, rejecting blank/truncated lines instead of repairing them."""
    records: list[dict[str, Any]] = []
    with Path(path).open("r", encoding="utf-8") as f:
        for line_no, line in enumerate(f, start=1):
            text = line.strip()
            if not text:
                raise ValueError(f"Blank JSONL line at {path}:{line_no}")
            try:
                obj = json.loads(text)
            except json.JSONDecodeError as exc:
                raise ValueError(f"Malformed JSONL at {path}:{line_no}: {exc}") from exc
            if not isinstance(obj, dict):
                raise ValueError(f"JSONL record at {path}:{line_no} is not an object")
            records.append(obj)
    return records


def _find_run_metadata(results_path: Path) -> Path | None:
    candidate = Path(results_path).with_name("run_metadata.json")
    return candidate if candidate.is_file() else None


def _find_results_json(results_path: Path) -> Path | None:
    """The frozen runner writes aggregate run_status to results.json, not run_metadata.json."""
    candidate = Path(results_path).with_name("results.json")
    return candidate if candidate.is_file() else None


def _case_commands(case: dict[str, Any]) -> dict[str, list[str]]:
    commands = case.get("commands")
    if not isinstance(commands, dict):
        raise ValueError(f"Case {case.get('id')!r} has no commands mapping")
    for backend in ("vm", "wam"):
        argv = commands.get(backend)
        if not isinstance(argv, list) or not argv or not all(isinstance(x, str) for x in argv):
            raise ValueError(f"Case {case.get('id')!r} has invalid {backend} command: {argv!r}")
    return commands


# ---------------------------------------------------------------------------
# Plan construction
# ---------------------------------------------------------------------------


def _measured_records(
    manifest: dict[str, Any],
    records: list[dict[str, Any]],
) -> tuple[list[dict[str, Any]], int]:
    """Return declared measured records and the count of excluded warmups."""
    by_id = {str(c["id"]): c for c in manifest.get("cases", [])}
    measured: list[dict[str, Any]] = []
    warmups = 0
    for rec in records:
        if _is_warmup_record(rec):
            warmups += 1
            continue
        cid = str(rec.get("case_id"))
        case = by_id.get(cid)
        if case is None:
            raise ValueError(f"Primary result references unknown case_id: {cid!r}")
        pair = rec.get("pair")
        if not isinstance(pair, int) or isinstance(pair, bool):
            raise ValueError(f"{cid}: measured record has non-integer pair={pair!r}")
        expected_pairs = int(case["pairs"])
        if pair < 1 or pair > expected_pairs:
            raise ValueError(
                f"{cid}: measured pair={pair} outside declared 1..{expected_pairs}"
            )
        backend = str(rec.get("backend"))
        if backend not in ("vm", "wam"):
            raise ValueError(f"{cid}: measured record has unknown backend={backend!r}")
        measured.append(rec)
    return measured, warmups


def _schedule_modes(case: dict[str, Any]) -> list[str]:
    schedule = case.get("order_schedule")
    expected_pairs = int(case["pairs"])
    if not isinstance(schedule, list) or len(schedule) != expected_pairs:
        raise ValueError(
            f"Case {case['id']!r}: order_schedule length must equal pairs={expected_pairs}, "
            f"got {schedule!r}"
        )
    modes: list[str] = []
    for idx, mode in enumerate(schedule, start=1):
        if mode not in ("vm-first", "wam-first"):
            raise ValueError(f"Case {case['id']!r} pair {idx}: invalid order mode {mode!r}")
        modes.append(str(mode))
    return modes


def _pair_backends(order_mode: str) -> tuple[str, str]:
    if order_mode == "vm-first":
        return ("vm", "wam")
    if order_mode == "wam-first":
        return ("wam", "vm")
    raise ValueError(f"Invalid order mode: {order_mode!r}")


def _block_balance(case_id: str, block_id: int, modes: list[str]) -> dict[str, Any]:
    """Validate and describe a 2-pair block's order balance."""
    if len(modes) == 2:
        vm_first = sum(1 for m in modes if m == "vm-first")
        wam_first = sum(1 for m in modes if m == "wam-first")
        balanced = vm_first == 1 and wam_first == 1
        if not balanced:
            raise ValueError(
                f"Case {case_id!r} block {block_id}: replacement block is not balanced "
                f"(modes={modes!r}); refusing to emit an unbalanced 2-pair block"
            )
        return {
            "block_id": block_id,
            "pair_count": 2,
            "order_modes": modes,
            "vm_first_count": vm_first,
            "wam_first_count": wam_first,
            "balanced": True,
        }
    if len(modes) == 1:
        return {
            "block_id": block_id,
            "pair_count": 1,
            "order_modes": modes,
            "vm_first_count": sum(1 for m in modes if m == "vm-first"),
            "wam_first_count": sum(1 for m in modes if m == "wam-first"),
            "balanced": None,
            "note": "single-pair tail block; 2-pair balance is not applicable",
        }
    raise ValueError(f"Case {case_id!r} block {block_id}: invalid pair count {len(modes)}")


def _replacement_id(case_id: str, kind: str, block_id: int | None, original_pair: int, backend: str) -> str:
    if kind == "whole_cell_repeat":
        scope = "wc"
    elif kind == "block_replacement":
        if block_id is None:
            raise ValueError("block replacement requires a block_id")
        scope = f"rb{block_id:02d}"
    else:
        raise ValueError(f"Unknown replacement kind: {kind!r}")
    return f"{case_id}::{scope}::orig-p{original_pair:02d}::{backend}"


def _warmup_entries(case_id: str) -> list[dict[str, Any]]:
    entries: list[dict[str, Any]] = []
    for backend in ("vm", "wam"):
        entries.append(
            {
                "replacement_id": f"{case_id}::warmup::{backend}",
                "replacement_pair": 0,
                "original_pair": None,
                "original_block_id": None,
                "order_mode": "warmup",
                "backend": backend,
                "sample_role": "per_case_warmup",
            }
        )
    return entries


def _block_flagged_samples(
    case_flags: list[dict[str, Any]],
    block_ids: set[int],
) -> list[dict[str, Any]]:
    return [
        {
            "case_id": flag["case_id"],
            "pair": flag["pair"],
            "backend": flag["backend"],
            "block_id": (flag["pair"] - 1) // REPLACEMENT_BLOCK_PAIRS,
            "reasons": list(flag["reasons"]),
        }
        for flag in case_flags
        if ((flag["pair"] - 1) // REPLACEMENT_BLOCK_PAIRS) in block_ids
    ]


def _make_entry(
    *,
    case_id: str,
    kind: str,
    block_id: int | None,
    original_pair: int,
    order_mode: str,
    backend: str,
    replacement_pair: int,
    replacement_id: str,
    flagged_samples: list[dict[str, Any]],
) -> dict[str, Any]:
    return {
        "replacement_id": replacement_id,
        "replacement_kind": kind,
        "replacement_pair": replacement_pair,
        "original_pair": original_pair,
        "original_block_id": block_id if block_id is not None else (original_pair - 1) // REPLACEMENT_BLOCK_PAIRS,
        "order_mode": order_mode,
        "backend": backend,
        "block_flagged_samples": flagged_samples,
    }


def _case_plan(case: dict[str, Any], case_flags: list[dict[str, Any]]) -> dict[str, Any]:
    cid = str(case["id"])
    modes = _schedule_modes(case)
    expected_pairs = int(case["pairs"])
    block_ids = sorted({(flag["pair"] - 1) // REPLACEMENT_BLOCK_PAIRS for flag in case_flags})

    if expected_pairs == DIAGNOSTIC_WHOLE_CELL_PAIRS:
        kind = "whole_cell_repeat"
        all_flags = _block_flagged_samples(case_flags, set(block_ids))
        entries: list[dict[str, Any]] = []
        for original_pair in range(1, expected_pairs + 1):
            mode = modes[original_pair - 1]
            block_id = (original_pair - 1) // REPLACEMENT_BLOCK_PAIRS
            for backend in _pair_backends(mode):
                entries.append(
                    _make_entry(
                        case_id=cid,
                        kind=kind,
                        block_id=None,
                        original_pair=original_pair,
                        order_mode=mode,
                        backend=backend,
                        replacement_pair=original_pair,
                        replacement_id=_replacement_id(cid, kind, None, original_pair, backend),
                        flagged_samples=all_flags,
                    )
                )
        balance = []
        for block_id in sorted({(p - 1) // REPLACEMENT_BLOCK_PAIRS for p in range(1, expected_pairs + 1)}):
            block_modes = [
                modes[p - 1]
                for p in range(1, expected_pairs + 1)
                if (p - 1) // REPLACEMENT_BLOCK_PAIRS == block_id
            ]
            balance.append(_block_balance(cid, block_id, block_modes))
        blocks = [
            {
                "plan_block_index": 0,
                "replacement_kind": kind,
                "whole_cell_repeat": True,
                "affected_block_ids": block_ids,
                "included_original_block_ids": sorted(
                    {(p - 1) // REPLACEMENT_BLOCK_PAIRS for p in range(1, expected_pairs + 1)}
                ),
                "original_pairs": list(range(1, expected_pairs + 1)),
                "block_balance": balance,
                "flagged_samples": all_flags,
                "entries": entries,
            }
        ]
        return {
            "case_id": cid,
            "group": case.get("group"),
            "category": case.get("category"),
            "cap_s": case.get("cap_s"),
            "expected_pairs": expected_pairs,
            "replacement_kind": kind,
            "whole_cell_repeat": True,
            "affected_block_ids": block_ids,
            "affected_pairs": sorted({int(f["pair"]) for f in case_flags}),
            "flagged_samples": all_flags,
            "warmup": {
                "pair": 0,
                "sample_kind": "warmup",
                "is_warmup": True,
                "entries": _warmup_entries(cid),
            },
            "blocks": blocks,
            "planned_measured_samples": len(entries),
        }

    kind = "block_replacement"
    blocks_out: list[dict[str, Any]] = []
    replacement_pair = 1
    for plan_block_index, block_id in enumerate(block_ids):
        original_pairs = [
            p
            for p in range(1, expected_pairs + 1)
            if (p - 1) // REPLACEMENT_BLOCK_PAIRS == block_id
        ]
        block_modes = [modes[p - 1] for p in original_pairs]
        balance = _block_balance(cid, block_id, block_modes)
        block_flags = _block_flagged_samples(case_flags, {block_id})
        entries: list[dict[str, Any]] = []
        for original_pair in original_pairs:
            mode = modes[original_pair - 1]
            for backend in _pair_backends(mode):
                entries.append(
                    _make_entry(
                        case_id=cid,
                        kind=kind,
                        block_id=block_id,
                        original_pair=original_pair,
                        order_mode=mode,
                        backend=backend,
                        replacement_pair=replacement_pair,
                        replacement_id=_replacement_id(cid, kind, block_id, original_pair, backend),
                        flagged_samples=block_flags,
                    )
                )
            replacement_pair += 1
        blocks_out.append(
            {
                "plan_block_index": plan_block_index,
                "replacement_kind": kind,
                "whole_cell_repeat": False,
                "block_id": block_id,
                "affected_block_ids": [block_id],
                "original_pairs": original_pairs,
                "block_balance": balance,
                "flagged_samples": block_flags,
                "entries": entries,
            }
        )

    measured_count = sum(len(b["entries"]) for b in blocks_out)
    return {
        "case_id": cid,
        "group": case.get("group"),
        "category": case.get("category"),
        "cap_s": case.get("cap_s"),
        "expected_pairs": expected_pairs,
        "replacement_kind": kind,
        "whole_cell_repeat": False,
        "affected_block_ids": block_ids,
        "affected_pairs": sorted({int(f["pair"]) for f in case_flags}),
        "flagged_samples": _block_flagged_samples(case_flags, set(block_ids)),
        "warmup": {
            "pair": 0,
            "sample_kind": "warmup",
            "is_warmup": True,
            "entries": _warmup_entries(cid),
        },
        "blocks": blocks_out,
        "planned_measured_samples": measured_count,
    }


def _binary_record(manifest: dict[str, Any], binary_sha_expected: str | None) -> dict[str, Any]:
    pins = manifest.get("pins", {})
    pinned_sha = pins.get("release_binary_sha256")
    if not isinstance(pinned_sha, str) or not pinned_sha:
        raise ValueError("Manifest pins.release_binary_sha256 is missing")
    candidate_paths = [
        pins.get("release_binary_container"),
        pins.get("release_binary_host"),
    ]
    resolved_path: str | None = None
    observed_sha: str | None = None
    for candidate in candidate_paths:
        if not candidate:
            continue
        path = Path(str(candidate))
        if path.is_file():
            resolved_path = str(path.resolve())
            observed_sha = sha256_file(path)
            if observed_sha != pinned_sha:
                raise ValueError(
                    f"Binary SHA-256 mismatch at {path}: pinned {pinned_sha}, observed {observed_sha}"
                )
            break
    effective_sha = observed_sha if observed_sha is not None else pinned_sha
    validate_pinned_hash(effective_sha, binary_sha_expected, "release binary")
    return {
        "path": resolved_path or str(pins.get("release_binary_container") or pins.get("release_binary_host") or ""),
        "container_path": pins.get("release_binary_container"),
        "host_path": pins.get("release_binary_host"),
        "sha256": pinned_sha,
        "observed_sha256": observed_sha,
        "verified_on_disk": observed_sha is not None,
    }


def build_plan(
    manifest: dict[str, Any],
    records: list[dict[str, Any]],
    *,
    manifest_path: Path,
    results_path: Path,
    manifest_sha256: str | None = None,
    results_sha256: str | None = None,
    run_metadata: dict[str, Any] | None = None,
    run_metadata_path: Path | None = None,
    binary_sha_expected: str | None = None,
    loadavg_fn: Callable[[], tuple[float, float, float]] | None = None,
) -> dict[str, Any]:
    """Build a deterministic replacement plan from frozen inputs.

    ``loadavg_fn`` is accepted only so self-tests can assert that planning does
    not consult the host; the plan never contains a live load average.
    """
    del loadavg_fn  # Planning is deliberately independent of current host load.

    manifest_path = Path(manifest_path)
    results_path = Path(results_path)
    actual_manifest_sha = sha256_file(manifest_path)
    actual_results_sha = sha256_file(results_path)
    validate_pinned_hash(actual_manifest_sha, manifest_sha256, "manifest")
    validate_pinned_hash(actual_results_sha, results_sha256, "primary results")

    if run_metadata is not None:
        recorded_manifest_sha = run_metadata.get("manifest_sha256")
        if isinstance(recorded_manifest_sha, str) and recorded_manifest_sha != actual_manifest_sha:
            raise ValueError(
                "Primary run_metadata manifest_sha256 does not match the current manifest: "
                f"{recorded_manifest_sha} != {actual_manifest_sha}"
            )
        recorded_binary_sha = run_metadata.get("binary_sha256")
        pinned_binary_sha = manifest.get("pins", {}).get("release_binary_sha256")
        if (
            isinstance(recorded_binary_sha, str)
            and isinstance(pinned_binary_sha, str)
            and recorded_binary_sha != pinned_binary_sha
        ):
            raise ValueError(
                "Primary run_metadata binary_sha256 does not match manifest pins: "
                f"{recorded_binary_sha} != {pinned_binary_sha}"
            )

    # run_metadata.json may omit run_status; the frozen runner records it in the
    # sibling aggregate results.json instead.
    run_status = run_metadata.get("run_status") if run_metadata else None
    results_json_obj: dict[str, Any] | None = None
    results_json_path = _find_results_json(results_path)
    if results_json_path is not None:
        loaded_results_json = json.loads(results_json_path.read_text(encoding="utf-8"))
        if isinstance(loaded_results_json, dict):
            results_json_obj = loaded_results_json
            aggregate_status = results_json_obj.get("run_status")
            if run_status is not None and aggregate_status is not None and aggregate_status != run_status:
                raise ValueError(
                    "Primary run_metadata run_status contradicts results.json: "
                    f"{run_status!r} vs {aggregate_status!r}"
                )
            if run_status is None:
                run_status = aggregate_status
    if run_status != "completed":
        evidence = (
            f"run_metadata={run_metadata.get('run_status') if run_metadata else None!r}, "
            f"results_json={results_json_obj.get('run_status') if results_json_obj else None!r}"
        )
        raise ValueError(
            "A completed primary run is required before replacement planning "
            f"({evidence})"
        )

    measured, warmup_count = _measured_records(manifest, records)
    reasons = analyze_results.detect_interference(measured)

    case_flags: dict[str, list[dict[str, Any]]] = {}
    for (cid, pair, backend), reason_list in reasons.items():
        cid = str(cid)
        case_flags.setdefault(cid, []).append(
            {
                "case_id": cid,
                "pair": int(pair),
                "backend": str(backend),
                "reasons": list(reason_list),
            }
        )
    backend_rank = {"vm": 0, "wam": 1}
    for flags in case_flags.values():
        flags.sort(key=lambda f: (f["pair"], backend_rank.get(f["backend"], 9), f["backend"]))

    cases_out: list[dict[str, Any]] = []
    for case in manifest.get("cases", []):
        cid = str(case["id"])
        flags = case_flags.get(cid, [])
        if not flags:
            continue
        _case_commands(case)  # fail early on unusable commands
        cases_out.append(_case_plan(case, flags))

    binary = _binary_record(manifest, binary_sha_expected)
    pins = manifest.get("pins", {})
    metadata_path = str(run_metadata_path.resolve()) if run_metadata_path is not None else None
    metadata_sha = (
        sha256_file(run_metadata_path)
        if run_metadata_path is not None and Path(run_metadata_path).is_file()
        else None
    )

    flagged_samples = [
        flag
        for case in cases_out
        for flag in case["flagged_samples"]
    ]
    flagged_samples.sort(key=lambda f: (str(f["case_id"]), f["pair"], backend_rank.get(f["backend"], 9)))

    total_blocks = sum(len(case["blocks"]) for case in cases_out)
    total_measured = sum(case["planned_measured_samples"] for case in cases_out)
    return {
        "schema_version": SCHEMA_VERSION,
        "status": "replacement_required" if cases_out else "no_replacement_required",
        "selection_policy": {
            "protocol_section": "PROTOCOL.md 3.4.4",
            "detector": "analyze_results.detect_interference",
            "block_rule": "block_id = (original_pair - 1) // 2",
            "block_expansion": "every pair in every affected 2-pair block is repeated",
            "flagged_verdict_scope": "any flagged measured sample, including TIMEOUT/CRASH",
            "diagnostic_rule": (
                "case with exactly 3 pairs repeats the whole 3-pair cell with its original schedule"
            ),
            "order_rule": "replacement blocks reuse the manifest order_schedule; 2-pair blocks must be balanced",
        },
        "preflight": {
            "max_loadavg_1m_exclusive": PREFLIGHT_LOADAVG_MAX,
            "criterion": "host /proc/loadavg 1-minute value must be < 2.0 before each block",
        },
        "inputs": {
            "manifest": {
                "path": str(manifest_path.resolve()),
                "sha256": actual_manifest_sha,
                "protocol_version": manifest.get("protocol_version"),
                "manifest_seed": manifest.get("manifest_seed"),
                "schedule_seed": manifest.get("schedule_seed"),
                "main_pairs": manifest.get("main_pairs"),
                "diag_pairs": manifest.get("diag_pairs"),
            },
            "primary_results": {
                "path": str(results_path.resolve()),
                "sha256": actual_results_sha,
                "record_count": len(records),
                "measured_record_count": len(measured),
                "warmup_records_excluded": warmup_count,
            },
            "run_metadata": {
                "path": metadata_path,
                "sha256": metadata_sha,
                "run_status": run_status,
                "status_source": (
                    "run_metadata.json" if run_metadata and run_metadata.get("run_status") else "results.json"
                ),
                "started_at_utc": (
                    (run_metadata or {}).get("started_at_utc")
                    or (results_json_obj or {}).get("started_at_utc")
                ),
                "finished_at_utc": (
                    (run_metadata or {}).get("finished_at_utc")
                    or (results_json_obj or {}).get("finished_at_utc")
                ),
            },
            "binary": binary,
            "pins": pins,
        },
        "environment": {
            "protocol_version": manifest.get("protocol_version"),
            "cpu_affinity": manifest.get("cpu_affinity", pins.get("cpu_affinity", [0])),
            "kill_grace_s": manifest.get("kill_grace_s", pins.get("kill_grace_s", 5.0)),
            "warmup_policy": manifest.get("warmup_policy", "per_case"),
            "per_case_warmup_pairs": manifest.get("per_case_warmup_pairs", 1),
            "execution_cwd": "/repo",
            "note": (
                "The runner must execute in the same /bench,/repo environment as the primary run; "
                "manifest case command paths are preserved verbatim."
            ),
        },
        "summary": {
            "selected_case_count": len(cases_out),
            "selected_block_count": total_blocks,
            "planned_measured_sample_count": total_measured,
            "planned_warmup_sample_count": 2 * len(cases_out),
            "flagged_sample_count": len(flagged_samples),
            "flagged_blocks_by_case": {
                case["case_id"]: case["affected_block_ids"] for case in cases_out
            },
        },
        "flagged_samples": flagged_samples,
        "cases": cases_out,
    }


# ---------------------------------------------------------------------------
# Exclusive plan output
# ---------------------------------------------------------------------------


def write_plan_exclusive(plan: dict[str, Any], path: Path) -> str:
    """Write a plan to a new file, refusing to overwrite anything."""
    path = Path(path)
    if path.exists():
        raise FileExistsError(f"Refusing to overwrite existing plan: {path}")
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("x", encoding="utf-8") as f:
        json.dump(plan, f, indent=2, sort_keys=True)
        f.write("\n")
    return sha256_file(path)


# ---------------------------------------------------------------------------
# Self-tests (synthetic fixtures only; no benchmark execution)
# ---------------------------------------------------------------------------


def _selftest_case(cid: str, pairs: int, cap_s: float, schedule: list[str]) -> dict[str, Any]:
    return {
        "id": cid,
        "group": "selftest",
        "category": "diagnostic_120s" if pairs == 3 else "selftest",
        "host_path": f"/nonexistent/{cid}.metta",
        "container_path": f"/nonexistent/{cid}.metta",
        "sha256": "0" * 64,
        "byte_len": 1,
        "auxiliary_inputs": [],
        "oracle_kind": "exact_scalar",
        "expected": {"values": ["42"]},
        "cap_s": cap_s,
        "kill_grace_s": 0.5,
        "cpu_affinity": [0],
        "pairs": pairs,
        "order_schedule": schedule,
        "commands": {
            "vm": ["/nonexistent/mork-metta", f"/nonexistent/{cid}.metta"],
            "wam": ["/nonexistent/mork-metta", "--wam", f"/nonexistent/{cid}.metta"],
        },
    }


def _selftest_record(
    cid: str,
    pair: int,
    backend: str,
    *,
    load1: float,
    verdict: str = "PASS",
    ok: bool = True,
    timed_out: bool = False,
    wall_s: float = 0.2,
    cpu_s: float = 0.15,
) -> dict[str, Any]:
    return {
        "case_id": cid,
        "pair": pair,
        "backend": backend,
        "loadavg_1m_pre": load1,
        "verdict": verdict,
        "ok": ok,
        "timed_out": timed_out,
        "wall_s": wall_s,
        "cpu_s": cpu_s,
        "is_warmup": False,
        "sample_kind": "measured",
    }


def run_self_test() -> int:
    """Exercise flagged-block selection, diagnostics, determinism, hashes, and no-overwrite."""
    import tempfile

    results: list[tuple[str, bool, str]] = []

    def check(name: str, cond: bool, note: str) -> None:
        results.append((name, bool(cond), note))

    with tempfile.TemporaryDirectory(prefix="bench63_plan_selftest_") as td:
        tmp = Path(td)
        manifest = {
            "protocol_version": "selftest",
            "manifest_seed": 1,
            "schedule_seed": 2,
            "main_pairs": 4,
            "diag_pairs": 3,
            "warmup_policy": "per_case",
            "per_case_warmup_pairs": 1,
            "cpu_affinity": [0],
            "kill_grace_s": 0.5,
            "pins": {
                "release_binary_container": str(tmp / "missing_bin"),
                "release_binary_host": str(tmp / "missing_bin_host"),
                "release_binary_sha256": "a" * 64,
            },
            "cases": [
                _selftest_case("c_block", 4, 10, ["vm-first", "wam-first", "wam-first", "vm-first"]),
                _selftest_case("c_diag", 3, 120, ["vm-first", "wam-first", "wam-first"]),
                _selftest_case("c_clean", 4, 10, ["vm-first", "wam-first", "wam-first", "vm-first"]),
            ],
        }
        records = [
            _selftest_record("c_block", 1, "vm", load1=2.10),
            _selftest_record(
                "c_block", 4, "wam", load1=2.20, verdict="TIMEOUT", ok=False, timed_out=True
            ),
            _selftest_record("c_diag", 2, "vm", load1=2.30),
            _selftest_record("c_clean", 1, "vm", load1=0.10),
            _selftest_record("c_clean", 1, "wam", load1=0.10),
            _selftest_record("c_clean", 2, "vm", load1=0.10),
            _selftest_record("c_clean", 2, "wam", load1=0.10),
            _selftest_record("c_clean", 3, "vm", load1=0.10),
            _selftest_record("c_clean", 3, "wam", load1=0.10),
            _selftest_record("c_clean", 4, "vm", load1=0.10),
            _selftest_record("c_clean", 4, "wam", load1=0.10),
        ]
        manifest_path = tmp / "manifest.json"
        results_path = tmp / "results.jsonl"
        manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
        results_path.write_text(
            "\n".join(json.dumps(r) for r in records) + "\n", encoding="utf-8"
        )

        plan = build_plan(
            manifest,
            records,
            manifest_path=manifest_path,
            results_path=results_path,
            run_metadata={"run_status": "completed"},
        )
        by_case = {c["case_id"]: c for c in plan["cases"]}

        # 1. Flagged 2-pair block selection, including a flagged timeout sample.
        block_case = by_case.get("c_block")
        check("flagged_block_case_selected", block_case is not None, "c_block missing")
        if block_case is not None:
            check(
                "flagged_block_maps_to_original_blocks",
                block_case["affected_block_ids"] == [0, 1],
                f"blocks={block_case['affected_block_ids']}",
            )
            check(
                "timeout_flagged_sample_included",
                any(
                    f["pair"] == 4 and f["backend"] == "wam" for f in block_case["flagged_samples"]
                ),
                f"flags={block_case['flagged_samples']}",
            )
            original_pairs = {
                entry["original_pair"]
                for block in block_case["blocks"]
                for entry in block["entries"]
            }
            check(
                "all_affected_block_pairs_included",
                original_pairs == {1, 2, 3, 4},
                f"pairs={sorted(original_pairs)}",
            )
            check(
                "explicit_replacement_identities",
                all(
                    entry["replacement_id"].startswith("c_block::rb")
                    for block in block_case["blocks"]
                    for entry in block["entries"]
                ),
                "unexpected replacement id format",
            )
            balanced = all(
                block["block_balance"]["balanced"] is True for block in block_case["blocks"]
            )
            check("balanced_replacement_blocks", balanced, "2-pair block balance failed")

        # 2. Three-pair diagnostic whole-cell repeat with original schedule.
        diag = by_case.get("c_diag")
        check("diagnostic_case_selected", diag is not None, "c_diag missing")
        if diag is not None:
            check(
                "diagnostic_whole_cell_repeat",
                diag["replacement_kind"] == "whole_cell_repeat"
                and diag["whole_cell_repeat"] is True
                and len(diag["blocks"]) == 1,
                f"kind={diag.get('replacement_kind')} blocks={len(diag.get('blocks', []))}",
            )
            entries = diag["blocks"][0]["entries"]
            check(
                "diagnostic_original_schedule_three_pairs",
                [e["original_pair"] for e in entries] == [1, 1, 2, 2, 3, 3]
                and [e["order_mode"] for e in entries] == ["vm-first", "vm-first", "wam-first", "wam-first", "wam-first", "wam-first"],
                f"entries={[(e['original_pair'], e['order_mode']) for e in entries]}",
            )
            check(
                "diagnostic_all_flags_linked",
                len(diag["flagged_samples"]) == 1,
                f"flags={diag['flagged_samples']}",
            )

        # 3. Unflagged case is not selected.
        check("clean_case_omitted", "c_clean" not in by_case, f"cases={list(by_case)}")

        # 4. Determinism: same inputs produce byte-identical canonical JSON.
        plan_again = build_plan(
            manifest,
            records,
            manifest_path=manifest_path,
            results_path=results_path,
            run_metadata={"run_status": "completed"},
        )
        check(
            "deterministic_plan",
            json.dumps(plan, sort_keys=True) == json.dumps(plan_again, sort_keys=True),
            "plans differ",
        )

        # 5. Hash pin validation.
        actual = sha256_file(manifest_path)
        try:
            validate_pinned_hash(actual, actual, "manifest")
            hash_ok = True
        except ValueError:
            hash_ok = False
        try:
            validate_pinned_hash(actual, "0" * 64, "manifest")
            hash_rejected = False
        except ValueError:
            hash_rejected = True
        check("hash_pin_accepts_match", hash_ok, "matching pin rejected")
        check("hash_pin_rejects_mismatch", hash_rejected, "mismatched pin accepted")
        try:
            build_plan(
                manifest,
                records,
                manifest_path=manifest_path,
                results_path=results_path,
                run_metadata={"run_status": "completed"},
                manifest_sha256="0" * 64,
            )
            plan_hash_mismatch_rejected = False
        except ValueError:
            plan_hash_mismatch_rejected = True
        check(
            "planner_rejects_mismatched_manifest_pin",
            plan_hash_mismatch_rejected,
            "build_plan accepted a mismatched manifest pin",
        )

        # 6. Exclusive plan output: never overwrite.
        plan_path = tmp / "plan.json"
        write_plan_exclusive(plan, plan_path)
        try:
            write_plan_exclusive(plan, plan_path)
            overwrite_rejected = False
        except FileExistsError:
            overwrite_rejected = True
        check("plan_output_no_overwrite", overwrite_rejected, "existing plan overwritten")

    passed = sum(1 for _, ok, _ in results if ok)
    for name, ok, note in results:
        print(f"{'PASS' if ok else 'FAIL'}\t{name}" + ("" if ok else f"\t{note}"))
    print(f"\n{passed}/{len(results)} replacement plan self-tests passed")
    return 0 if passed == len(results) else 1


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Build a deterministic PROTOCOL.md 3.4 replacement plan."
    )
    parser.add_argument(
        "--manifest",
        default=str(Path(__file__).resolve().parent / "manifest.json"),
        help="Frozen manifest JSON (default: manifest.json beside this script)",
    )
    parser.add_argument("--primary-results", help="Completed primary results.jsonl")
    parser.add_argument("--output", help="New plan JSON path (must not exist)")
    parser.add_argument("--run-metadata", help="Optional primary run_metadata.json")
    parser.add_argument("--manifest-sha256", help="Expected manifest SHA-256 pin")
    parser.add_argument("--primary-results-sha256", help="Expected primary results SHA-256 pin")
    parser.add_argument("--binary-sha256", help="Expected release binary SHA-256 pin")
    parser.add_argument("--self-test", action="store_true", help="Run synthetic self-tests")
    args = parser.parse_args(argv)

    if args.self_test:
        return run_self_test()
    if not args.primary_results or not args.output:
        parser.error("--primary-results and --output are required unless --self-test is used")

    manifest_path = Path(args.manifest)
    results_path = Path(args.primary_results)
    metadata_path = Path(args.run_metadata) if args.run_metadata else _find_run_metadata(results_path)
    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        if not isinstance(manifest, dict):
            raise ValueError("Manifest root is not a JSON object")
        records = load_jsonl(results_path)
        run_metadata = (
            json.loads(metadata_path.read_text(encoding="utf-8"))
            if metadata_path is not None
            else None
        )
        plan = build_plan(
            manifest,
            records,
            manifest_path=manifest_path,
            results_path=results_path,
            run_metadata=run_metadata,
            run_metadata_path=metadata_path,
            binary_sha_expected=args.binary_sha256,
            manifest_sha256=args.manifest_sha256,
            results_sha256=args.primary_results_sha256,
        )
        plan_sha = write_plan_exclusive(plan, Path(args.output))
    except (OSError, ValueError, KeyError, json.JSONDecodeError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2

    summary = plan["summary"]
    print(
        f"PLAN OK: {args.output}\n"
        f"  manifest_sha256={plan['inputs']['manifest']['sha256']}\n"
        f"  primary_results_sha256={plan['inputs']['primary_results']['sha256']}\n"
        f"  binary_sha256={plan['inputs']['binary']['sha256']}\n"
        f"  selected_cases={summary['selected_case_count']} "
        f"selected_blocks={summary['selected_block_count']} "
        f"measured_samples={summary['planned_measured_sample_count']} "
        f"warmups={summary['planned_warmup_sample_count']}\n"
        f"  plan_sha256={plan_sha}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
