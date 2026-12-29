#!/usr/bin/env python3
"""Process outcome taxonomy for phase collectors.

Classifies a completed process observation before oracle/phase validation.
Used by long-probe and phase-matrix collectors so crashes/timeouts are not
reported as oracle or phase-parity failures.
"""
from __future__ import annotations

# Conservative stderr signatures for process aborts / fatal runtime failures.
_ABORT_STDERR_PATTERNS = (
    "stack overflow",
    "fatal runtime error",
    "sigabrt",
    "abort",
    "panicked at",
)


def classify_process_outcome(exit_code, timed_out: bool, stderr_bytes: bytes | str | None) -> dict:
    """Return a process outcome classification.

    Classes:
      - timeout: runner killed/timed out the process.
      - process_abort: abnormal termination with platform signal evidence
        (negative exit code in our runners).
      - command_failure: process exited normally with non-zero status. Stderr may
        include a diagnostic subclass, but without signal evidence this is not an abort.
      - ok: process exited 0 and was not timed out; semantic oracle may still fail.
        Stderr content does not change a successful exit into an abort.
    """
    if timed_out:
        return {
            "kind": "timeout",
            "exit_code": exit_code,
            "timed_out": True,
            "stderr_subclass": None,
        }

    stderr_text = _stderr_text(stderr_bytes).lower()
    stderr_subclass = _stderr_subclass(stderr_text)

    # Negative exit codes are signal terminations in our runners (run_one returns -SIG).
    if isinstance(exit_code, int) and exit_code < 0:
        return {
            "kind": "process_abort",
            "exit_code": exit_code,
            "timed_out": False,
            "stderr_subclass": stderr_subclass or _signal_subclass(exit_code),
        }

    if exit_code == 0:
        return {
            "kind": "ok",
            "exit_code": exit_code,
            "timed_out": False,
            "stderr_subclass": None,
        }

    # Positive nonzero exit without signal evidence is a command failure.
    # Keep stderr_subclass as a diagnostic hint only.
    return {
        "kind": "command_failure",
        "exit_code": exit_code,
        "timed_out": False,
        "stderr_subclass": stderr_subclass,
    }


def _stderr_text(stderr_bytes: bytes | str | None) -> str:
    if stderr_bytes is None:
        return ""
    if isinstance(stderr_bytes, str):
        return stderr_bytes
    return stderr_bytes.decode("utf-8", errors="replace")


def _stderr_subclass(stderr_text_lower: str) -> str | None:
    if not stderr_text_lower:
        return None
    if "has overflowed its stack" in stderr_text_lower or "stack overflow" in stderr_text_lower:
        return "rust_stack_overflow"
    if "sigabrt" in stderr_text_lower:
        return "sigabrt"
    if "panicked at" in stderr_text_lower:
        return "panic_abort"
    if "fatal runtime error" in stderr_text_lower:
        # Keep generic fatal marker after more specific matches.
        return "fatal_runtime_error"
    return None


def _signal_subclass(exit_code: int) -> str:
    # Runners encode signal death as negative signal number.
    sig = -exit_code if isinstance(exit_code, int) and exit_code < 0 else None
    if sig == 6:
        return "sigabrt"
    if sig == 11:
        return "sigsegv"
    if sig is not None:
        return f"signal_{sig}"
    return "abnormal_exit"
