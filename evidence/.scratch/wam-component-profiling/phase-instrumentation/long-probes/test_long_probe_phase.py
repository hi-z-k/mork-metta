import importlib.util
import io
import json
import os
import stat
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
RUNNER = HERE / "run_long_probe_phase.py"
MATRIX = HERE.parent / "scripts" / "run_phase_matrix.py"
ORACLE = json.loads((HERE / "oracle.json").read_text(encoding="utf-8"))
CASES = {c["id"]: c for c in ORACLE["cases"]}


def load_runner():
    spec = importlib.util.spec_from_file_location("long_probe_runner_test", RUNNER)
    mod = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


def load_matrix():
    spec = importlib.util.spec_from_file_location("run_phase_matrix_for_long_probe_test", MATRIX)
    mod = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


m = load_runner()
pm = load_matrix()


def mk_phase_marker(**overrides):
    obj = {
        "schema": "wam.phase_sample.v1",
        "kind": "phase_sample",
        "phases": {
            "Startup": {"ns": 1, "calls": 1, "segments": 1},
            "SourceRead": {"ns": 2, "calls": 1, "segments": 1},
            "Parse": {"ns": 3, "calls": 1, "segments": 1},
            "LoadCompileInstall": {"ns": 4, "calls": 1, "segments": 1},
            "QueryLowerCompile": {"ns": 5, "calls": 1, "segments": 1},
            "Execute": {"ns": 6, "calls": 1, "segments": 1},
            "Format": {"ns": 7, "calls": 1, "segments": 1},
        },
    }
    obj.update(overrides)
    return obj


class TestIncValidation(unittest.TestCase):
    def test_wam_ordered_pass(self):
        case = CASES["inc_rule_20000"]
        stdout = "".join(f"[{i}]\n" for i in range(2, 20002)).encode()
        r = m.validate_case(case, "wam", stdout, exit_code=0, timed_out=False)
        self.assertTrue(r["oracle_pass"])
        self.assertTrue(r["ordered_sequence_match"])
        self.assertTrue(r["multiset_match"])
        self.assertTrue(r["no_duplicates_actual"])

    def test_vm_ordered_pass(self):
        case = CASES["inc_rule_20000"]
        stdout = "".join(f"{i}\n" for i in range(2, 20002)).encode()
        r = m.validate_case(case, "vm", stdout, exit_code=0, timed_out=False)
        self.assertTrue(r["oracle_pass"])

    def test_wrong_answer_fails(self):
        case = CASES["inc_rule_20000"]
        lines = [f"[{i}]" for i in range(2, 20002)]
        lines[199] = "[999999]"  # wrong value
        stdout = ("\n".join(lines) + "\n").encode()
        r = m.validate_case(case, "wam", stdout, exit_code=0, timed_out=False)
        self.assertFalse(r["oracle_pass"])
        self.assertFalse(r["ordered_sequence_match"])
        self.assertFalse(r["multiset_match"])
        self.assertEqual(r["first_mismatch"]["index"], 199)

    def test_missing_line_fails(self):
        case = CASES["inc_rule_20000"]
        # drop last line
        stdout = "".join(f"[{i}]\n" for i in range(2, 20001)).encode()
        r = m.validate_case(case, "wam", stdout, exit_code=0, timed_out=False)
        self.assertFalse(r["oracle_pass"])
        self.assertFalse(r["count_match"])
        self.assertFalse(r["ordered_sequence_match"])

    def test_duplicate_fails(self):
        case = CASES["inc_rule_20000"]
        lines = [f"[{i}]" for i in range(2, 20002)]
        lines[100] = "[2]"  # duplicate, also makes missing 102
        stdout = ("\n".join(lines) + "\n").encode()
        r = m.validate_case(case, "wam", stdout, exit_code=0, timed_out=False)
        self.assertFalse(r["oracle_pass"])
        self.assertFalse(r["no_duplicates_actual"])
        self.assertIn("2", r["duplicate_values"])

    def test_reordered_fails(self):
        case = CASES["inc_rule_20000"]
        lines = [f"{i}" for i in range(2, 20002)]
        lines[0], lines[1] = lines[1], lines[0]  # swap first two
        stdout = ("\n".join(lines) + "\n").encode()
        r = m.validate_case(case, "vm", stdout, exit_code=0, timed_out=False)
        self.assertFalse(r["oracle_pass"])
        self.assertFalse(r["ordered_sequence_match"])
        self.assertTrue(r["multiset_match"])  # same multiset, wrong order
        self.assertTrue(r["no_duplicates_actual"])
        self.assertTrue(r["count_match"])

    def test_nonzero_exit_fails(self):
        case = CASES["inc_rule_20000"]
        stdout = "".join(f"[{i}]\n" for i in range(2, 20002)).encode()
        r = m.validate_case(case, "wam", stdout, exit_code=1, timed_out=False)
        self.assertFalse(r["oracle_pass"])

    def test_timeout_fails(self):
        case = CASES["inc_rule_20000"]
        stdout = "".join(f"[{i}]\n" for i in range(2, 20002)).encode()
        r = m.validate_case(case, "wam", stdout, exit_code=-9, timed_out=True)
        self.assertFalse(r["oracle_pass"])


class TestCollapseValidation(unittest.TestCase):
    def test_join_none_wam_pass(self):
        case = CASES["join_none_20000"]
        r = m.validate_case(case, "wam", b"[()]\n", exit_code=0, timed_out=False)
        self.assertTrue(r["oracle_pass"])
        self.assertTrue(r["parsed_as_empty_collapse"])
        self.assertTrue(r["multiset_match"])
        self.assertTrue(r["no_duplicates_actual"])

    def test_join_none_vm_pass(self):
        case = CASES["join_none_20000"]
        r = m.validate_case(case, "vm", b"()\n", exit_code=0, timed_out=False)
        self.assertTrue(r["oracle_pass"])

    def test_join_none_nonempty_fails(self):
        case = CASES["join_none_20000"]
        r = m.validate_case(case, "wam", b"[(1)]\n", exit_code=0, timed_out=False)
        self.assertFalse(r["oracle_pass"])
        self.assertFalse(r["parsed_as_empty_collapse"])
        self.assertFalse(r["multiset_match"])

    def test_join_none_duplicate_empty_fails(self):
        case = CASES["join_none_20000"]
        # malformed/duplicative payload should fail strict parsing/semantics
        r = m.validate_case(case, "vm", b"() ()\n", exit_code=0, timed_out=False)
        self.assertFalse(r["oracle_pass"])

    def test_broad_match_wam_pass_sorted(self):
        case = CASES["broad_match_20000"]
        vals = " ".join(str(i) for i in range(10, 20001, 10))
        r = m.validate_case(case, "wam", f"[({vals})]\n".encode(), exit_code=0, timed_out=False)
        self.assertTrue(r["oracle_pass"])
        self.assertTrue(r["count_match"])
        self.assertTrue(r["multiset_match"])
        self.assertTrue(r["no_duplicates_actual"])
        self.assertTrue(r["order_match_informational"])

    def test_broad_match_vm_pass_reordered(self):
        case = CASES["broad_match_20000"]
        vals = [str(i) for i in range(10, 20001, 10)]
        # reverse order - semantically valid (order-insensitive), but order_match informational false
        rev = list(reversed(vals))
        r = m.validate_case(case, "vm", f"({' '.join(rev)})\n".encode(), exit_code=0, timed_out=False)
        self.assertTrue(r["oracle_pass"])
        self.assertTrue(r["multiset_match"])
        self.assertFalse(r["order_match_informational"])

    def test_broad_match_missing_fails(self):
        case = CASES["broad_match_20000"]
        vals = [str(i) for i in range(10, 20001, 10)]
        vals = vals[:-1]  # missing last
        r = m.validate_case(case, "wam", f"[({' '.join(vals)})]\n".encode(), exit_code=0, timed_out=False)
        self.assertFalse(r["oracle_pass"])
        self.assertFalse(r["count_match"])
        self.assertFalse(r["multiset_match"])

    def test_broad_match_wrong_value_fails(self):
        case = CASES["broad_match_20000"]
        vals = [str(i) for i in range(10, 20001, 10)]
        vals[0] = "11"  # wrong
        r = m.validate_case(case, "vm", f"({' '.join(vals)})\n".encode(), exit_code=0, timed_out=False)
        self.assertFalse(r["oracle_pass"])
        self.assertFalse(r["multiset_match"])

    def test_broad_match_duplicate_fails(self):
        case = CASES["broad_match_20000"]
        vals = [str(i) for i in range(10, 20001, 10)]
        vals[1] = vals[0]  # duplicate 10, loses 20
        r = m.validate_case(case, "wam", f"[({' '.join(vals)})]\n".encode(), exit_code=0, timed_out=False)
        self.assertFalse(r["oracle_pass"])
        self.assertFalse(r["no_duplicates_actual"])
        self.assertIn("10", r["duplicate_values"])
        self.assertFalse(r["multiset_match"])

    def test_broad_match_malformed_fails(self):
        case = CASES["broad_match_20000"]
        r = m.validate_case(case, "wam", b"garbage\n", exit_code=0, timed_out=False)
        self.assertFalse(r["oracle_pass"])
        self.assertTrue(r["parse_errors"])


class TestPhaseAndComparison(unittest.TestCase):
    def test_phase_invalid_schema_rejected(self):
        marker = mk_phase_marker(schema="wrong")
        stderr = (json.dumps(marker) + "\n").encode()
        rec = m.collect_phase(pm, stderr, wall_ns=100)
        self.assertTrue(rec["phase_profile_present"])
        self.assertFalse(rec["phase_valid"])
        self.assertTrue(any("bad_schema" in e for e in rec["phase_errors"]))

    def test_phase_missing_marker_fails(self):
        rec = m.collect_phase(pm, b"some stderr\n", wall_ns=100)
        self.assertFalse(rec["phase_profile_present"])
        self.assertFalse(rec["phase_valid"])
        self.assertIn("missing_phase_marker", rec["phase_errors"])

    def test_phase_sum_exceeds_wall_fails(self):
        marker = mk_phase_marker()
        stderr = (json.dumps(marker) + "\n").encode()
        rec = m.collect_phase(pm, stderr, wall_ns=10)  # sum is 28
        self.assertFalse(rec["phase_valid"])
        self.assertTrue(any("phase_sum_exceeds_wall" in e for e in rec["phase_errors"]))

    def test_plain_instrumented_compare_ordered_pass(self):
        case = CASES["inc_rule_20000"]
        stdout = "".join(f"[{i}]\n" for i in range(2, 20002)).encode()
        plain = m.validate_case(case, "wam", stdout, 0, False)
        inst = m.validate_case(case, "wam", stdout, 0, False)
        cmp = m.compare_plain_instrumented(case, "wam", plain, inst)
        self.assertTrue(cmp["pass"])
        self.assertTrue(cmp["semantic_match"])

    def test_plain_instrumented_compare_detects_oracle_failure(self):
        case = CASES["inc_rule_20000"]
        good = "".join(f"[{i}]\n" for i in range(2, 20002)).encode()
        bad_lines = [f"[{i}]" for i in range(2, 20002)]
        bad_lines[0], bad_lines[1] = bad_lines[1], bad_lines[0]
        bad = ("\n".join(bad_lines) + "\n").encode()
        plain = m.validate_case(case, "wam", good, 0, False)
        inst = m.validate_case(case, "wam", bad, 0, False)
        cmp = m.compare_plain_instrumented(case, "wam", plain, inst)
        self.assertFalse(cmp["pass"])
        self.assertFalse(cmp["instrumented_oracle_pass"])

    def test_plain_instrumented_compare_broad_allows_different_order_but_both_must_pass(self):
        case = CASES["broad_match_20000"]
        vals = [str(i) for i in range(10, 20001, 10)]
        plain = m.validate_case(case, "vm", f"({' '.join(vals)})\n".encode(), 0, False)
        inst = m.validate_case(case, "vm", f"({' '.join(reversed(vals))})\n".encode(), 0, False)
        cmp = m.compare_plain_instrumented(case, "vm", plain, inst)
        # both semantically pass oracle (order-insensitive) so comparison passes
        self.assertTrue(plain["oracle_pass"])
        self.assertTrue(inst["oracle_pass"])
        self.assertTrue(cmp["pass"])

    def test_nonzero_exit_reported_as_failure(self):
        case = CASES["join_none_20000"]
        r = m.validate_case(case, "vm", b"()\n", exit_code=2, timed_out=False)
        self.assertFalse(r["oracle_pass"])
        self.assertEqual(r["exit_code"], 2)

class TestProcessOutcomeTaxonomy(unittest.TestCase):
    def test_classifier_stack_overflow_abort(self):
        po = m.load_process_outcome_module()
        stderr = b"thread 'main' has overflowed its stack\nfatal runtime error: stack overflow\n"
        o = po.classify_process_outcome(-6, False, stderr)
        self.assertEqual(o["kind"], "process_abort")
        self.assertEqual(o["stderr_subclass"], "rust_stack_overflow")

    def test_classifier_timeout(self):
        po = m.load_process_outcome_module()
        o = po.classify_process_outcome(-9, True, b"")
        self.assertEqual(o["kind"], "timeout")

    def test_classifier_command_failure_nonzero(self):
        po = m.load_process_outcome_module()
        o = po.classify_process_outcome(2, False, b"some error")
        self.assertEqual(o["kind"], "command_failure")

    def test_classifier_ok(self):
        po = m.load_process_outcome_module()
        o = po.classify_process_outcome(0, False, b"")
        self.assertEqual(o["kind"], "ok")

    def test_aggregate_process_abort_single_pair_failure(self):
        case = CASES["join_none_20000"]
        stdout = b""
        stderr = b"thread 'main' has overflowed its stack\nfatal runtime error: stack overflow, aborting\n"
        plain_v = m.validate_case(case, "wam", stdout, exit_code=-6, timed_out=False)
        inst_v = m.validate_case(case, "wam", stdout, exit_code=-6, timed_out=False)
        po = m.load_process_outcome_module()
        def mk(mode, v):
            outcome = po.classify_process_outcome(-6, False, stderr)
            outcome["stderr_sha256"] = m.sha256_bytes(stderr)
            vv = dict(v)
            vv["outcome"] = outcome
            return {
                "case": case["id"], "backend": "wam", "mode": mode, "iteration": 1, "warmup": False,
                "exit_code": -6, "timed_out": False, "stdout_sha256": "x", "stderr_sha256": m.sha256_bytes(stderr),
                "oracle_pass": vv["oracle_pass"], "validation": vv, "phase": None, "outcome": outcome,
            }
        plain = mk("plain", plain_v)
        inst = mk("instrumented", inst_v)
        inst["phase"] = {"phase_profile_present": False, "phase_valid": False, "phase_errors": ["missing_phase_marker"]}
        cmp = m.compare_plain_instrumented(case, "wam", plain_v, inst_v, "a", "b")
        cmp["iteration"] = 1
        cmp["warmup"] = False
        report = m.aggregate_report(ORACLE, ORACLE, [plain, inst], [cmp], {"schema": "p"})
        kinds = [f["kind"] for f in report["failures"]]
        self.assertEqual(kinds, ["process_abort"])
        self.assertEqual(report["failures"][0]["modes"], ["instrumented", "plain"])
        self.assertEqual(report["failures"][0]["stderr_subclass"], "rust_stack_overflow")
        self.assertNotIn("plain_instrumented_mismatch", kinds)
        self.assertNotIn("oracle_failure", kinds)
        self.assertNotIn("missing_phase", kinds)

    def test_aggregate_timeout_no_oracle_or_phase_noise(self):
        case = CASES["inc_rule_20000"]
        stdout = b""
        plain_v = m.validate_case(case, "wam", stdout, exit_code=-9, timed_out=True)
        inst_v = m.validate_case(case, "wam", stdout, exit_code=-9, timed_out=True)
        po = m.load_process_outcome_module()
        def mk(mode, v):
            outcome = po.classify_process_outcome(-9, True, b"")
            vv = dict(v); vv["outcome"] = outcome
            return {"case": case["id"], "backend": "wam", "mode": mode, "iteration": 1, "warmup": False,
                    "exit_code": -9, "timed_out": True, "oracle_pass": False, "validation": vv,
                    "phase": ({"phase_profile_present": False, "phase_valid": False, "phase_errors": ["missing_phase_marker"]} if mode=="instrumented" else None),
                    "outcome": outcome}
        cmp = m.compare_plain_instrumented(case, "wam", plain_v, inst_v, "a", "b")
        cmp["iteration"] = 1; cmp["warmup"] = False
        report = m.aggregate_report(ORACLE, ORACLE, [mk("plain", plain_v), mk("instrumented", inst_v)], [cmp], {"schema": "p"})
        self.assertEqual([f["kind"] for f in report["failures"]], ["timeout"])

    def test_aggregate_command_failure_nonzero_classified(self):
        case = CASES["inc_rule_20000"]
        stdout = b""
        plain_v = m.validate_case(case, "vm", stdout, exit_code=2, timed_out=False)
        inst_v = m.validate_case(case, "vm", stdout, exit_code=2, timed_out=False)
        po = m.load_process_outcome_module()
        def mk(mode, v):
            outcome = po.classify_process_outcome(2, False, b"usage error")
            vv = dict(v); vv["outcome"] = outcome
            return {"case": case["id"], "backend": "vm", "mode": mode, "iteration": 1, "warmup": False,
                    "exit_code": 2, "timed_out": False, "oracle_pass": False, "validation": vv,
                    "phase": ({"phase_profile_present": False, "phase_valid": False, "phase_errors": ["missing_phase_marker"]} if mode=="instrumented" else None),
                    "outcome": outcome}
        cmp = m.compare_plain_instrumented(case, "vm", plain_v, inst_v, "a", "b")
        cmp["iteration"] = 1; cmp["warmup"] = False
        report = m.aggregate_report(ORACLE, ORACLE, [mk("plain", plain_v), mk("instrumented", inst_v)], [cmp], {"schema": "p"})
        kinds = [f["kind"] for f in report["failures"]]
        self.assertEqual(kinds, ["command_failure"])
        self.assertNotIn("oracle_failure", kinds)

    def test_aggregate_oracle_mismatch_still_reported_when_process_ok(self):
        case = CASES["inc_rule_20000"]
        good = "".join(f"[{i}]\n" for i in range(2, 20002)).encode()
        bad_lines = [f"[{i}]" for i in range(2, 20002)]
        bad_lines[0], bad_lines[1] = bad_lines[1], bad_lines[0]
        bad = ("\n".join(bad_lines) + "\n").encode()
        plain_v = m.validate_case(case, "wam", good, 0, False)
        inst_v = m.validate_case(case, "wam", bad, 0, False)
        po = m.load_process_outcome_module()
        ok = po.classify_process_outcome(0, False, b"")
        def mk(mode, v):
            vv = dict(v); vv["outcome"] = ok
            return {"case": case["id"], "backend": "wam", "mode": mode, "iteration": 1, "warmup": False,
                    "exit_code": 0, "timed_out": False, "oracle_pass": v["oracle_pass"], "validation": vv,
                    "phase": ({"phase_profile_present": True, "phase_valid": True, "phase_errors": []} if mode=="instrumented" else None),
                    "outcome": ok}
        cmp = m.compare_plain_instrumented(case, "wam", plain_v, inst_v, "same", "same")
        cmp["iteration"] = 1; cmp["warmup"] = False
        report = m.aggregate_report(ORACLE, ORACLE, [mk("plain", plain_v), mk("instrumented", inst_v)], [cmp], {"schema": "p"})
        kinds = [f["kind"] for f in report["failures"]]
        self.assertIn("oracle_failure", kinds)
        self.assertNotIn("process_abort", kinds)
        self.assertNotIn("timeout", kinds)

    def test_smoke_replay_saved_abort_stderr_classifies_as_process_abort(self):
        po = m.load_process_outcome_module()
        smoke = HERE / "results" / "smoke-real-host-20261214T000633Z" / "raw" / "stderr"
        for case_id in ("join_none_20000", "broad_match_20000"):
            for mode in ("plain", "instrumented"):
                p = smoke / f"meas-it1-{mode}-wam-{case_id}.err"
                stderr = p.read_bytes()
                # Smoke report shows exit_code -6 for these.
                o = po.classify_process_outcome(-6, False, stderr)
                self.assertEqual(o["kind"], "process_abort", (case_id, mode))
                self.assertEqual(o["stderr_subclass"], "rust_stack_overflow", (case_id, mode))


FAKE_BIN = r'''#!/usr/bin/env python3
import json, os, sys
log = os.environ.get("FAKE_ARGV_LOG")
if log:
    with open(log, "a") as f:
        f.write(json.dumps(sys.argv[1:]) + "\n")
argv = sys.argv[1:]
wam = "--wam" in argv
path = [a for a in argv if not a.startswith("--")]
name = os.path.basename(path[-1]) if path else ""

# counter only for instrumented (phase-profile) invocations
counter_path = os.environ.get("FAKE_PHASE_COUNTER")
phase_n = 0
if os.environ.get("MORK_PHASE_PROFILE") == "1" and counter_path:
    try:
        phase_n = int(open(counter_path).read().strip() or "0")
    except Exception:
        phase_n = 0
    phase_n += 1
    open(counter_path, "w").write(str(phase_n))

behavior_path = os.environ.get("FAKE_BEHAVIOR_JSONL")
behavior = {}
if behavior_path and os.path.exists(behavior_path):
    lines = [l for l in open(behavior_path).read().splitlines() if l.strip()]
    if lines:
        # index by instrumented call number when profiling, else first
        idx = (phase_n - 1) if (os.environ.get("MORK_PHASE_PROFILE") == "1" and phase_n > 0) else 0
        idx = max(0, min(idx, len(lines) - 1))
        try:
            behavior = json.loads(lines[idx])
        except Exception:
            behavior = {}

exit_code = int(behavior.get("exit_code", os.environ.get("FAKE_EXIT_CODE", "0")))
stderr_text = behavior.get("stderr_text", os.environ.get("FAKE_STDERR_TEXT", ""))
phase_json = behavior.get("phase_json", os.environ.get("FAKE_PHASE_JSON", ""))
plain_stderr = behavior.get("plain_stderr_text", os.environ.get("FAKE_PLAIN_STDERR_TEXT", ""))

if os.environ.get("MORK_PHASE_PROFILE") == "1":
    if phase_json:
        print(phase_json, file=sys.stderr)
    if stderr_text:
        print(stderr_text, file=sys.stderr, end="")
else:
    if plain_stderr:
        print(plain_stderr, file=sys.stderr, end="")

if name == "join_none_20000.metta":
    sys.stdout.write("[()]\n" if wam else "()\n")
elif name == "inc_rule_20000.metta":
    for i in range(2, 20002):
        sys.stdout.write((f"[{i}]\n") if wam else (f"{i}\n"))
elif name == "broad_match_20000.metta":
    vals = " ".join(str(i) for i in range(10, 20001, 10))
    sys.stdout.write((f"[({vals})]\n") if wam else (f"({vals})\n"))
else:
    sys.stdout.write("")
sys.exit(exit_code)
'''


def make_fake_bin(td: Path, name: str = "fake_mork") -> Path:
    p = td / name
    p.write_text(FAKE_BIN, encoding="utf-8")
    p.chmod(p.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
    return p


def valid_phase_json():
    return json.dumps(mk_phase_marker())


class TestRealCliSynthetic(unittest.TestCase):
    def setUp(self):
        self.td = Path(tempfile.mkdtemp(prefix="longprobe-test-"))
        self.fake = make_fake_bin(self.td)
        self.argv_log = self.td / "argv.jsonl"
        self.phase_counter = self.td / "phase_counter.txt"
        self.out = self.td / "out"
        self.env_backup = os.environ.copy()

    def tearDown(self):
        os.environ.clear()
        os.environ.update(self.env_backup)
        import shutil
        shutil.rmtree(self.td, ignore_errors=True)

    def _run(self, extra_args, env=None):
        e = os.environ.copy()
        e.update({
            "FAKE_ARGV_LOG": str(self.argv_log),
            "FAKE_PHASE_COUNTER": str(self.phase_counter),
            "FAKE_PHASE_JSON": valid_phase_json(),
        })
        if env:
            e.update(env)
        # run in isolated env by temporarily patching os.environ for main()
        old = os.environ.copy()
        os.environ.clear()
        os.environ.update(e)
        try:
            rc = m.main([
                "--plain-bin", str(self.fake),
                "--instrumented-bin", str(self.fake),
                "--manifest", str(HERE / "manifest.json"),
                "--oracle", str(HERE / "oracle.json"),
                "--inputs-dir", str(HERE / "inputs"),
                "--out", str(self.out),
                "--timeout-cap", "5",
                "--cases", "join_none_20000",
                "--warmups", "0",
                "--iterations", "1",
            ] + list(extra_args))
        finally:
            os.environ.clear()
            os.environ.update(old)
        return rc

    def _load_report(self):
        return json.loads((self.out / "report.json").read_text(encoding="utf-8"))

    def _load_provenance(self):
        return json.loads((self.out / "provenance.json").read_text(encoding="utf-8"))

    def test_real_cli_command_shape_vm_and_wam(self):
        rc = self._run([])
        self.assertEqual(rc, 0)
        argv_lines = [json.loads(l) for l in self.argv_log.read_text().splitlines() if l.strip()]
        # 2 backends * 2 modes = 4 invocations
        self.assertEqual(len(argv_lines), 4)
        # Expect pinned CLI shape: [--wam]? <file.metta> (no --backend/--file)
        saw_vm = False
        saw_wam = False
        for a in argv_lines:
            self.assertNotIn("--backend", a)
            self.assertNotIn("--file", a)
            self.assertTrue(a[-1].endswith("join_none_20000.metta"))
            if "--wam" in a:
                saw_wam = True
                self.assertEqual(a, ["--wam", a[-1]])
            else:
                saw_vm = True
                self.assertEqual(len(a), 1)
        self.assertTrue(saw_vm)
        self.assertTrue(saw_wam)
        report = self._load_report()
        self.assertTrue(report["ok"])

    def test_warmup_invalid_phase_is_gated(self):
        # warmup=1, iterations=1, 1 case, 2 backends => 4 instrumented calls total.
        # First two instrumented calls are warmups (vm,wam) - make them invalid.
        bad_phase = json.dumps(mk_phase_marker(schema="bad"))
        behavior = self.td / "behavior.jsonl"
        behavior.write_text("\n".join([
            json.dumps({"phase_json": bad_phase}),  # warmup vm instrumented
            json.dumps({"phase_json": bad_phase}),  # warmup wam instrumented
            json.dumps({"phase_json": valid_phase_json()}),  # meas vm
            json.dumps({"phase_json": valid_phase_json()}),  # meas wam
        ]) + "\n", encoding="utf-8")
        rc = self._run(["--warmups", "1", "--iterations", "1"], env={"FAKE_BEHAVIOR_JSONL": str(behavior)})
        self.assertNotEqual(rc, 0)
        report = self._load_report()
        self.assertFalse(report["ok"])
        kinds = [f["kind"] for f in report["failures"]]
        self.assertIn("invalid_phase", kinds)
        # ensure the failure is from warmup
        warmup_phase_fails = [f for f in report["failures"] if f["kind"] == "invalid_phase" and f.get("warmup") is True]
        self.assertTrue(warmup_phase_fails)

    def test_nonphase_stderr_mismatch_fails_pair(self):
        # plain emits extra stderr, instrumented does not -> nonphase mismatch
        rc = self._run([], env={"FAKE_PLAIN_STDERR_TEXT": "plain-only\n"})
        self.assertNotEqual(rc, 0)
        report = self._load_report()
        self.assertFalse(report["ok"])
        mismatch = [f for f in report["failures"] if f["kind"] == "plain_instrumented_mismatch"]
        self.assertTrue(mismatch)
        self.assertTrue(any(f["detail"].get("nonphase_stderr_match") is False for f in mismatch))

    def test_tampered_input_fails_before_execution(self):
        tampered_inputs = self.td / "inputs"
        tampered_inputs.mkdir()
        # copy inputs then tamper the selected case
        src = HERE / "inputs" / "join_none_20000.metta"
        dst = tampered_inputs / "join_none_20000.metta"
        dst.write_text(src.read_text(encoding="utf-8") + "\n;; tampered\n", encoding="utf-8")
        rc = self._run(["--inputs-dir", str(tampered_inputs)])
        self.assertEqual(rc, 2)
        # no execution should have happened
        self.assertFalse(self.argv_log.exists())
        # no output dir should be created (verification happens before out dir creation)
        self.assertFalse(self.out.exists())

    def test_existing_output_dir_preserved(self):
        self.out.mkdir(parents=True)
        sentinel = self.out / "sentinel.txt"
        sentinel.write_text("keep me\n", encoding="utf-8")
        rc = self._run([])
        self.assertEqual(rc, 2)
        self.assertTrue(sentinel.exists())
        self.assertEqual(sentinel.read_text(encoding="utf-8"), "keep me\n")
        # runner must not overwrite/create report
        self.assertFalse((self.out / "report.json").exists())

    def test_provenance_records_phase_collector_path_and_hash(self):
        rc = self._run([])
        self.assertEqual(rc, 0)
        prov = self._load_provenance()
        self.assertEqual(prov["phase_collector_path"], str((HERE.parent / "scripts" / "run_phase_matrix.py").resolve()))
        self.assertTrue(isinstance(prov["phase_collector_sha256"], str))
        self.assertEqual(len(prov["phase_collector_sha256"]), 64)
        self.assertEqual(prov["phase_collector_sha256"], m.sha256_file(HERE.parent / "scripts" / "run_phase_matrix.py"))

    def test_answer_tampering_oracle_fails_before_execution(self):
        # Tamper oracle expected answers (same count) so hashes/values don't match manifest.
        tampered_oracle = self.td / "oracle_tampered.json"
        oracle_obj = json.loads((HERE / "oracle.json").read_text(encoding="utf-8"))
        # Tamper join_none_20000 expected_answers_ordered (keep it as empty list? no, better change meaning).
        # For join_none, expected is empty; change to ["1"] would be tampering.
        for c in oracle_obj.get("cases", []):
            if c["id"] == "join_none_20000":
                c["expected_answers_ordered"] = ["1"]
                c["expected_multiset_sorted"] = ["1"]
                c["expected_count"] = 1  # also tamper count to be "same-ish"? but review says "reject same-count altered oracle..."
                # The review says "reject same-count altered oracle before any output dir/process" - so even if count same, reject if altered.
                break
        tampered_oracle.write_text(json.dumps(oracle_obj, indent=2) + "\n", encoding="utf-8")
        rc = self._run(["--oracle", str(tampered_oracle)])
        self.assertEqual(rc, 2)
        self.assertFalse(self.argv_log.exists())
        self.assertFalse(self.out.exists())

    def test_schema_mismatch_fails_before_execution(self):
        tampered_oracle = self.td / "oracle_bad_schema.json"
        oracle_obj = json.loads((HERE / "oracle.json").read_text(encoding="utf-8"))
        oracle_obj["schema"] = "wrong.schema.v0"
        tampered_oracle.write_text(json.dumps(oracle_obj, indent=2) + "\n", encoding="utf-8")
        rc = self._run(["--oracle", str(tampered_oracle)])
        self.assertEqual(rc, 2)
        self.assertFalse(self.argv_log.exists())
        self.assertFalse(self.out.exists())

    def test_clean_case_still_passes_synthetic(self):
        # Explicit clean case check (join_none_20000 synthetic) already covered, but keep explicit.
        rc = self._run(["--cases", "join_none_20000"])
        self.assertEqual(rc, 0)
        self.assertTrue(self.out.exists())
        report = self._load_report()
        self.assertTrue(report["ok"])


class TestProcessOutcomeRegression(unittest.TestCase):
    def test_successful_exit_with_scary_stderr_not_abort(self):
        outcome_mod = m.load_process_outcome_module()
        o = outcome_mod.classify_process_outcome(0, False, b"thread 'main' panicked at 'x'")
        self.assertEqual(o["kind"], "ok")

        # Fallback path (no explicit outcome on sample) with scary stderr file.
        td = tempfile.mkdtemp()
        p = os.path.join(td, "stderr.txt")
        with open(p, "wb") as f:
            f.write(b"thread 'main' panicked at 'x'\nSIGABRT\n")
        sample = {"exit_code": 0, "timed_out": False, "validation": {"exit_code": 0, "timed_out": False, "stderr_path": p}}
        o2 = m._outcome_for_sample(sample)
        self.assertEqual(o2["kind"], "ok")
        self.assertIsNone(o2["stderr_subclass"])

    def test_positive_nonzero_with_abort_like_stderr_is_command_failure(self):
        outcome_mod = m.load_process_outcome_module()
        o = outcome_mod.classify_process_outcome(101, False, b"fatal runtime error: stack overflow")
        self.assertEqual(o["kind"], "command_failure")
        self.assertEqual(o["stderr_subclass"], "rust_stack_overflow")

        # fallback path with stderr file
        import tempfile, os
        td = tempfile.mkdtemp()
        p = os.path.join(td, "stderr.txt")
        with open(p, "wb") as f:
            f.write(b"thread 'main' panicked at 'boom'")
        sample = {"exit_code": 101, "timed_out": False, "validation": {"exit_code": 101, "timed_out": False, "stderr_path": p}}
        o2 = m._outcome_for_sample(sample)
        self.assertEqual(o2["kind"], "command_failure")
        self.assertEqual(o2["stderr_subclass"], "panic_abort")

    def test_negative_exit_still_process_abort(self):
        outcome_mod = m.load_process_outcome_module()
        o = outcome_mod.classify_process_outcome(-6, False, b"stack overflow")
        self.assertEqual(o["kind"], "process_abort")


if __name__ == "__main__":
    unittest.main()
