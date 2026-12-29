#!/usr/bin/env python3
"""Correctness checker and output normalizer for Ticket 64/66 VM vs WAM benchmarks."""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path

# Allow arbitrary-precision integer string conversions (e.g. factorial(50000) ~213k digits).
if hasattr(sys, "set_int_max_str_digits"):
    sys.set_int_max_str_digits(0)


def split_sexpr_list_items(sexpr: str) -> list[str]:
    """Parse a top-level S-expression list `(a b (c d) ...)` into item strings, preserving order and duplicates."""
    s = sexpr.strip()
    if not (s.startswith("(") and s.endswith(")")):
        raise ValueError(f"Expected S-expression list '(...)', got: {s[:80]!r}")
    inner = s[1:-1].strip()
    if not inner:
        return []
    items: list[str] = []
    cur: list[str] = []
    depth = 0
    in_str = False
    esc = False
    for ch in inner:
        if in_str:
            cur.append(ch)
            if esc:
                esc = False
            elif ch == "\\":
                esc = True
            elif ch == '"':
                in_str = False
            continue
        if ch == '"':
            in_str = True
            cur.append(ch)
        elif ch == "(":
            depth += 1
            cur.append(ch)
        elif ch == ")":
            depth -= 1
            if depth < 0:
                raise ValueError(f"Unbalanced ')' in S-expression: {s[:80]!r}")
            cur.append(ch)
        elif ch.isspace() and depth == 0:
            if cur:
                items.append("".join(cur))
                cur.clear()
        else:
            cur.append(ch)
    if depth != 0 or in_str:
        raise ValueError(f"Unclosed S-expression/string: {s[:80]!r}")
    if cur:
        items.append("".join(cur))
    return items


def split_wam_bracket_items(line: str) -> list[str]:
    """Parse WAM `[r1, r2, ...]` line into individual result strings, preserving order and duplicates."""
    t = line.strip()
    if not (t.startswith("[") and t.endswith("]")):
        raise ValueError(f"Expected WAM '[...]' line, got: {t[:80]!r}")
    inner = t[1:-1].strip()
    if not inner:
        return []
    items: list[str] = []
    cur: list[str] = []
    paren_depth = 0
    bracket_depth = 0
    in_str = False
    esc = False
    for ch in inner:
        if in_str:
            cur.append(ch)
            if esc:
                esc = False
            elif ch == "\\":
                esc = True
            elif ch == '"':
                in_str = False
            continue
        if ch == '"':
            in_str = True
            cur.append(ch)
        elif ch == "(":
            paren_depth += 1
            cur.append(ch)
        elif ch == ")":
            paren_depth -= 1
            if paren_depth < 0:
                raise ValueError(f"Unbalanced ')' in WAM bracket line: {t[:80]!r}")
            cur.append(ch)
        elif ch == "[":
            bracket_depth += 1
            cur.append(ch)
        elif ch == "]":
            bracket_depth -= 1
            if bracket_depth < 0:
                raise ValueError(f"Unbalanced ']' in WAM bracket line: {t[:80]!r}")
            cur.append(ch)
        elif ch == "," and paren_depth == 0 and bracket_depth == 0:
            item = "".join(cur).strip()
            if not item:
                raise ValueError(f"Empty item in WAM bracket line: {t[:80]!r}")
            items.append(item)
            cur.clear()
        else:
            cur.append(ch)
    if paren_depth != 0 or bracket_depth != 0 or in_str:
        raise ValueError(f"Unclosed delimiter or string in WAM bracket line: {t[:80]!r}")
    item = "".join(cur).strip()
    if not item:
        raise ValueError(f"Empty trailing item in WAM bracket line: {t[:80]!r}")
    items.append(item)
    return items


def normalize_vm_lines(stdout_text: str) -> list[str]:
    """Extract non-empty result lines from VM stdout without suppressing unexpected lines."""
    if "\x00" in stdout_text:
        raise ValueError("NUL byte in VM stdout")
    if stdout_text == "":
        return []
    lines: list[str] = []
    for idx, raw in enumerate(stdout_text.splitlines()):
        s = raw.strip()
        if not s:
            raise ValueError(f"Unexpected blank line at index {idx} in VM stdout")
        lines.append(s)
    return lines


def normalize_wam_lines(stdout_text: str) -> list[list[str]]:
    """Parse each WAM output line `[r1, r2, ...]` into a list of answer strings."""
    if "\x00" in stdout_text:
        raise ValueError("NUL byte in WAM stdout")
    if stdout_text == "":
        return []
    parsed: list[list[str]] = []
    for idx, raw in enumerate(stdout_text.splitlines()):
        s = raw.strip()
        if not s:
            raise ValueError(f"Unexpected blank line at index {idx} in WAM stdout")
        parsed.append(split_wam_bracket_items(s))
    return parsed


def check_sample(
    case_spec: dict,
    backend: str,
    exit_code: int,
    stdout_text: str,
    stderr_text: str,
    *,
    timed_out: bool = False,
) -> tuple[bool, str, str]:
    """Validate one invocation against its manifest oracle.

    Returns `(ok, verdict, detail)` where `verdict` is one of:
    `PASS`, `FAIL`, `TIMEOUT`, `CRASH`.
    """
    if backend not in ("vm", "wam"):
        raise ValueError(f"Unknown backend: {backend}")

    oracle = case_spec["oracle_kind"]
    expected = case_spec["expected"]

    if timed_out:
        return False, "TIMEOUT", f"deadline exceeded (exit={exit_code})"

    if oracle == "expected_error":
        if exit_code < 0:
            return False, "CRASH", f"expected handled error, got signal {-exit_code} stderr={stderr_text[:160]!r}"
        if exit_code == 0:
            return False, "FAIL", f"expected non-zero exit code, got 0 (stdout={stdout_text[:80]!r})"
        if stdout_text != "":
            return False, "FAIL", f"unexpected stdout on expected_error: {stdout_text[:80]!r}"
        allowed_substrs = expected["stderr_any_of"][backend]
        if any(sub in stderr_text for sub in allowed_substrs):
            return True, "PASS", f"expected error exit={exit_code}"
        return (
            False,
            "FAIL",
            f"exit={exit_code} but stderr missing expected patterns {allowed_substrs}; got {stderr_text[:160]!r}",
        )

    if exit_code != 0:
        return False, "CRASH", f"exit={exit_code} stderr={stderr_text[:160]!r}"

    # Extract normalized per-query answer lists for both backends.
    if backend == "vm":
        try:
            vm_lines = normalize_vm_lines(stdout_text)
        except ValueError as exc:
            return False, "FAIL", f"VM output parse error: {exc}"
        actual_queries = [[line] for line in vm_lines]
    else:
        try:
            actual_queries = normalize_wam_lines(stdout_text)
        except ValueError as exc:
            return False, "FAIL", f"WAM output wrapper parse error: {exc}"

    if oracle == "exact_empty_program":
        if stdout_text == "" and len(actual_queries) == 0:
            return True, "PASS", "empty program produced 0 lines"
        return False, "FAIL", f"expected empty stdout, got {stdout_text[:80]!r}"

    if oracle == "exact_uncollapsed_empty":
        if backend == "vm" and stdout_text == "" and len(actual_queries) == 0:
            return True, "PASS", "VM uncollapsed empty emitted 0 lines"
        if backend == "wam" and actual_queries == [[]]:
            return True, "PASS", "WAM uncollapsed empty emitted []"
        return False, "FAIL", f"unexpected uncollapsed empty output on {backend}: {actual_queries!r}"

    if oracle == "golden_test_true":
        if "❌" in stderr_text:
            return False, "FAIL", f"golden test failure marker in stderr: {stderr_text[:160]!r}"
        exp_lines = expected["lines"]
        if len(actual_queries) != len(exp_lines):
            return (
                False,
                "FAIL",
                f"query count mismatch: expected {len(exp_lines)}, got {len(actual_queries)} ({actual_queries[:3]!r})",
            )
        for idx, (exp_line, act_items) in enumerate(zip(exp_lines, actual_queries)):
            exp_items = split_wam_bracket_items(exp_line)
            if sorted(act_items) != sorted(exp_items):
                return (
                    False,
                    "FAIL",
                    f"line {idx} mismatch: expected {exp_items!r}, got {act_items!r}",
                )
        return True, "PASS", f"{len(exp_lines)} golden line(s) matched"

    if oracle in ("exact_scalar", "exact_scalar_lines", "exact_scalar_by_backend"):
        exp_vals: list[str] = expected[backend] if oracle == "exact_scalar_by_backend" else expected["values"]
        if len(actual_queries) != len(exp_vals):
            return (
                False,
                "FAIL",
                f"query line count mismatch: expected {len(exp_vals)}, got {len(actual_queries)}",
            )
        for idx, (exp_val, act_items) in enumerate(zip(exp_vals, actual_queries)):
            if len(act_items) != 1 or act_items[0] != exp_val:
                return (
                    False,
                    "FAIL",
                    f"line {idx} expected [{exp_val[:60]}], got {[x[:60] for x in act_items]}",
                )
        return True, "PASS", f"{len(exp_vals)} scalar line(s) matched"

    if oracle in ("exact_list_ordered", "exact_multiset_unordered"):
        exp_queries: list[list[str]] = expected["queries"]
        if len(actual_queries) != len(exp_queries):
            return (
                False,
                "FAIL",
                f"query count mismatch: expected {len(exp_queries)}, got {len(actual_queries)}",
            )
        for idx, (exp_items, act_items) in enumerate(zip(exp_queries, actual_queries)):
            if len(act_items) != 1:
                return (
                    False,
                    "FAIL",
                    f"query {idx} expected single collapsed list, got {act_items!r}",
                )
            try:
                parsed_items = split_sexpr_list_items(act_items[0])
            except ValueError as exc:
                return False, "FAIL", f"query {idx} invalid S-expr list: {exc}"
            if oracle == "exact_list_ordered":
                if parsed_items != exp_items:
                    return (
                        False,
                        "FAIL",
                        f"query {idx} ordered list mismatch: expected {exp_items!r}, got {parsed_items!r}",
                    )
            else:
                if sorted(parsed_items) != sorted(exp_items):
                    return (
                        False,
                        "FAIL",
                        f"query {idx} multiset mismatch: expected {sorted(exp_items)!r}, got {sorted(parsed_items)!r}",
                    )
        return True, "PASS", f"{len(exp_queries)} collapsed list(s) matched ({oracle})"

    raise ValueError(f"Unsupported oracle_kind: {oracle}")


def run_self_test() -> int:
    """Verify checker accepts valid normalized outputs and rejects wrong, malformed, or timed-out runs."""
    tests: list[tuple[str, bool, str]] = []

    def expect_verdict(name: str, res: tuple[bool, str, str], exp_ok: bool, exp_verdict: str, note: str) -> None:
        ok, verdict, detail = res
        passed = (ok is exp_ok) and (verdict == exp_verdict)
        tests.append((name, passed, f"{note} (got ok={ok}, verdict={verdict}, detail={detail[:60]})"))

    scalar_case = {"oracle_kind": "exact_scalar", "expected": {"values": ["832040"]}}
    expect_verdict("scalar_vm_pass", check_sample(scalar_case, "vm", 0, "832040\n", ""), True, "PASS", "valid VM scalar")
    expect_verdict("scalar_wam_pass", check_sample(scalar_case, "wam", 0, "[832040]\n", ""), True, "PASS", "valid WAM scalar")
    expect_verdict("scalar_wrong_answer", check_sample(scalar_case, "vm", 0, "832041\n", ""), False, "FAIL", "rejected wrong scalar")
    expect_verdict("scalar_wam_wrong_answer", check_sample(scalar_case, "wam", 0, "[832041]\n", ""), False, "FAIL", "rejected wrong WAM scalar")
    expect_verdict("timeout_sigterm", check_sample(scalar_case, "wam", -15, "", "", timed_out=True), False, "TIMEOUT", "classified SIGTERM timeout")
    expect_verdict("timeout_sigkill_ignored_term", check_sample(scalar_case, "wam", -9, "", "", timed_out=True), False, "TIMEOUT", "classified SIGKILL timeout")
    expect_verdict("exit_124_without_deadline_is_crash", check_sample(scalar_case, "wam", 124, "", "", timed_out=False), False, "CRASH", "rc=124 without deadline is CRASH")
    expect_verdict("scalar_crash", check_sample(scalar_case, "wam", -6, "", "stack overflow"), False, "CRASH", "rejected crash")

    # Malformed WAM bracket outputs and VM outputs
    expect_verdict("malformed_wam_no_brackets", check_sample(scalar_case, "wam", 0, "832040\n", ""), False, "FAIL", "rejected missing brackets")
    expect_verdict("malformed_wam_unclosed_bracket", check_sample(scalar_case, "wam", 0, "[832040\n", ""), False, "FAIL", "rejected unclosed bracket")
    expect_verdict("malformed_wam_double_group", check_sample(scalar_case, "wam", 0, "[832040] [1]\n", ""), False, "FAIL", "rejected multiple bracket groups")
    expect_verdict("malformed_wam_trailing_comma", check_sample(scalar_case, "wam", 0, "[832040, ]\n", ""), False, "FAIL", "rejected trailing comma")
    expect_verdict("malformed_wam_leading_comma", check_sample(scalar_case, "wam", 0, "[, 832040]\n", ""), False, "FAIL", "rejected leading comma")
    expect_verdict("malformed_wam_unbalanced_paren", check_sample(scalar_case, "wam", 0, "[832040) (1]\n", ""), False, "FAIL", "rejected unbalanced paren in WAM")
    expect_verdict("malformed_wam_unclosed_paren", check_sample(scalar_case, "wam", 0, "[(832040]\n", ""), False, "FAIL", "rejected unclosed paren in WAM")
    expect_verdict("malformed_wam_unclosed_str", check_sample(scalar_case, "wam", 0, '["832040]\n', ""), False, "FAIL", "rejected unclosed string in WAM")
    expect_verdict("malformed_vm_blank_line", check_sample(scalar_case, "vm", 0, "832040\n\n", ""), False, "FAIL", "rejected blank line in VM stdout")
    expect_verdict("malformed_wam_blank_line", check_sample(scalar_case, "wam", 0, "[832040]\n\n", ""), False, "FAIL", "rejected blank line in WAM stdout")
    expect_verdict("malformed_nul_byte", check_sample(scalar_case, "vm", 0, "832040\x00\n", ""), False, "FAIL", "rejected NUL byte")

    ordered_case = {"oracle_kind": "exact_list_ordered", "expected": {"queries": [["3", "1", "2", "2", "5"]]}}
    expect_verdict("ordered_pass", check_sample(ordered_case, "wam", 0, "[(3 1 2 2 5)]\n", ""), True, "PASS", "ordered list matched")
    expect_verdict("ordered_wrong_order", check_sample(ordered_case, "vm", 0, "(1 2 2 3 5)\n", ""), False, "FAIL", "rejected reordered list")
    expect_verdict("ordered_missing_dup", check_sample(ordered_case, "wam", 0, "[(3 1 2 5)]\n", ""), False, "FAIL", "rejected missing duplicate")
    expect_verdict("malformed_sexpr_unclosed", check_sample(ordered_case, "vm", 0, "(3 1 2\n", ""), False, "FAIL", "rejected unclosed sexpr")
    expect_verdict("malformed_sexpr_two_lists", check_sample(ordered_case, "vm", 0, "(3 1) (2 2 5)\n", ""), False, "FAIL", "rejected two sexpr lists")

    multiset_case = {"oracle_kind": "exact_multiset_unordered", "expected": {"queries": [["7", "7", "8"]]}}
    expect_verdict("multiset_reordered_pass", check_sample(multiset_case, "vm", 0, "(8 7 7)\n", ""), True, "PASS", "multiset reordered matched")
    expect_verdict("multiset_dedup_rejected", check_sample(multiset_case, "vm", 0, "(7 8)\n", ""), False, "FAIL", "rejected deduplication")

    golden_case = {"oracle_kind": "golden_test_true", "expected": {"lines": ["[true]"]}}
    expect_verdict("golden_vm_pass", check_sample(golden_case, "vm", 0, "true\n", "is 1, should 1. ✅\n"), True, "PASS", "golden VM passed")
    expect_verdict("golden_unexpected_is_stdout", check_sample(golden_case, "vm", 0, "is 1, should 1.\ntrue\n", ""), False, "FAIL", "did not suppress 'is ' on stdout")
    expect_verdict("golden_unexpected_err_stdout", check_sample(golden_case, "vm", 0, "Error: spurious\ntrue\n", ""), False, "FAIL", "did not suppress 'Error' on stdout")
    expect_verdict("golden_unexpected_thread_stdout", check_sample(golden_case, "vm", 0, "thread main panicked\ntrue\n", ""), False, "FAIL", "did not suppress 'thread ' on stdout")
    expect_verdict("golden_stderr_fail_marker", check_sample(golden_case, "vm", 0, "true\n", "is 1, should 2. ❌\n"), False, "FAIL", "rejected ❌ marker in stderr")

    empty_case = {"oracle_kind": "exact_empty_program", "expected": {}}
    expect_verdict("empty_pass", check_sample(empty_case, "vm", 0, "", ""), True, "PASS", "empty program passed")
    expect_verdict("empty_rejects_newline", check_sample(empty_case, "vm", 0, "\n", ""), False, "FAIL", "rejected blank line on empty program")

    err_case = {
        "oracle_kind": "expected_error",
        "expected": {"stderr_any_of": {"vm": ["unclosed '('"], "wam": ["unexpected end of input"]}},
    }
    expect_verdict("err_vm_pass", check_sample(err_case, "vm", 1, "", "Error: unclosed '('"), True, "PASS", "expected error passed")
    expect_verdict("err_unexpected_zero_exit", check_sample(err_case, "vm", 0, "ok\n", ""), False, "FAIL", "rejected rc=0 on expected_error")
    expect_verdict("err_unexpected_stdout", check_sample(err_case, "vm", 1, "unexpected\n", "Error: unclosed '('"), False, "FAIL", "rejected stdout on expected_error")
    expect_verdict("err_signal_crash", check_sample(err_case, "vm", -11, "", "Error: unclosed '('"), False, "CRASH", "rejected signal crash on expected_error")

    failed = [name for name, ok, _ in tests if not ok]
    for name, ok, note in tests:
        print(f"SELF-TEST {name:<36} ok={ok} ({note})")
    if failed:
        print(f"SELF-TEST FAILED: {failed}", file=sys.stderr)
        return 1
    print(f"ALL {len(tests)} CHECKER SELF-TESTS PASSED")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="Validate MeTTa VM/WAM outputs against manifest.")
    parser.add_argument("--self-test", action="store_true", help="Run built-in deliberately-wrong-answer and malformed-output checker tests.")
    parser.add_argument("--manifest", type=Path, help="Path to manifest.json")
    parser.add_argument("--case-id", type=str, help="Case id in manifest")
    parser.add_argument("--backend", choices=("vm", "wam"))
    parser.add_argument("--exit-code", type=int)
    parser.add_argument("--timed-out", action="store_true", help="Mark invocation as timed out by deadline enforcement")
    parser.add_argument("--stdout-file", type=Path)
    parser.add_argument("--stderr-file", type=Path)
    args = parser.parse_args()

    if args.self_test:
        return run_self_test()

    if not all([args.manifest, args.case_id, args.backend, args.exit_code is not None, args.stdout_file, args.stderr_file]):
        parser.error("Provide --self-test OR all of --manifest --case-id --backend --exit-code --stdout-file --stderr-file")

    manifest = json.loads(args.manifest.read_text())
    cases = {c["id"]: c for c in manifest["cases"]}
    if args.case_id not in cases:
        raise SystemExit(f"Unknown case_id: {args.case_id}")
    stdout_text = args.stdout_file.read_text(errors="replace")
    stderr_text = args.stderr_file.read_text(errors="replace")
    ok, verdict, detail = check_sample(
        cases[args.case_id], args.backend, args.exit_code, stdout_text, stderr_text, timed_out=args.timed_out
    )
    print(json.dumps({"case_id": args.case_id, "backend": args.backend, "ok": ok, "verdict": verdict, "detail": detail}))
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
