#!/usr/bin/env python3
"""Synthetic test suite for the isolated 3-role benchmark harness (bench.py)."""
from __future__ import annotations

import hashlib
import json
import os
import shutil
import stat
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HARNESS_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(HARNESS_DIR))

import bench  # noqa: E402


FAKE_BIN_SCRIPT = """#!/usr/bin/env python3
import os
import sys
import time
from pathlib import Path

args = sys.argv[1:]
is_wam = False
if args and args[0] == "--wam":
    is_wam = True
    args = args[1:]
inp = Path(args[0])
mode = os.environ.get("SYNTH_MODE", "ok")
role = os.environ.get("SYNTH_ROLE", "wam" if is_wam else "vm")

if mode == "timeout":
    sys.stdout.write("partial-out\\n")
    sys.stdout.flush()
    sys.stderr.write("partial-err\\n")
    sys.stderr.flush()
    time.sleep(10.0)
    sys.exit(0)

if mode == "bad_stderr":
    sys.stderr.write("unexpected warning\\n")

name = inp.name
if name == "facts_only_20000.metta":
    pass
elif name == "join_none_20000.metta":
    sys.stdout.write("[()]\\n" if is_wam else "()\\n")
elif name == "broad_match_20000.metta":
    toks = [str(10 * k) for k in range(1, 2001)]
    if is_wam:
        toks = list(reversed(toks))  # exercise order-independent multiset equivalence
        sys.stdout.write(f"[({' '.join(toks)})]\\n")
    else:
        sys.stdout.write(f"({' '.join(toks)})\\n")
elif name == "inc_rule_20000.metta":
    if mode == "bad_inc_dup":
        lines = ["2"] * 20000
    else:
        lines = [str(i + 1) for i in range(1, 20001)]
    if is_wam:
        sys.stdout.write("".join(f"[{x}]\\n" for x in lines))
    else:
        sys.stdout.write("".join(f"{x}\\n" for x in lines))
elif name == "mixed_control_5000.metta":
    if is_wam:
        ans = ["[2]", "[4501.5]", "[(c4701)]", "[18446744073709551616]", "[20]"]
    else:
        ans = ["2", "4501.5", "(cons c4701 ())", "18446744073709551616", "20"]
    sys.stdout.write("\\n".join(ans) + "\\n")
else:
    sys.stderr.write(f"unknown input {name}\\n")
    sys.exit(4)
"""


def make_exec(path: Path, content: str) -> Path:
    path.write_text(content, encoding="utf-8")
    path.chmod(path.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
    return path


class TestBenchHarness(unittest.TestCase):
    def setUp(self) -> None:
        self.tmpdir = Path(tempfile.mkdtemp(prefix="bench_synth_"))
        self.inputs_dir = self.tmpdir / "inputs"
        self.inputs_dir.mkdir()
        self.cases = bench.build_cases(self.inputs_dir)
        self.vm_bin = make_exec(self.tmpdir / "fake_vm.py", FAKE_BIN_SCRIPT)
        self.sf_bin = make_exec(self.tmpdir / "fake_sf.py", FAKE_BIN_SCRIPT)
        self.dr_bin = make_exec(self.tmpdir / "fake_dr.py", FAKE_BIN_SCRIPT)

    def tearDown(self) -> None:
        shutil.rmtree(self.tmpdir, ignore_errors=True)

    def test_oracles_strict(self) -> None:
        # facts_only
        r = bench.evaluate_oracle(self.cases["facts_only_20000"], "vm", b"", b"", 0, False)
        self.assertTrue(r["oracle_ok"])
        r_bad = bench.evaluate_oracle(self.cases["facts_only_20000"], "vm", b"\n", b"", 0, False)
        self.assertFalse(r_bad["oracle_ok"])

        # broad_match reversed order still passes multiset check & matches VM canonical
        toks_rev = " ".join(str(10 * k) for k in range(2000, 0, -1))
        r_wam = bench.evaluate_oracle(
            self.cases["broad_match_20000"], "direct_wam", f"[({toks_rev})]\n".encode(), b"", 0, False
        )
        toks_fwd = " ".join(str(10 * k) for k in range(1, 2001))
        r_vm = bench.evaluate_oracle(
            self.cases["broad_match_20000"], "vm", f"({toks_fwd})\n".encode(), b"", 0, False
        )
        self.assertTrue(r_wam["oracle_ok"])
        self.assertTrue(r_vm["oracle_ok"])
        self.assertFalse(r_wam["info"]["order_matches_canonical"])
        self.assertTrue(r_vm["info"]["order_matches_canonical"])
        self.assertEqual(r_wam["semantic_sha256"], r_vm["semantic_sha256"])

        # broad_match duplicate fails
        toks_dup = " ".join(["10"] * 2000)
        r_dup = bench.evaluate_oracle(
            self.cases["broad_match_20000"], "vm", f"({toks_dup})\n".encode(), b"", 0, False
        )
        self.assertFalse(r_dup["oracle_ok"])

        # inc_rule rejects (2) on WAM (must be [2])
        bad_inc = "".join(f"({i+1})\n" for i in range(1, 20001)).encode()
        r_inc_bad = bench.evaluate_oracle(
            self.cases["inc_rule_20000"], "stackfix_wam", bad_inc, b"", 0, False
        )
        self.assertFalse(r_inc_bad["oracle_ok"])

        # unexpected stderr fails
        r_err = bench.evaluate_oracle(
            self.cases["join_none_20000"], "vm", b"()\n", b"warn\n", 0, False
        )
        self.assertFalse(r_err["oracle_ok"])
        self.assertFalse(r_err["stderr_empty"])

        # mixed_control: WAM == WAM, VM != WAM
        wam_mix = b"[2]\n[4501.5]\n[(c4701)]\n[18446744073709551616]\n[20]\n"
        vm_mix = b"2\n4501.5\n(cons c4701 ())\n18446744073709551616\n20\n"
        rm_w = bench.evaluate_oracle(self.cases["mixed_control_5000"], "direct_wam", wam_mix, b"", 0, False)
        rm_v = bench.evaluate_oracle(self.cases["mixed_control_5000"], "vm", vm_mix, b"", 0, False)
        self.assertTrue(rm_w["oracle_ok"])
        self.assertTrue(rm_v["oracle_ok"])
        self.assertNotEqual(rm_w["semantic_sha256"], rm_v["semantic_sha256"])

    def test_no_clobber_output_and_input(self) -> None:
        existing_out = self.tmpdir / "existing_out"
        existing_out.mkdir()
        sentinel = existing_out / "keep.txt"
        sentinel.write_text("do-not-touch", encoding="utf-8")

        rc = bench.main(
            [
                "--out",
                str(existing_out),
                "--inputs-dir",
                str(self.inputs_dir),
                "--vm-bin",
                str(self.vm_bin),
                "--stackfix-bin",
                str(self.sf_bin),
                "--direct-bin",
                str(self.dr_bin),
                "--allow-no-herdr-heavy",
                "--max-load1",
                "100.0",
            ]
        )
        self.assertEqual(rc, 2)
        self.assertEqual(sentinel.read_text(encoding="utf-8"), "do-not-touch")

        # Differing existing input refuses to clobber
        (self.inputs_dir / "facts_only_20000.metta").write_text("(tampered 1)\n", encoding="utf-8")
        with self.assertRaises(RuntimeError):
            bench.build_cases(self.inputs_dir)

    def test_timeout_enforced_and_raw_preserved(self) -> None:
        out = self.tmpdir / "run_timeout"
        env = os.environ.copy()
        env["SYNTH_MODE"] = "timeout"
        proc = subprocess.run(
            [
                sys.executable,
                str(HARNESS_DIR / "bench.py"),
                "--out",
                str(out),
                "--inputs-dir",
                str(self.inputs_dir),
                "--vm-bin",
                str(self.vm_bin),
                "--stackfix-bin",
                str(self.sf_bin),
                "--direct-bin",
                str(self.dr_bin),
                "--cases",
                "facts_only_20000",
                "--warmups",
                "0",
                "--measured-blocks",
                "6",
                "--timeout-s",
                "0.4",
                "--max-load1",
                "100.0",
                "--allow-no-herdr-heavy",
            ],
            env=env,
            capture_output=True,
            text=True,
            timeout=15,
        )
        self.assertEqual(proc.returncode, 2)
        prov = json.loads((out / "provenance.json").read_text(encoding="utf-8"))
        self.assertFalse(prov["status"]["completed"])
        self.assertIn("timeout", prov["status"]["abort_reason"])
        recs = [json.loads(line) for line in (out / "samples.jsonl").read_text().splitlines()]
        self.assertEqual(len(recs), 1)
        self.assertTrue(recs[0]["timed_out"])
        self.assertLess(recs[0]["wall_s"], 3.0)
        self.assertEqual((out / recs[0]["stdout_relpath"]).read_bytes(), b"partial-out\n")
        self.assertEqual((out / recs[0]["stderr_relpath"]).read_bytes(), b"partial-err\n")

    def test_load_gate_aborts(self) -> None:
        out = self.tmpdir / "run_load_gate"
        proc = subprocess.run(
            [
                sys.executable,
                str(HARNESS_DIR / "bench.py"),
                "--out",
                str(out),
                "--inputs-dir",
                str(self.inputs_dir),
                "--vm-bin",
                str(self.vm_bin),
                "--stackfix-bin",
                str(self.sf_bin),
                "--direct-bin",
                str(self.dr_bin),
                "--cases",
                "facts_only_20000",
                "--max-load1",
                "0.0001",
                "--load-wait-s",
                "0",
                "--allow-no-herdr-heavy",
            ],
            capture_output=True,
            text=True,
            timeout=15,
        )
        self.assertEqual(proc.returncode, 3)
        prov = json.loads((out / "provenance.json").read_text(encoding="utf-8"))
        self.assertFalse(prov["status"]["completed"])
        self.assertIn("load_gate_failed_at_start", prov["status"]["abort_reason"])
        self.assertEqual(prov["status"]["sample_count"], 0)

    def test_herdr_heavy_required_and_detected(self) -> None:
        out_fail = self.tmpdir / "run_no_herdr"
        proc_fail = subprocess.run(
            [
                sys.executable,
                str(HARNESS_DIR / "bench.py"),
                "--out",
                str(out_fail),
                "--inputs-dir",
                str(self.inputs_dir),
                "--vm-bin",
                str(self.vm_bin),
                "--stackfix-bin",
                str(self.sf_bin),
                "--direct-bin",
                str(self.dr_bin),
                "--cases",
                "facts_only_20000",
                "--max-load1",
                "100.0",
            ],
            capture_output=True,
            text=True,
            timeout=15,
        )
        self.assertEqual(proc_fail.returncode, 2)
        self.assertFalse(out_fail.exists())

        herdr_bin = shutil.which("herdr-heavy")
        self.assertIsNotNone(herdr_bin, "herdr-heavy must be available in PATH")
        out_ok = self.tmpdir / "run_with_herdr"
        env = os.environ.copy()
        env["HERDR_HEAVY_LOCK"] = str(self.tmpdir / "test-herdr.lock")
        proc_ok = subprocess.run(
            [
                herdr_bin,
                sys.executable,
                str(HARNESS_DIR / "bench.py"),
                "--out",
                str(out_ok),
                "--inputs-dir",
                str(self.inputs_dir),
                "--vm-bin",
                str(self.vm_bin),
                "--stackfix-bin",
                str(self.sf_bin),
                "--direct-bin",
                str(self.dr_bin),
                "--cases",
                "facts_only_20000",
                "--warmups",
                "1",
                "--measured-blocks",
                "6",
                "--max-load1",
                "100.0",
            ],
            env=env,
            capture_output=True,
            text=True,
            timeout=30,
        )
        self.assertEqual(proc_ok.returncode, 0, msg=proc_ok.stderr)
        prov = json.loads((out_ok / "provenance.json").read_text(encoding="utf-8"))
        self.assertTrue(prov["execution"]["herdr_heavy"]["active"])

    def test_full_balanced_matrix_provenance_and_non_equiv_skip(self) -> None:
        out = self.tmpdir / "run_full_synth"
        proc = subprocess.run(
            [
                sys.executable,
                str(HARNESS_DIR / "bench.py"),
                "--out",
                str(out),
                "--inputs-dir",
                str(self.inputs_dir),
                "--vm-bin",
                str(self.vm_bin),
                "--stackfix-bin",
                str(self.sf_bin),
                "--direct-bin",
                str(self.dr_bin),
                "--warmups",
                "1",
                "--measured-blocks",
                "12",
                "--max-load1",
                "100.0",
                "--allow-no-herdr-heavy",
            ],
            capture_output=True,
            text=True,
            timeout=60,
        )
        self.assertEqual(proc.returncode, 0, msg=proc.stderr)

        prov = json.loads((out / "provenance.json").read_text(encoding="utf-8"))
        self.assertTrue(prov["status"]["completed"])
        self.assertTrue(prov["binaries_unchanged_during_run"])
        self.assertEqual(prov["status"]["sample_count"], 5 * 13 * 3)

        recs = [json.loads(line) for line in (out / "samples.jsonl").read_text().splitlines()]
        self.assertEqual(len(recs), 195)
        for rec in recs:
            raw_out = (out / rec["stdout_relpath"]).read_bytes()
            raw_err = (out / rec["stderr_relpath"]).read_bytes()
            self.assertEqual(hashlib.sha256(raw_out).hexdigest(), rec["stdout_sha256"])
            self.assertEqual(hashlib.sha256(raw_err).hexdigest(), rec["stderr_sha256"])
            self.assertTrue(rec["oracle_ok"])
            self.assertEqual(rec["argv"][:3], ["taskset", "-c", "0"])

        summary = json.loads((out / "summary.json").read_text(encoding="utf-8"))
        for cname in bench.ALL_CASE_NAMES:
            s = summary[cname]
            self.assertTrue(s["oracle_pass_all"])
            for role in bench.ROLE_NAMES:
                self.assertEqual(
                    s["roles"][role]["position_counts"],
                    {"pos0": 4, "pos1": 4, "pos2": 4},
                )
            self.assertTrue(s["semantic_equivalence"]["stackfix_wam_vs_direct_wam"]["equivalent"])
            self.assertTrue(s["comparisons"]["stackfix_wam_over_direct_wam"]["comparable"])

            if cname == "mixed_control_5000":
                self.assertFalse(s["semantic_equivalence"]["vm_vs_direct_wam"]["equivalent"])
                self.assertFalse(s["semantic_equivalence"]["vm_vs_stackfix_wam"]["equivalent"])
                self.assertFalse(s["comparisons"]["vm_over_direct_wam"]["comparable"])
                self.assertEqual(
                    s["comparisons"]["vm_over_direct_wam"]["skipped_reason"],
                    "non_equivalent_semantics",
                )
                self.assertIsNone(s["comparisons"]["vm_over_direct_wam"]["median_ratio"])
            else:
                self.assertTrue(s["semantic_equivalence"]["vm_vs_direct_wam"]["equivalent"])
                self.assertTrue(s["semantic_equivalence"]["vm_vs_stackfix_wam"]["equivalent"])
                self.assertTrue(s["comparisons"]["vm_over_direct_wam"]["comparable"])
                self.assertIsNotNone(s["comparisons"]["vm_over_direct_wam"]["median_ratio"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
