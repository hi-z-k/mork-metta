import hashlib
import importlib.util
import io
import json
import os
import stat
import subprocess
import sys
import tempfile
import time
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest import mock


BENCH_PATH = Path(__file__).with_name("bench.py")


def load_bench():
    spec = importlib.util.spec_from_file_location("query_install_bench", BENCH_PATH)
    mod = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


class BenchHardeningTests(unittest.TestCase):
    def test_ensure_safe_output_dir_allows_pre_copied_binary_only(self):
        bench = load_bench()
        with tempfile.TemporaryDirectory() as td:
            out = Path(td) / "run"
            (out / "bin").mkdir(parents=True)
            (out / "bin" / "candidate").write_bytes(b"fake")
            bench.ensure_safe_output_dir(out)
            self.assertTrue(out.exists())
            self.assertTrue((out / "bin" / "candidate").exists())

    def test_ensure_safe_output_dir_refuses_existing_artifacts(self):
        bench = load_bench()
        for name in ("provenance.json", "samples.jsonl", "summary.json", "inputs", "raw"):
            with tempfile.TemporaryDirectory() as td:
                out = Path(td) / "run"
                out.mkdir()
                target = out / name
                if name in ("inputs", "raw"):
                    target.mkdir()
                    (target / "x.txt").write_text("x")
                else:
                    target.write_text("{}")
                with self.assertRaises(FileExistsError) as ctx:
                    bench.ensure_safe_output_dir(out)
                self.assertIn(name, str(ctx.exception))

    def test_save_raw_sample_preserves_bytes_and_hashes_paths(self):
        bench = load_bench()
        with tempfile.TemporaryDirectory() as td:
            raw_dir = Path(td) / "run" / "raw"
            stdout_b = b"hello\n"
            stderr_b = b"warn\n"
            paths = bench.save_raw_sample(raw_dir, "cold_const", 1, False, "baseline_wam", stdout_b, stderr_b)
            out_path = Path(td) / "run" / paths["stdout_path"]
            err_path = Path(td) / "run" / paths["stderr_path"]
            self.assertEqual(out_path.read_bytes(), stdout_b)
            self.assertEqual(err_path.read_bytes(), stderr_b)
            self.assertIn("raw/cold_const/01-block-baseline_wam.stdout.bin", paths["stdout_path"])
            self.assertIn("raw/cold_const/01-block-baseline_wam.stderr.bin", paths["stderr_path"])

    def test_run_sample_wait4_returns_raw_bytes_and_hashes(self):
        bench = load_bench()
        with mock.patch.object(bench, "wait_for_low_load", return_value=0.1):
            res = bench.run_sample_wait4([sys.executable, "-c", "import sys; sys.stdout.write('OUT'); sys.stderr.write('ERR')"], affinity=None)
        self.assertEqual(res["stdout_bytes"], b"OUT")
        self.assertEqual(res["stderr_bytes"], b"ERR")
        self.assertEqual(res["stdout_sha256"], hashlib.sha256(b"OUT").hexdigest())
        self.assertEqual(res["stderr_sha256"], hashlib.sha256(b"ERR").hexdigest())
        self.assertEqual(res["stdout_len"], 3)
        self.assertEqual(res["stderr_len"], 3)
        self.assertEqual(res["rc"], 0)

    def test_collect_identity_records_runner_script_hash(self):
        bench = load_bench()
        ident = bench.collect_identity(BENCH_PATH)
        self.assertEqual(ident["runner_script"], str(BENCH_PATH.resolve()))
        self.assertEqual(ident["runner_script_sha256"], bench.sha256_file(BENCH_PATH))
        self.assertIn("argv", ident)

    def test_main_stops_before_starting_block_when_load_high_preserves_evidence(self):
        bench = load_bench()
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            # Fake "binary" that echoes a deterministic line; we'll use a case whose expected output matches.
            # Build a tiny shim that reads the metta file and emits the expected WAM/VM output based on content.
            shim = root / "shim.py"
            shim.write_text(
                """#!/usr/bin/env python3
import sys, pathlib
p = pathlib.Path(sys.argv[-1])
text = p.read_text().strip()
# For the synthetic case we emit: two lines "3" and "4" for WAM (--wam) and same for VM? 
# Easier: handle by file name.
name = p.name
wam = '--wam' in sys.argv
if name == 'tiny_a.metta':
    # expected: ["3","4"]
    if wam:
        print('[3]')
        print('[4]')
    else:
        print('3')
        print('4')
elif name == 'tiny_b.metta':
    if wam:
        print('[5]')
    else:
        print('5')
else:
    sys.exit(2)
""",
            )
            shim.chmod(shim.stat().st_mode | stat.S_IXUSR)

            out = root / "run"
            (out / "bin").mkdir(parents=True)
            (out / "bin" / "candidate").write_bytes(b"pre-copied")

            # build_cases() always builds the full fixed case set; use --cases to select two known cases.
            # We'll monkeypatch build_cases to return a tiny deterministic set.
            def fake_build_cases(out_inputs):
                out_inputs.mkdir(parents=True, exist_ok=True)
                cases = {}
                for name, vals in [("tiny_a", ["3", "4"]), ("tiny_b", ["5"])]:
                    p = out_inputs / f"{name}.metta"
                    p.write_text("!(dummy)\n")
                    exp_wam = ("\n".join(f"[{v}]" for v in vals) + "\n").encode()
                    exp_vm = ("\n".join(vals) + "\n").encode()
                    cases[name] = {
                        "name": name,
                        "category": "test",
                        "path": str(p),
                        "query_count": len(vals),
                        "expected_wam_sha256": hashlib.sha256(exp_wam).hexdigest(),
                        "expected_vm_sha256": hashlib.sha256(exp_vm).hexdigest(),
                    }
                return cases

            load_values = iter([0.5, 0.5, 0.5, 3.5, 3.5, 3.5, 3.5])  # low for first block, then high
            def fake_getloadavg():
                try:
                    v = next(load_values)
                except StopIteration:
                    v = 3.5
                return (v, v, v)

            argv = [
                "--out", str(out),
                "--baseline-bin", sys.executable,
                "--candidate-bin", sys.executable,
                "--candidate-name", "cand_wam",
                "--blocks", "2",
                "--warmups", "0",
                "--affinity", "0",
                "--load-threshold", "2.0",
                "--cases", "tiny_a", "tiny_b",
            ]
            # The shim is the program; but our harness passes [binary, --wam?, case_path]
            # so baseline cmd will be [sys.executable, --wam] which is wrong. Instead use shim as binary
            # and make baseline cmd be [sys.executable, shim, ...] by pointing baseline-bin to shim? No.
            # Easier: make a real executable wrapper.
            wrapper = root / "wrapper"
            wrapper.write_text(f"#!/bin/sh\nexec {sys.executable} {shim} \"$@\"\n")
            wrapper.chmod(wrapper.stat().st_mode | stat.S_IXUSR)
            argv[3] = str(wrapper)  # baseline-bin
            argv[5] = str(wrapper)  # candidate-bin

            buf_out, buf_err = io.StringIO(), io.StringIO()
            with mock.patch.object(bench, "build_cases", side_effect=fake_build_cases), \
                 mock.patch.object(bench.os, "getloadavg", side_effect=fake_getloadavg), \
                 mock.patch.object(bench, "wait_for_low_load", return_value=0.5):
                with redirect_stdout(buf_out), redirect_stderr(buf_err):
                    rc = bench.main(argv)

            self.assertEqual(rc, 2)
            self.assertTrue((out / "provenance.json").exists())
            self.assertTrue((out / "samples.jsonl").exists())
            self.assertTrue((out / "summary.json").exists())
            self.assertTrue((out / "raw").exists())
            # pre-copied binary preserved
            self.assertEqual((out / "bin" / "candidate").read_bytes(), b"pre-copied")

            summary = json.loads((out / "summary.json").read_text())
            self.assertIsNotNone(summary["stop_reason"])
            self.assertEqual(summary["stop_reason"]["reason"], "load_too_high_before_block")
            self.assertGreaterEqual(summary["stop_reason"]["load1"], 2.0)

            # Evidence preserved: some samples recorded before stop, but not all planned blocks.
            lines = [json.loads(l) for l in (out / "samples.jsonl").read_text().splitlines() if l.strip()]
            self.assertGreater(len(lines), 0)
            # With 2 cases * 2 blocks * 3 roles = 12 planned samples; we should have stopped early.
            self.assertLess(len(lines), 12)
            # raw files exist for each recorded sample
            for rec in lines:
                self.assertTrue((out / rec["stdout_path"]).exists())
                self.assertTrue((out / rec["stderr_path"]).exists())
                # hashes present
                self.assertIn("stdout_sha256", rec)
                self.assertIn("stderr_sha256", rec)

    def test_main_returns_nonzero_on_oracle_failure_and_reports_count(self):
        bench = load_bench()
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            shim = root / "shim.py"
            shim.write_text(
                "#!/usr/bin/env python3\n"
                "import sys\n"
                "sys.stdout.write('WRONG\\n')\n",
            )
            shim.chmod(shim.stat().st_mode | stat.S_IXUSR)
            wrapper = root / "wrapper"
            wrapper.write_text(f"#!/bin/sh\nexec {sys.executable} {shim} \"$@\"\n")
            wrapper.chmod(wrapper.stat().st_mode | stat.S_IXUSR)
            out = root / "run"

            def fake_build_cases(out_inputs):
                out_inputs.mkdir(parents=True, exist_ok=True)
                p = out_inputs / "tiny.metta"
                p.write_text("!(dummy)\n")
                return {
                    "tiny": {
                        "name": "tiny",
                        "category": "test",
                        "path": str(p),
                        "query_count": 1,
                        "expected_wam_sha256": hashlib.sha256(b"[3]\n").hexdigest(),
                        "expected_vm_sha256": hashlib.sha256(b"3\n").hexdigest(),
                    }
                }

            buf_out, buf_err = io.StringIO(), io.StringIO()
            with mock.patch.object(bench, "build_cases", side_effect=fake_build_cases), \
                 mock.patch.object(bench, "wait_for_low_load", return_value=0.1), \
                 mock.patch.object(bench.os, "getloadavg", return_value=(0.5, 0.5, 0.5)):
                with redirect_stdout(buf_out), redirect_stderr(buf_err):
                    rc = bench.main([
                        "--out", str(out),
                        "--baseline-bin", str(wrapper),
                        "--blocks", "1",
                        "--warmups", "0",
                        "--affinity", "0",
                        "--cases", "tiny",
                    ])
            self.assertEqual(rc, 1)
            summary = json.loads((out / "summary.json").read_text())
            self.assertIsNone(summary["stop_reason"])
            self.assertEqual(summary["oracle_failures"], 2)  # baseline_wam + vm

    def test_run_sample_wait4_uses_configured_load_threshold(self):
        bench = load_bench()
        with mock.patch.object(bench, "wait_for_low_load", return_value=3.5) as m:
            res = bench.run_sample_wait4(
                [sys.executable, "-c", "print('ok')"],
                affinity=None,
                load_threshold=5.0,
            )
        m.assert_called_once_with(max_load=5.0)
        self.assertFalse(res["load_flagged"])  # 3.5 < 5.0
        self.assertEqual(res["load1_before"], 3.5)

    def test_run_sample_wait4_flags_load_using_configured_threshold(self):
        bench = load_bench()
        with mock.patch.object(bench, "wait_for_low_load", return_value=3.5):
            res = bench.run_sample_wait4(
                [sys.executable, "-c", "print('ok')"],
                affinity=None,
                load_threshold=2.0,
            )
        self.assertTrue(res["load_flagged"])  # 3.5 >= 2.0

    def test_run_sample_wait4_timeout_after_pipes_close_preserves_bytes_and_kills_group(self):
        bench = load_bench()
        # Child prints, closes stdout/stderr, then sleeps forever. Timeout must still fire.
        script = (
            "import os, sys, time\n"
            "sys.stdout.write('PARTIAL')\n"
            "sys.stdout.flush()\n"
            "sys.stderr.write('ERRPART')\n"
            "sys.stderr.flush()\n"
            "os.close(1)\n"
            "os.close(2)\n"
            "time.sleep(60)\n"
        )
        with mock.patch.object(bench, "wait_for_low_load", return_value=0.1):
            start = time.monotonic()
            res = bench.run_sample_wait4([sys.executable, "-c", script], affinity=None, timeout_s=1)
            elapsed = time.monotonic() - start
        self.assertTrue(res["timed_out"])
        self.assertEqual(res["rc"], -9)
        self.assertEqual(res["stdout_bytes"], b"PARTIAL")
        self.assertEqual(res["stderr_bytes"], b"ERRPART")
        self.assertLess(elapsed, 10.0)

    def test_run_sample_wait4_timeout_kills_process_group(self):
        bench = load_bench()
        # Spawn a grandchild that would outlive the child unless process group is killed.
        with tempfile.TemporaryDirectory() as td:
            marker = Path(td) / "marker.txt"
            script = (
                "import os, sys, time, subprocess\n"
                f"subprocess.Popen([sys.executable, '-c', \"import time, pathlib; time.sleep(1); pathlib.Path({str(marker)!r}).write_text('bad')\"])\n"
                "sys.stdout.write('x')\n"
                "sys.stdout.flush()\n"
                "time.sleep(60)\n"
            )
            with mock.patch.object(bench, "wait_for_low_load", return_value=0.1):
                res = bench.run_sample_wait4([sys.executable, "-c", script], affinity=None, timeout_s=0.5)
            self.assertTrue(res["timed_out"])
            time.sleep(2)
            self.assertFalse(marker.exists(), "grandchild should have been killed with process group")

    def test_role_order_rotation_uses_measured_index_and_is_disclosed(self):
        bench = load_bench()
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            shim = root / "shim.py"
            shim.write_text(
                "#!/usr/bin/env python3\n"
                "import sys, pathlib\n"
                "p = pathlib.Path(sys.argv[-1])\n"
                "name = p.name\n"
                "wam = '--wam' in sys.argv\n"
                "if name == 'tiny.metta':\n"
                "    print('[3]' if wam else '3')\n"
                "else:\n"
                "    sys.exit(2)\n",
            )
            shim.chmod(shim.stat().st_mode | stat.S_IXUSR)
            wrapper = root / "wrapper"
            wrapper.write_text(f"#!/bin/sh\nexec {sys.executable} {shim} \"$@\"\n")
            wrapper.chmod(wrapper.stat().st_mode | stat.S_IXUSR)
            out = root / "run"

            def fake_build_cases(out_inputs):
                out_inputs.mkdir(parents=True, exist_ok=True)
                p = out_inputs / "tiny.metta"
                p.write_text("!(dummy)\n")
                return {"tiny": {"name": "tiny", "category": "test", "path": str(p), "query_count": 1,
                                 "expected_wam_sha256": hashlib.sha256(b"[3]\n").hexdigest(),
                                 "expected_vm_sha256": hashlib.sha256(b"3\n").hexdigest()}}

            buf_out, buf_err = io.StringIO(), io.StringIO()
            with mock.patch.object(bench, "build_cases", side_effect=fake_build_cases), \
                 mock.patch.object(bench, "wait_for_low_load", return_value=0.1), \
                 mock.patch.object(bench.os, "getloadavg", return_value=(0.5, 0.5, 0.5)):
                with redirect_stdout(buf_out), redirect_stderr(buf_err):
                    rc = bench.main([
                        "--out", str(out),
                        "--baseline-bin", str(wrapper),
                        "--candidate-bin", str(wrapper),
                        "--candidate-name", "cand_wam",
                        "--blocks", "3",
                        "--warmups", "1",
                        "--affinity", "0",
                        "--cases", "tiny",
                    ])
            self.assertEqual(rc, 0)
            prov = json.loads((out / "provenance.json").read_text())
            self.assertIn("role_order", prov)
            self.assertIn("balanced_when", prov["role_order"])
            self.assertIn("bootstrap_note", prov["role_order"])

            lines = [json.loads(l) for l in (out / "samples.jsonl").read_text().splitlines() if l.strip()]
            warmups = [r for r in lines if r["warmup"]]
            self.assertTrue(warmups)
            self.assertTrue(all(r["role_order_offset"] == 0 for r in warmups))

            measured = [r for r in lines if not r["warmup"]]
            offsets_by_iter = {}
            for r in measured:
                offsets_by_iter.setdefault(r["iteration"], r["role_order_offset"])
            # warmup was it=0; measured it=1,2,3 => block_index 0,1,2
            self.assertEqual(offsets_by_iter[1], 0)
            self.assertEqual(offsets_by_iter[2], 1)
            self.assertEqual(offsets_by_iter[3], 2)


if __name__ == "__main__":
    unittest.main()
