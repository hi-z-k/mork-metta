#!/usr/bin/env python3
"""Generate golden outputs for examples/*.metta.

Policy ("test B first"): a `!(test A B)` form expects the test verdict `[true]`
(PeTTa/mork `test` semantics: findall A, compare with evaluated B). Bare `!expr`
forms take Hyperon 0.2.10 output. Hyperon output for A is kept in DISAGREE.md as
a cross-check only."""
import argparse, os, re, subprocess, sys, tempfile
from concurrent.futures import ThreadPoolExecutor

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
EX = os.path.join(ROOT, "examples")
GOLD = os.path.join(ROOT, "tests", "golden")
METTA = os.path.join(ROOT, ".venv-hyperon", "bin", "metta-py")


def bang_forms(src):
    """Return list of (start, end) spans of top-level `!(...)` forms."""
    spans = []
    i, n, depth = 0, len(src), 0
    start = None
    while i < n:
        c = src[i]
        if c == ";":
            while i < n and src[i] != "\n":
                i += 1
            continue
        if c == '"':
            i += 1
            while i < n and src[i] != '"':
                if src[i] == "\\":
                    i += 1
                i += 1
            i += 1
            continue
        if c == "!" and depth == 0 and i + 1 < n and src[i + 1] == "(":
            start = i
        elif c == "(":
            depth += 1
        elif c == ")":
            depth -= 1
            if depth == 0 and start is not None:
                spans.append((start, i + 1))
                start = None
        i += 1
    return spans


def split_args(body):
    """Split the inside of a form into top-level atoms/lists (string spans)."""
    out, i, n = [], 0, len(body)
    while i < n:
        c = body[i]
        if c.isspace():
            i += 1
            continue
        if c == ";":
            while i < n and body[i] != "\n":
                i += 1
            continue
        s = i
        if c == "(":
            d = 0
            while i < n:
                ch = body[i]
                if ch == '"':
                    i += 1
                    while i < n and body[i] != '"':
                        if body[i] == "\\":
                            i += 1
                        i += 1
                elif ch == ";":
                    while i < n and body[i] != "\n":
                        i += 1
                    continue
                elif ch == "(":
                    d += 1
                elif ch == ")":
                    d -= 1
                    if d == 0:
                        i += 1
                        break
                i += 1
        elif c == '"':
            i += 1
            while i < n and body[i] != '"':
                if body[i] == "\\":
                    i += 1
                i += 1
            i += 1
        else:
            while i < n and not body[i].isspace() and body[i] not in "()":
                i += 1
        out.append(body[s:i])
    return out


def norm(s):
    return re.sub(r"\s+", " ", s.strip())


def process(name):
    path = os.path.join(EX, name + ".metta")
    src = open(path).read()
    spans = bang_forms(src)
    new, last, tests = [], 0, {}
    for idx, (s, e) in enumerate(spans):
        form = src[s:e]
        inner = form[2:-1]
        args = split_args(inner)
        new.append(src[last:s])
        if len(args) == 3 and args[0] == "test":
            new.append("!" + args[1])
            tests[idx] = (args[1], args[2])
        else:
            new.append(form)
        last = e
    new.append(src[last:])
    text = "".join(new)
    with tempfile.NamedTemporaryFile("w", suffix=".metta", delete=False) as t:
        t.write(text)
        tmp = t.name
    try:
        try:
            r = subprocess.run([METTA, tmp], capture_output=True, text=True, timeout=20, cwd=EX)
        except subprocess.TimeoutExpired:
            r = None
        all_tests = len(tests) == len(spans)
        if r is None or r.returncode != 0:
            if not all_tests:
                return name, ("timeout" if r is None else "error: " + norm(r.stderr)[:100]), None, []
            return name, None, ["[true]"] * len(spans), []
        hl = [l for l in r.stdout.splitlines() if l.strip()]
        ok = len(hl) == len(spans)
        if not ok and not all_tests:
            return name, f"count mismatch {len(hl)} vs {len(spans)}", None, []
        lines, dis = [], []
        for idx in range(len(spans)):
            if idx in tests:
                lines.append("[true]")
                a, b = tests[idx]
                if ok and norm(hl[idx]) != "[" + norm(b) + "]":
                    dis.append(f"- {name} #{idx}: hyperon={norm(hl[idx])} test-expects=[{norm(b)}]")
            else:
                lines.append(hl[idx])
        return name, None, lines, dis
    finally:
        os.unlink(tmp)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--only")
    ap.add_argument("--jobs", type=int, default=4)
    a = ap.parse_args()
    names = sorted(f[:-6] for f in os.listdir(EX) if f.endswith(".metta"))
    if a.only:
        names = [a.only]
    os.makedirs(GOLD, exist_ok=True)
    skips, diss = [], []
    with ThreadPoolExecutor(a.jobs) as ex:
        results = list(ex.map(process, names))
    for name, err, lines, dis in results:
        if err:
            skips.append(f"- {name}: {err}")
            continue
        with open(os.path.join(GOLD, name + ".expected"), "w") as f:
            f.write("# source: test-verdict + hyperon-0.2.10\n")
            for l in lines:
                f.write(l + "\n")
        diss.extend(dis)
    with open(os.path.join(GOLD, "SKIP.md"), "w") as f:
        f.write("# Examples skipped by scripts/gen-golden.py (no .expected written)\n\n")
        f.write("\n".join(skips) + ("\n" if skips else ""))
    with open(os.path.join(GOLD, "DISAGREE.md"), "w") as f:
        f.write("# Queries where Hyperon output differs from the `test` expectation (information only)\n\n")
        f.write("\n".join(diss) + ("\n" if diss else ""))
    print(f"done: {len(names)-len(skips)} expected, {len(skips)} skipped, {len(diss)} disagree")


main()
