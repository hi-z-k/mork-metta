#!/usr/bin/env python3
"""Read-only baseline measurement for WAM golden parity.

Runs each golden case against both VM and WAM backends serially,
capturing stdout/stderr/exit/elapsed/max-RSS and a verdict against
tests/golden/<case>.expected using the golden-harness normalization.

Writes baseline.tsv (23 lines: header + 22 rows) and per-case output
files under /home/hi-z-k/Projects/mork-metta/.scratch/wam-golden-parity/.

Does not modify source or STATUS files. No downloads/installs.
"""

import json
import os
import re
import resource
import subprocess
import sys
import time
from pathlib import Path

# --- Paths ---
ROOT = Path("/home/hi-z-k/Projects/mork-metta-wam-integration")
SCRATCH = Path("/home/hi-z-k/Projects/mork-metta/.scratch/wam-golden-parity")
BINARY = Path("/home/hi-z-k/Projects/mork-metta/target/release/mork-metta")
GOLDEN_DIR = ROOT / "tests" / "golden"
EXAMPLES_DIR = ROOT / "examples"

CASES = [
    "matespace_small",
    "python",
    "torch",
    "holbenchmark",
    "hyperpose_primes",
    "matespace",
    "matespace2",
    "matespacefast",
    "peano",
    "permutations",
    "scale",
]
BACKENDS = ["vm", "wam"]
TIMEOUT_S = 10

TSV_HEADER = (
    "case\tbackend\tstdout\tstderr\texit_status\telapsed_sec\tmax_rss_kb\tverdict\n"
)


def split_items(line: str):
    """Golden-harness item splitter (from golden_harness.rs)."""
    t = line.strip()
    inner = t
    if inner.startswith("[") and inner.endswith("]"):
        inner = inner[1:-1]
    elif inner.startswith("["):
        inner = inner[1:]
    items = []
    cur = []
    depth = 0
    in_str = False
    esc = False
    for c in inner:
        if in_str:
            cur.append(c)
            if esc:
                esc = False
            elif c == "\\":
                esc = True
            elif c == '"':
                in_str = False
            continue
        if c == '"':
            in_str = True
            cur.append(c)
        elif c == "(":
            depth += 1
            cur.append(c)
        elif c == ")":
            depth -= 1
            cur.append(c)
        elif c == "," and depth == 0:
            items.append("".join(cur).strip())
            cur = []
        else:
            cur.append(c)
    items.append("".join(cur).strip())
    items.sort()
    return items


def normalize_stdout(raw: str):
    """Apply golden-harness stdout normalization; return list of normalized lines."""
    actual = []
    for line in raw.splitlines():
        if line.startswith("["):
            actual.append(line)
        elif (
            line.strip() == ""
            or line.startswith("is ")
            or ", should " in line
            or line.startswith("Error")
            or line.startswith("thread ")
            or line.startswith("note:")
        ):
            continue
        else:
            actual.append(f"[{line.strip()}]")
    return actual


def expected_lines(case: str):
    exp_path = GOLDEN_DIR / f"{case}.expected"
    if not exp_path.exists():
        return []
    lines = []
    for line in exp_path.read_text().splitlines():
        if line.startswith("#"):
            continue
        lines.append(line)
    return lines


def verdict(case: str, raw_stdout: str) -> str:
    exp = expected_lines(case)
    act = normalize_stdout(raw_stdout)
    if len(exp) != len(act):
        return "FAIL"
    for e, a in zip(exp, act):
        if split_items(e) != split_items(a):
            return "FAIL"
    return "PASS"


def read_max_rss(pid: int) -> int:
    """Poll /proc/<pid>/status VmHWM; return max KB seen, or -1 if unavailable."""
    max_kb = -1
    status_path = Path(f"/proc/{pid}/status")
    while status_path.exists():
        try:
            text = status_path.read_text()
        except (FileNotFoundError, PermissionError, OSError):
            break
        for line in text.splitlines():
            if line.startswith("VmHWM:"):
                parts = line.split()
                if len(parts) >= 2:
                    try:
                        kb = int(parts[1])
                        if kb > max_kb:
                            max_kb = kb
                    except ValueError:
                        pass
                break
        time.sleep(0.01)
    return max_kb


def run_case(case: str, backend: str):
    """Run one case against one backend serially with timeout."""
    metta_file = EXAMPLES_DIR / f"{case}.metta"
    if not metta_file.exists():
        return {
            "case": case,
            "backend": backend,
            "stdout": "",
            "stderr": f"example file not found: {metta_file}",
            "exit_status": -1,
            "elapsed_sec": 0.0,
            "max_rss_kb": -1,
            "verdict": "CRASH",
        }

    extra = [] if backend == "vm" else ["--wam"]
    cmd = [str(BINARY)] + extra + [str(metta_file)]

    start = time.monotonic()
    max_rss = -1
    poller = None
    stdout = ""
    stderr = ""
    exit_status = -1

    try:
        proc = subprocess.Popen(
            cmd,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
        )
        # Poll RSS while process runs
        import threading

        stop = False

        def _poll():
            nonlocal max_rss, stop
            while not stop:
                kb = read_max_rss(proc.pid)
                if kb > max_rss:
                    max_rss = kb
                time.sleep(0.01)

        poller = threading.Thread(target=_poll, daemon=True)
        poller.start()

        try:
            out, err = proc.communicate(timeout=TIMEOUT_S)
            stop = True
            exit_status = proc.returncode
            stdout = out.decode("utf-8", errors="replace")
            stderr = err.decode("utf-8", errors="replace")
        except subprocess.TimeoutExpired:
            stop = True
            proc.kill()
            out, err = proc.communicate()
            stdout = out.decode("utf-8", errors="replace")
            stderr = err.decode("utf-8", errors="replace")
            exit_status = 124  # timeout

        elapsed = time.monotonic() - start

        if poller is not None:
            poller.join(timeout=1.0)

    except FileNotFoundError:
        elapsed = time.monotonic() - start
        stdout = ""
        stderr = f"binary not found: {BINARY}"
        exit_status = -1
        max_rss = -1

    v = verdict(case, stdout) if exit_status == 0 else ("CRASH" if exit_status != 124 else "TIMEOUT")

    return {
        "case": case,
        "backend": backend,
        "stdout": stdout,
        "stderr": stderr,
        "exit_status": exit_status,
        "elapsed_sec": round(elapsed, 4),
        "max_rss_kb": max_rss,
        "verdict": v,
    }


def tsv_escape(s: str) -> str:
    return s.replace("\\", "\\\\").replace("\t", "\\t").replace("\n", "\\n")


def main():
    SCRATCH.mkdir(parents=True, exist_ok=True)

    # Validate binary
    if not BINARY.exists():
        print(f"ERROR: binary not found: {BINARY}", file=sys.stderr)
        sys.exit(1)
    # Quick sanity: binary should run
    r = subprocess.run([str(BINARY), "--wam", str(EXAMPLES_DIR / "matespace_small.metta")],
                       capture_output=True, timeout=10)
    if r.returncode != 0:
        print(f"WARNING: binary smoke test returned {r.returncode}", file=sys.stderr)

    # System info (read-only)
    py_ver = sys.version
    torch_available = False
    try:
        __import__("torch")
        torch_available = True
    except Exception:
        torch_available = False
    python3_available = True  # we are running under python3
    python_available = True

    rows = []
    for case in CASES:
        for backend in BACKENDS:
            result = run_case(case, backend)
            rows.append(result)
            # Per-case output file
            safe = f"{case}_{backend}"
            (SCRATCH / f"{safe}.stdout").write_text(result["stdout"])
            (SCRATCH / f"{safe}.stderr").write_text(result["stderr"])
            (SCRATCH / f"{safe}.meta.json").write_text(
                json.dumps(
                    {
                        "case": result["case"],
                        "backend": result["backend"],
                        "exit_status": result["exit_status"],
                        "elapsed_sec": result["elapsed_sec"],
                        "max_rss_kb": result["max_rss_kb"],
                        "verdict": result["verdict"],
                    },
                    indent=2,
                )
            )
            print(
                f"{case}/{backend}: exit={result['exit_status']} "
                f"elapsed={result['elapsed_sec']}s rss={result['max_rss_kb']}KB "
                f"verdict={result['verdict']}",
                file=sys.stderr,
            )

    # Write baseline.tsv
    tsv_path = SCRATCH / "baseline.tsv"
    with open(tsv_path, "w") as f:
        f.write(TSV_HEADER)
        for r in rows:
            f.write(
                f"{r['case']}\t{r['backend']}\t{tsv_escape(r['stdout'])}\t"
                f"{tsv_escape(r['stderr'])}\t{r['exit_status']}\t"
                f"{r['elapsed_sec']}\t{r['max_rss_kb']}\t{r['verdict']}\n"
            )

    # Write system info
    sysinfo = {
        "python3_version": py_ver,
        "python_available": python_available,
        "torch_available": torch_available,
        "binary": str(BINARY),
        "cases": CASES,
        "backends": BACKENDS,
        "timeout_s": TIMEOUT_S,
    }
    (SCRATCH / "system_info.json").write_text(json.dumps(sysinfo, indent=2))

    print(f"\nWrote {tsv_path} ({len(rows)} rows + header)", file=sys.stderr)
    print(f"System info: {SCRATCH / 'system_info.json'}", file=sys.stderr)


if __name__ == "__main__":
    main()
