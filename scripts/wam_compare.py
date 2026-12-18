#!/usr/bin/env python3
"""Compare cold CLI workloads on an archived VM and two WAM builds (Linux, Python 3.11+)."""

import argparse
import hashlib
import itertools
import json
import math
import os
import platform
import random
import re
import select
import signal
import statistics
import subprocess
import time
from contextlib import suppress
from datetime import datetime, timezone
from pathlib import Path


ROLES = ("vm", "base", "candidate")
PAIRS = (("base", "vm"), ("candidate", "base"), ("candidate", "vm"))
SEED = 17
TIMEOUT_S = 120
ARCHIVED_VM_SHA256 = "031ecfa3ad9fc5bdff6e74b839db2ffc6d8641bdb25820865fd9f6bb0d0f61b8"
UNORDERED = {"broad_match_20000", "recursion_search"}


def case_sources():
    """Generate the five Ticket 17 inputs byte-for-byte, plus small probes."""
    facts = "".join(f"(jn {i})\n" for i in range(1, 20_001))
    mixed = [
        "(: lookup (-> Atom Atom))",
        "(= (lookup $k) (match &self (kv $k $v) $v))",
        "(= (dyn 1) 10)",
        *(f"(kv {i} {i * 2})" for i in range(1, 4501)),
        *(f"(kv {i} {i}.5)" for i in range(4501, 4701)),
        *(f"(kv {i} (cons c{i} ()))" for i in range(4701, 4851)),
        *(f"(tag $x {i})" for i in range(4851, 5001)),
        "(kv 9999 18446744073709551616)",
        "!(lookup 1)",
        "!(lookup 4501)",
        "!(lookup 4701)",
        "!(lookup 9999)",
        "!(let $_ (add-atom &self (= (dyn 2) 20)) (dyn 2))",
    ]
    query_facts = "(item 1 42)\n(item 2 43)\n"
    return {
        "startup": "",
        "arithmetic": "!(+ (* 7 6) (- 9 8))\n!(- (* 13 4) 10)\n",
        "recursion_search": (
            "(= (bench-sum $n) (if (== $n 0) 0 (+ $n (bench-sum (- $n 1)))))\n"
            "(bench-seed 4)\n(bench-seed 5)\n"
            "!(collapse (match &self (bench-seed $n) (bench-sum $n)))\n"
        ),
        "import": '!(import! &self "bench-support.metta")\n!(bench-imported 21)\n',
        "query_hit": query_facts + "!(collapse (match &self (item 1 $x) $x))\n",
        "query_miss": query_facts + "!(collapse (match &self (item 9 $x) $x))\n",
        "facts_only_20000": facts,
        "join_none_20000": (
            facts + "(jrnone nomatch)\n"
            "!(collapse (match &self (jn $x) (match &self (jrnone $x) $x)))\n"
        ),
        "broad_match_20000": (
            "".join(f"(bm {i} {i % 10})\n" for i in range(1, 20_001))
            + "!(collapse (match &self (bm $i 0) $i))\n"
        ),
        "inc_rule_20000": (
            "(= (inc $x) (+ $x 1))\n"
            + "".join(f"!(inc {i})\n" for i in range(1, 20_001))
        ),
        "mixed_control_5000": "\n".join(mixed) + "\n",
    }


def block_orders(blocks, rng):
    """Shuffle all six orders per round and balance positions in partial rounds."""
    round_orders = list(itertools.permutations(ROLES))
    complete, remainder = divmod(blocks, len(round_orders))
    for _ in range(complete):
        rng.shuffle(round_orders)
        yield from round_orders
    if remainder:
        first = rng.choice(round_orders)
        rotations = [first[i:] + first[:i] for i in range(len(ROLES))]
        other = [order for order in round_orders if order not in rotations]
        tail = rotations[:remainder] + other[:max(0, remainder - len(rotations))]
        rng.shuffle(tail)
        yield from tail


def sha256_file(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def run_one(argv, cwd, stdout_path, stderr_path, timeout_s):
    """Wait for the pinned child and collect its own Linux wait4 resource usage."""
    with stdout_path.open("wb") as stdout, stderr_path.open("wb") as stderr:
        start = time.perf_counter_ns()
        try:
            proc = subprocess.Popen(
                argv, cwd=cwd, stdin=subprocess.DEVNULL, stdout=stdout, stderr=stderr,
                start_new_session=True,
            )
        except OSError as exc:
            return {
                "outcome": "launch_error", "error": str(exc), "exit_code": None,
                "term_signal": None, "timed_out": False, "wall_ns": None,
                "user_s": None, "sys_s": None, "max_rss_kib": None,
            }
        try:
            pidfd = os.pidfd_open(proc.pid)
            try:
                poll = select.poll()
                poll.register(pidfd, select.POLLIN)
                remaining_ns = timeout_s * 1e9 - (time.perf_counter_ns() - start)
                timed_out = not poll.poll(max(0, math.ceil(remaining_ns / 1e6)))
            finally:
                os.close(pidfd)
        except BaseException:
            stop_child(proc)
            proc.returncode = os.waitstatus_to_exitcode(os.wait4(proc.pid, 0)[1])
            raise
        if timed_out:
            stop_child(proc)
        _, status, usage = os.wait4(proc.pid, 0)
        wall_ns = time.perf_counter_ns() - start
        exit_code = proc.returncode = os.waitstatus_to_exitcode(status)

    if timed_out:
        outcome = "timeout"
    elif exit_code < 0:
        outcome = "process_abort"
    elif exit_code:
        outcome = "nonzero_exit"
    elif stderr_path.stat().st_size:
        outcome = "unexpected_stderr"
    else:
        outcome = "ok"
    return {
        "outcome": outcome, "error": None, "exit_code": exit_code,
        "term_signal": -exit_code if exit_code < 0 else None, "timed_out": timed_out,
        "wall_ns": wall_ns, "user_s": usage.ru_utime, "sys_s": usage.ru_stime,
        "max_rss_kib": usage.ru_maxrss,
    }


def stop_child(proc):
    with suppress(ProcessLookupError):
        os.killpg(proc.pid, signal.SIGKILL)


def semantic_output(case, role, stdout):
    """Keep every line and answer. Ignore envelopes and declared multiset order."""
    source = stdout.decode("utf-8")
    if source and not source.endswith("\n"):
        raise ValueError("stdout is missing its final newline")
    lines = source[:-1].split("\n") if source else []
    if role != "vm":
        # Archived and current WAM builds can print one bracketed line per runnable.
        lines = [line[1:-1] if line.startswith("[") and line.endswith("]") else line
                 for line in lines]
    if (case in UNORDERED and len(lines) == 1
            and re.fullmatch(r"\([0-9]+(?: [0-9]+)*\)", lines[0])):
        tokens = sorted(lines[0][1:-1].split())
        lines[0] = f"({' '.join(tokens)})"
    return lines


def bootstrap_ratio(numerator, denominator, resamples=2000):
    """Ratio of medians with a percentile interval from paired block resampling."""
    median = statistics.median
    ratio = median(numerator) / median(denominator)
    if len(numerator) == 1:
        return ratio, None
    rng = random.Random(SEED)
    ratios = []
    for _ in range(resamples):
        indices = rng.choices(range(len(numerator)), k=len(numerator))
        ratios.append(median([numerator[i] for i in indices])
                      / median([denominator[i] for i in indices]))
    ratios.sort()
    return ratio, (ratios[int(0.025 * resamples)], ratios[int(0.975 * resamples)])


def sample(out, inputs, case, block, position, order, argv):
    role = order[position]
    raw_stem = f"{case}.{block}.{role}"
    stdout = out / "raw" / f"{raw_stem}.stdout"
    stderr = out / "raw" / f"{raw_stem}.stderr"
    argv = [*argv, f"{case}.metta"]
    record = run_one(argv, inputs, stdout, stderr, TIMEOUT_S)
    record.update(case=case, block=block, role=role, position=position, order=order, argv=argv)
    for name, path in (("stdout", stdout), ("stderr", stderr)):
        record[f"{name}_path"] = path.relative_to(out).as_posix()
        record[f"{name}_sha256"] = sha256_file(path)
        record[f"{name}_bytes"] = path.stat().st_size
    record["semantic_sha256"] = None
    if record["outcome"] == "ok":
        try:
            answers = semantic_output(case, role, stdout.read_bytes())
        except ValueError as exc:
            record.update(outcome="invalid_output", error=str(exc))
        else:
            encoded = json.dumps(answers, ensure_ascii=False).encode("utf-8")
            record["semantic_sha256"] = hashlib.sha256(encoded).hexdigest()
    return record


def role_verdict(records):
    failures = sorted({r["outcome"] for r in records if r["outcome"] != "ok"})
    if failures:
        return ", ".join(failures)
    if len({r["semantic_sha256"] for r in records}) != 1:
        return "unstable output"
    return "stable"


def compare(records, left, right, verdicts):
    if verdicts[left] != "stable" or verdicts[right] != "stable":
        return "unavailable", "—"
    if records[left][0]["semantic_sha256"] != records[right][0]["semantic_sha256"]:
        return "diverges", "—"
    blocks = {role: {r["block"]: r["wall_ns"] for r in records[role] if r["block"] > 0}
              for role in (left, right)}
    assert blocks[left].keys() == blocks[right].keys()
    order = sorted(blocks[left])
    ratio, interval = bootstrap_ratio([blocks[left][i] for i in order],
                                      [blocks[right][i] for i in order])
    ci = f"[{interval[0]:.3f}, {interval[1]:.3f}]" if interval else "(single block)"
    return "matches", f"{ratio:.3f}× {ci}"


def write_report(out, all_records, provenance):
    blocks = provenance["blocks"]
    digest = "verified" if provenance["archived_vm_digest_matches"] else "differs from the pinned digest"
    lines = [
        "# WAM component comparison", "",
        f"{blocks} measured blocks per case on CPU {provenance['cpu']}. Archived VM digest {digest}.",
        "Medians use successful measured invocations. Semantic checks include the warmup (block zero).",
        "Time ratios compare medians over the same blocks for roles with stable matching results.",
        "Brackets show paired block-bootstrap 95% intervals. Ratios above 1 mean the numerator took longer.",
        "A one-block smoke omits the warmup and interval.", "",
        "These cold-process measurements include loading, evaluation and output. Reused-machine",
        "execution, first-answer latency and isolated internal phases are unmeasured.", "",
        "| Case | Role | Outcome | Wall median (ms) | CPU median (ms) | Peak RSS median (KiB) |",
        "| --- | --- | --- | ---: | ---: | ---: |",
    ]
    comparisons = [
        "", "| Case | Baseline vs VM | Candidate vs baseline | Candidate vs VM | Base / VM | Candidate / base | Candidate / VM |",
        "| --- | --- | --- | --- | ---: | ---: | ---: |",
    ]
    for case, records in all_records.items():
        verdicts = {role: role_verdict(records[role]) for role in ROLES}
        for role in ROLES:
            measured = [r for r in records[role] if r["block"] > 0 and r["outcome"] == "ok"]
            medians = "— | — | —"
            if measured:
                wall = statistics.median(r["wall_ns"] for r in measured) / 1e6
                cpu = statistics.median(r["user_s"] + r["sys_s"] for r in measured) * 1e3
                rss = statistics.median(r["max_rss_kib"] for r in measured)
                medians = f"{wall:.3f} | {cpu:.3f} | {rss:g}"
            lines.append(f"| {case} | {role} | {verdicts[role]} | {medians} |")
        results = [compare(records, left, right, verdicts) for left, right in PAIRS]
        cells = [result[0] for result in results] + [result[1] for result in results]
        comparisons.append(f"| {case} | {' | '.join(cells)} |")
    (out / "report.md").write_text("\n".join(lines + comparisons) + "\n", encoding="utf-8")


def optional_text(path):
    try:
        return Path(path).read_text(encoding="utf-8").strip()
    except OSError:
        return None


def execute(out, commands, blocks, affinity):
    out.mkdir(parents=True)
    inputs = out / "inputs"
    inputs.mkdir()
    (out / "raw").mkdir()
    sources = case_sources()
    fixtures = {**sources, "bench-support": "(= (bench-imported $x) (* 2 $x))\n"}
    for name, source in fixtures.items():
        (inputs / f"{name}.metta").write_bytes(source.encode("utf-8"))

    cpu = min(affinity)
    binary_hashes = {role: sha256_file(Path(argv[0])) for role, argv in commands.items()}
    provenance = {
        "started_utc": datetime.now(timezone.utc).isoformat(),
        "host": platform.uname()._asdict(), "python": platform.python_version(),
        "environment": {key: os.environ.get(key) for key in (
            "LANG", "LC_ALL", "RUSTFLAGS", "CARGO_ENCODED_RUSTFLAGS", "RUSTC_BOOTSTRAP",
            "RUSTUP_TOOLCHAIN", "RAYON_NUM_THREADS",
        )},
        "cpu": cpu, "original_affinity": sorted(affinity),
        "governor": optional_text(f"/sys/devices/system/cpu/cpu{cpu}/cpufreq/scaling_governor"),
        "blocks": blocks, "warmups": int(blocks > 1), "seed": SEED, "timeout_s": TIMEOUT_S,
        "cwd": str(inputs),
        "commands": commands, "binary_sha256": binary_hashes,
        "archived_vm_sha256": ARCHIVED_VM_SHA256,
        "archived_vm_digest_matches": binary_hashes["vm"] == ARCHIVED_VM_SHA256,
        "inputs_sha256": {path.name: sha256_file(path) for path in sorted(inputs.iterdir())},
    }
    (out / "provenance.json").write_text(json.dumps(provenance, indent=2) + "\n", encoding="utf-8")
    rng = random.Random(SEED)
    all_records = {}
    os.sched_setaffinity(0, {cpu})
    try:
        with (out / "samples.jsonl").open("w", encoding="utf-8") as stream:
            for case in sources:
                records = all_records[case] = {role: [] for role in ROLES}
                orders = dict(enumerate(block_orders(blocks, rng), start=1))
                if blocks > 1:
                    orders = {0: tuple(rng.sample(ROLES, len(ROLES))), **orders}
                for block, order in orders.items():
                    load_before = os.getloadavg()
                    samples = [sample(out, inputs, case, block, position, order, commands[role])
                               for position, role in enumerate(order)]
                    load_after = os.getloadavg()
                    for record in samples:
                        record.update(load_before_block=load_before, load_after_block=load_after)
                        records[record["role"]].append(record)
                        stream.write(json.dumps(record) + "\n")
                    stream.flush()
    finally:
        os.sched_setaffinity(0, affinity)
    write_report(out, all_records, provenance)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    for role in ROLES:
        parser.add_argument(f"--{role}", required=True, type=Path, metavar="PATH")
    parser.add_argument("--out", required=True, type=Path, metavar="DIR", help="new output directory")
    parser.add_argument("--blocks", type=int, default=12, metavar="N",
                        help="measured blocks per case (default: 12, use 1 for a smoke run)")
    args = parser.parse_args(argv)
    if args.blocks < 1:
        parser.error("--blocks must be positive")
    if not hasattr(os, "pidfd_open") or not hasattr(os, "sched_setaffinity"):
        parser.error("Linux with pidfd and CPU affinity support is required")

    wam_args = ["--wam"]
    commands = {}
    for role in ROLES:
        path = getattr(args, role).resolve()
        if not path.is_file() or not os.access(path, os.X_OK):
            parser.error(f"--{role} must name an executable file: {path}")
        commands[role] = [str(path), *(wam_args if role != "vm" else [])]
    out = args.out.absolute()
    try:
        execute(out, commands, args.blocks, os.sched_getaffinity(0))
    except FileExistsError:
        parser.error(f"output path already exists: {out}")
    except OSError as exc:
        parser.error(str(exc))
    print(out / "report.md")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
