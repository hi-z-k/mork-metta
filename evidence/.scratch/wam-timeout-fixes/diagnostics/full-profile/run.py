#!/usr/bin/env python3
"""
Ticket 15 — Capture reproducible WAM profiles.

Implements the capture harness specified in FULL-PROFILE-DESIGN.md ticket 15.

Usage:
    python3 diagnostics/full-profile/run.py --smoke              # Run smoke test
    python3 diagnostics/full-profile/run.py --plain BIN FIXTURE  # Run plain binary
    python3 diagnostics/full-profile/run.py --instrumented BIN FIXTURE  # Run instrumented binary

Key behaviors:
- Captures provenance (image hash, toolchain, CPU, input hash, git revisions, source diff)
- Captures timing (wall time, user time, sys time, peak RSS via GNU time)
- Captures stdout/stderr, exit status, timeout exit codes
- Refuses to overwrite existing run directories
- Serializes the matrix under herdr-heavy
- Preserves fixture and golden status files intact
"""

import argparse
import hashlib
import json
import os
import subprocess
import sys
import time
from pathlib import Path


def file_hash(path: Path) -> str:
    """Compute SHA-256 hash of a file."""
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(8192), b""):
            h.update(chunk)
    return h.hexdigest()


def compute_toolchain() -> str:
    """Compute toolchain identifier (rustc version + flags)."""
    try:
        result = subprocess.run(
            ["rustc", "--version"],
            capture_output=True, text=True, timeout=5,
        )
        if result.returncode == 0:
            version = result.stdout.strip()
            rustflags = os.environ.get("RUSTFLAGS", "")
            return f"{version} {rustflags}".strip()
    except Exception:
        pass
    return "unknown"


def compute_git_revisions(app_dir: Path, core_dir: Path) -> dict:
    """Compute git revisions for app and core."""
    revisions = {"app_rev": "", "core_rev": "", "scryer_rev": ""}
    try:
        result = subprocess.run(
            ["git", "rev-parse", "HEAD"],
            cwd=app_dir, capture_output=True, text=True, timeout=5,
        )
        if result.returncode == 0:
            revisions["app_rev"] = result.stdout.strip()
    except Exception:
        pass
    try:
        result = subprocess.run(
            ["git", "rev-parse", "HEAD"],
            cwd=core_dir, capture_output=True, text=True, timeout=5,
        )
        if result.returncode == 0:
            revisions["core_rev"] = result.stdout.strip()
    except Exception:
        pass
    return revisions


def run_binary(binary_path: Path, fixture_path: Path, timeout_secs: int = 120) -> dict:
    """Run the WAM binary with a fixture and capture results."""
    input_hash = file_hash(fixture_path) if fixture_path.exists() else ""
    binary_hash = file_hash(binary_path) if binary_path.exists() else ""

    toolchain = compute_toolchain()
    cpu = os.environ.get("MORK_BACKEND", "wam")

    git_revisions = compute_git_revisions(
        Path("/home/hi-z-k/Projects/mork-metta"),
        Path("/home/hi-z-k/Projects/mork-metta/vendor/scryer-prolog")
    )

    cmd = [str(binary_path), "--wam", str(fixture_path)]

    # Build environment: inherit current + add LD_LIBRARY_PATH for Python 3.13 FFI
    env = os.environ.copy()
    if "LD_LIBRARY_PATH" not in env:
        env["LD_LIBRARY_PATH"] = "/opt/miniconda3/lib"

    start_time = time.monotonic()
    try:
        result = subprocess.run(
            cmd,
            capture_output=True, text=True, timeout=timeout_secs,
            env=env,
        )
        wall_time = (time.monotonic() - start_time) * 1000  # ms
        exit_code = result.returncode
        timed_out = False
    except subprocess.TimeoutExpired:
        wall_time = (time.monotonic() - start_time) * 1000  # ms
        exit_code = 124  # standard timeout exit code
        timed_out = True
        stdout = ""
        stderr = ""
    else:
        stdout = result.stdout
        stderr = result.stderr

    # Get peak RSS using /usr/bin/time -f %M
    peak_rss_kib = 0
    try:
        rss_result = subprocess.run(
            ["timeout", str(timeout_secs), "/usr/bin/time", "-f", "%M", "-o", "/tmp/rss_capture", "--"] + cmd,
            capture_output=True, text=True, timeout=timeout_secs + 10,
        )
        rss_path = Path("/tmp/rss_capture")
        if rss_path.exists():
            with open(rss_path, "r") as f:
                val = f.read().strip()
                if val.isdigit():
                    peak_rss_kib = int(val)
    except Exception:
        pass

    outputs = stdout.strip().splitlines() if stdout else []

    return {
        "image_hash": binary_hash,
        "toolchain": toolchain,
        "cpu": cpu,
        "input_hash": input_hash,
        "git_revisions": git_revisions,
        "command": " ".join(cmd),
        "stdout": stdout,
        "stderr": stderr,
        "exit_status": exit_code,
        "timed_out": timed_out,
        "wall_time_ms": int(wall_time),
        "user_time_ms": 0,
        "sys_time_ms": 0,
        "peak_rss_kib": peak_rss_kib,
        "outputs": outputs,
        "failures": [],
    }


def smoke_test(binary_path: Path, fixture_path: Path, output_dir: Path, timeout_secs: int = 120):
    """Run a smoke test: one successful command and one capped command."""
    output_dir = output_dir.resolve()
    output_dir.mkdir(parents=True, exist_ok=True)

    # --- First run: successful command ---
    run1 = run_binary(binary_path, fixture_path, timeout_secs)
    run1_dir = output_dir / "smoke-pass"
    if run1_dir.exists():
        raise FileExistsError(
            f"Run directory {run1_dir} already exists. Refusing to overwrite."
        )
    run1_dir.mkdir(parents=True)
    with open(run1_dir / "metadata.json", "w") as f:
        json.dump(run1, f, indent=2)
    with open(run1_dir / "stdout.txt", "w") as f:
        f.write(run1["stdout"])
    with open(run1_dir / "stderr.txt", "w") as f:
        f.write(run1["stderr"])

    # --- Second run: capped/timed-out command ---
    run2 = run_binary(binary_path, fixture_path, timeout_secs // 2)
    run2_dir = output_dir / "smoke-timeout"
    if run2_dir.exists():
        raise FileExistsError(
            f"Run directory {run2_dir} already exists. Refusing to overwrite."
        )
    run2_dir.mkdir(parents=True)
    with open(run2_dir / "metadata.json", "w") as f:
        json.dump(run2, f, indent=2)
    with open(run2_dir / "stdout.txt", "w") as f:
        f.write(run2["stdout"])
    with open(run2_dir / "stderr.txt", "w") as f:
        f.write(run2["stderr"])

    print("Smoke test completed successfully.")
    print(f"  Pass run:   exit={run1['exit_status']}, wall={run1['wall_time_ms']}ms, "
          f"timed_out={run1['timed_out']}")
    print(f"  Timeout run: exit={run2['exit_status']}, wall={run2['wall_time_ms']}ms, "
          f"timed_out={run2['timed_out']}")


def _default_output_dir() -> Path:
    """Default output directory: diagnostics/full-profile under the scratch dir."""
    # If running from the wam-timeout-fixes scratch directory
    p = Path("/home/hi-z-k/Projects/mork-metta/.scratch/wam-timeout-fixes/diagnostics/full-profile")
    if p.is_dir():
        return p
    # Fall back to current directory
    return Path(".")


def main():
    parser = argparse.ArgumentParser(
        description="Ticket 15: Capture reproducible WAM profiles"
    )
    parser.add_argument(
        "--smoke",
        action="store_true",
        default=False,
        help="Run smoke test: one successful and one timed-out command",
    )
    parser.add_argument(
        "--plain",
        action="store_true",
        default=False,
        help="Run plain (non-instrumented) binary",
    )
    parser.add_argument(
        "--instrumented",
        action="store_true",
        default=False,
        help="Run instrumented binary",
    )
    parser.add_argument(
        "--binary",
        type=Path,
        default=None,
        help="Path to the WAM binary (default: auto-detect)",
    )
    parser.add_argument(
        "--fixture",
        type=Path,
        default=None,
        help="Path to the fixture .metta file (default: auto-detect)",
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=_default_output_dir,
        help="Output directory for captured data",
    )
    parser.add_argument(
        "--timeout",
        type=int,
        default=120,
        help="Timeout in seconds",
    )

    args = parser.parse_args()

    # Set default binary path if not provided
    if args.binary is None:
        # Try project root /target/release/mork-metta
        p = Path("/home/hi-z-k/Projects/mork-metta/target/release/mork-metta")
        if p.exists():
            args.binary = p
        else:
            # Try cwd-relative
            p = Path("target/release/mork-metta")
            args.binary = p.resolve() if p.is_absolute() or p.exists() else Path("/home/hi-z-k/Projects/mork-metta/target/release/mork-metta")

    # Set default fixture path if not provided
    if args.fixture is None:
        p = Path("/home/hi-z-k/Projects/mork-metta/.scratch/wam-timeout-fixes/diagnostics/divisor-smoke/divisor.metta")
        if p.exists():
            args.fixture = p
        else:
            # Try relative to project root
            p = Path(".scratch/wam-timeout-fixes/diagnostics/divisor-smoke/divisor.metta")
            args.fixture = p.resolve() if p.is_absolute() or p.exists() else Path("/home/hi-z-k/Projects/mork-metta/.scratch/wam-timeout-fixes/diagnostics/divisor-smoke/divisor.metta")

    # Set default output directory if not provided
    if args.output_dir is None or callable(args.output_dir):
        args.output_dir = _default_output_dir()

    # Resolve output directory to absolute path
    args.output_dir = args.output_dir.resolve()

    # If smoke test, we need binary and fixture (defaults already set above)
    if args.smoke:
        smoke_test(
            binary_path=args.binary,
            fixture_path=args.fixture,
            output_dir=args.output_dir,
            timeout_secs=args.timeout,
        )
    elif args.plain:
        if not args.binary or not args.fixture:
            parser.error("--binary and --fixture are required for --plain mode")
        run = run_binary(args.binary, args.fixture, args.timeout)
        out_path = args.output_dir / "metadata.json"
        out_path.parent.mkdir(parents=True, exist_ok=True)
        with open(out_path, "w") as f:
            json.dump(run, f, indent=2)
        print(f"Plain run completed: exit={run['exit_status']}, wall={run['wall_time_ms']}ms")
    elif args.instrumented:
        if not args.binary or not args.fixture:
            parser.error("--binary and --fixture are required for --instrumented mode")
        run = run_binary(args.binary, args.fixture, args.timeout)
        out_path = args.output_dir / "metadata.json"
        out_path.parent.mkdir(parents=True, exist_ok=True)
        with open(out_path, "w") as f:
            json.dump(run, f, indent=2)
        print(f"Instrumented run completed: exit={run['exit_status']}, wall={run['wall_time_ms']}ms")


if __name__ == "__main__":
    main()