import hashlib
import itertools
import json
import os
import random
import signal
import subprocess
import sys
import tempfile
import unittest
from collections import Counter
from pathlib import Path
from unittest.mock import patch

import wam_compare as bench


class DesignTests(unittest.TestCase):
    def test_ticket_17_inputs_are_byte_identical(self):
        # SHA-256 digests of the five files used by ground-fact-install-17/bench.py.
        expected = {
            "facts_only_20000": "256a5c11c6fec7472a167f3cd99315cc5abb806f0ee4290fca01726b6384fa59",
            "join_none_20000": "05c3314f0c4ce88780605cfc13df1324922d1d88cc00c0eabfc00177d033d7f7",
            "broad_match_20000": "823c22cbc31059cc67522874c53c9fda3262b2e943ea6dc019aadc1c05a9e030",
            "inc_rule_20000": "d1be8b6b351e282d8e7e9a615ecc268c9ee6cd3145bd00ab5ff37e5fa8a02c84",
            "mixed_control_5000": "f81c6f72af15dc2f4f65ee3f3bdaa5b01f1da9544fa4c0ce2a011ab6430809e6",
        }
        cases = bench.case_sources()
        for name, digest in expected.items():
            with self.subTest(case=name):
                self.assertEqual(hashlib.sha256(cases[name].encode()).hexdigest(), digest)

    def test_seeded_orders_are_balanced(self):
        orders = list(bench.block_orders(12, random.Random(bench.SEED)))
        self.assertEqual(orders, list(bench.block_orders(12, random.Random(bench.SEED))))
        permutations = Counter(itertools.permutations(bench.ROLES))
        self.assertEqual(Counter(orders[:6]), permutations)
        self.assertEqual(Counter(orders[6:]), permutations)
        for size in range(1, 13):
            for position in zip(*bench.block_orders(size, random.Random(bench.SEED))):
                counts = [position.count(role) for role in bench.ROLES]
                self.assertLessEqual(max(counts) - min(counts), 1)

    def test_full_output_comparison(self):
        def vm(case, output):
            return bench.semantic_output(case, "vm", output)

        def wam(case, output):
            return bench.semantic_output(case, "base", output)

        self.assertEqual(vm("broad_match_20000", b"(10 20 20)\n"),
                         wam("broad_match_20000", b"[(20 10 20)]\n"))
        self.assertNotEqual(vm("broad_match_20000", b"(10 20 20)\n"),
                            wam("broad_match_20000", b"[(20 10)]\n"))
        self.assertNotEqual(vm("inc_rule_20000", b"2\n3\n"),
                            wam("inc_rule_20000", b"[3]\n[2]\n"))
        self.assertNotEqual(vm("mixed_control_5000", b"2\n(cons c4701 ())\n"),
                            wam("mixed_control_5000", b"[2]\n[(c4701)]\n"))
        self.assertNotEqual(vm("import", b"42\n"), wam("import", b"[True]\n[42]\n"))
        self.assertNotEqual(vm("startup", b""), wam("startup", b"[]\n"))
        with self.assertRaises(ValueError):
            wam("arithmetic", b"[43]")

    def test_bootstrap_resamples_block_pairs(self):
        self.assertEqual(bench.bootstrap_ratio([2, 200, 20000], [1, 100, 10000]),
                         (2, (2, 2)))
        self.assertEqual(bench.bootstrap_ratio([2], [4]), (0.5, None))


class RunnerTests(unittest.TestCase):
    def test_timeout_abort_and_nonzero_status_preserve_raw_stderr(self):
        with tempfile.TemporaryDirectory() as temp:
            cwd = Path(temp)
            out, err = cwd / "stdout", cwd / "stderr"
            commands = (
                ("import time; time.sleep(10)", 0.05, "timeout", -signal.SIGKILL, b""),
                ("import os, signal; os.kill(os.getpid(), signal.SIGTERM)",
                 10, "process_abort", -signal.SIGTERM, b""),
                ("import sys; sys.stderr.write('oops'); sys.exit(3)",
                 10, "nonzero_exit", 3, b"oops"),
                ("import sys; sys.stderr.write('warning')",
                 10, "unexpected_stderr", 0, b"warning"),
            )
            for source, timeout, outcome, code, stderr in commands:
                with self.subTest(outcome=outcome):
                    record = bench.run_one([sys.executable, "-c", source], cwd, out, err, timeout)
                    self.assertEqual(record["outcome"], outcome)
                    self.assertEqual(record["exit_code"], code)
                    self.assertEqual(err.read_bytes(), stderr)
                    self.assertGreater(record["max_rss_kib"], 0)

    def test_smoke_cli_keeps_raw_outputs_and_gates_ratios_per_pair(self):
        fake = """#!/usr/bin/env python3
import os
import sys
from pathlib import Path

role = Path(sys.argv[0]).name
assert sys.argv[1:-1] == ([] if role == 'vm' else ['--wam'])
assert len(os.sched_getaffinity(0)) == 1
case = Path(sys.argv[-1]).stem
if case == 'query_hit':
    print('42' if role == 'vm' else '[99]')
elif case == 'query_miss':
    print('()' if role == 'vm' else '[()]')
    if role == 'candidate':
        print('[extra]')
elif case == 'import':
    print('[True]\\n[42]' if role == 'base' else '42')
"""
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            out = root / "results"
            cmd = [sys.executable, bench.__file__, "--out", str(out), "--blocks", "1"]
            for role in bench.ROLES:
                binary = root / role
                binary.write_text(fake, encoding="utf-8")
                binary.chmod(0o755)
                cmd.extend((f"--{role}", str(binary)))
            result = subprocess.run(cmd, capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(Path(result.stdout.strip()), out / "report.md")
            provenance = json.loads((out / "provenance.json").read_text())
            self.assertEqual(provenance["cpu"], min(os.sched_getaffinity(0)))
            self.assertEqual(provenance["warmups"], 0)
            self.assertIn("bench-support.metta", provenance["inputs_sha256"])

            samples = [json.loads(line) for line in (out / "samples.jsonl").read_text().splitlines()]
            self.assertEqual(len(samples), 3 * len(bench.case_sources()))
            self.assertEqual({r["block"] for r in samples}, {1})
            self.assertTrue(all(r["exit_code"] == 0 for r in samples))
            candidate = next(r for r in samples if r["case"] == "query_miss" and r["role"] == "candidate")
            raw = (out / candidate["stdout_path"]).read_bytes()
            self.assertEqual(raw, b"[()]\n[extra]\n")
            self.assertEqual(candidate["stdout_sha256"], hashlib.sha256(raw).hexdigest())

            report = (out / "report.md").read_text()
            self.assertIn("| query_hit | diverges | matches | diverges | — |", report)
            self.assertIn("| query_miss | matches | diverges | diverges |", report)
            self.assertIn("| import | diverges | diverges | matches | — | — |", report)
            self.assertIn("(single block)", report)

            clobber = subprocess.run(cmd, capture_output=True, text=True)
            self.assertEqual(clobber.returncode, 2)
            self.assertIn("already exists", clobber.stderr)

    def test_default_count_and_wam_arguments(self):
        with tempfile.TemporaryDirectory() as temp, patch.object(bench, "execute") as execute:
            cmd = ["--out", temp]
            for role in bench.ROLES:
                cmd.extend((f"--{role}", sys.executable))
            with patch("builtins.print"):
                self.assertEqual(bench.main(cmd), 0)
            _, commands, blocks, _ = execute.call_args.args
            binary = str(Path(sys.executable).resolve())
            self.assertEqual(commands, {
                "vm": [binary], "base": [binary, "--wam"], "candidate": [binary, "--wam"],
            })
            self.assertEqual(blocks, 12)


if __name__ == "__main__":
    unittest.main()
