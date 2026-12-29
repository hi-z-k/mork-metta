import csv
import html
import json
import math
from pathlib import Path
from statistics import median

root = Path(__file__).resolve().parent
rows = []
for mode, folder, metric in [
    ("Cold CLI", "cold-reviewed", "wall_ns"),
    ("Reused machine", "warm-reviewed", "repeat_ns"),
]:
    records = [
        json.loads(line) for line in (root / folder / "samples.jsonl").read_text().splitlines()
    ]
    cases = dict.fromkeys(record["case"] for record in records)
    for case in cases:
        groups = {
            role: [
                row for row in records
                if row["case"] == case and row["role"] == role and row["block"] > 0
            ]
            for role in ("vm", "base", "candidate")
        }
        signature = "semantic_sha256" if metric == "wall_ns" else "answers"
        vm_signature = groups["vm"][0].get(signature)
        values = {}
        for role, group in groups.items():
            matches = all(
                row.get("outcome", "ok") == "ok" and row.get(signature) == vm_signature
                for row in group
            )
            values[role] = median(row[metric] for row in group) / 1e6 if matches else None
        vm, before, after = (values[key] for key in ("vm", "base", "candidate"))
        rows.append({
            "mode": mode, "case": case, "vm_ms": vm, "baseline_ms": before,
            "candidate_ms": after, "baseline_over_vm": before / vm if before else None,
            "candidate_over_vm": after / vm if after else None,
        })

with (root / "component-results.csv").open("w", newline="") as stream:
    writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
    writer.writeheader()
    writer.writerows(rows)

names = {
    "startup": "Empty file",
    "recursion_search": "Recursive search",
    "query_hit": "Query hit",
    "query_miss": "Query miss",
    "facts_only_20000": "Load 20,000 facts",
    "join_none_20000": "Empty join",
    "broad_match_20000": "Broad match",
    "inc_rule_20000": "Repeated increment",
    "mixed_control_5000": "Mixed control",
}


def lane(ratio, phase):
    if ratio is None:
        return "<small>Different output</small>"
    center = 50
    x = min(100, max(0, 50 + 10 * math.log2(ratio)))
    left, width = min(x, center), max(1, abs(x - center))
    return (
        f'<div class="lane"><div class="track"><span class="{phase}" '
        f'style="left:{left:.2f}%;width:{width:.2f}%"></span></div>'
        f'<span>{ratio:.2f}×</span></div>'
    )


content = []
for mode in dict.fromkeys(row["mode"] for row in rows):
    content.append(f"<h3>{html.escape(mode)}</h3>")
    for row in rows:
        if row["mode"] != mode:
            continue
        name = names.get(row["case"], row["case"].capitalize())
        content.append(
            f'<div class="row"><span>{html.escape(name)}</span><div>'
            + lane(row["baseline_over_vm"], "base")
            + lane(row["candidate_over_vm"], "candidate")
            + "</div></div>"
        )

(root / "component-comparison.html").write_text("""<!doctype html>
<html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width">
<title>WAM runtime compared with the archived VM</title>
<style>
h3 { margin: 16px 0 4px }
p { color: var(--muted-foreground); margin: 6px 0 10px }
.row { display: grid; grid-template-columns: minmax(94px, 0.8fr) 2fr; gap: 8px;
  align-items: center; min-height: 36px; border-bottom: 1px solid var(--border); }
.lane { display: grid; grid-template-columns: 1fr 53px; align-items: center; gap: 5px;
  font: 12px var(--font-mono); min-height: 16px; }
.track { height: 8px; position: relative; }
.track:before { content: ""; width: 1px; height: 100%; position: absolute;
  left: 50%; background: var(--foreground); opacity: .5; }
.track span { display: block; position: absolute; height: 8px; border-radius: 3px; }
.base { background: var(--chart-1); }
.candidate { background: var(--chart-2); }
.key { display: inline-block; width: .65em; height: .65em; border-radius: 2px; margin-right: .3em; }
</style>
<p>Time relative to the archived VM. The center line marks 1×. Left is faster.</p>
<p><span class="key base"></span>Previous WAM &nbsp; <span class="key candidate"></span>Updated WAM</p>
""" + "".join(content) + "</html>\n")
