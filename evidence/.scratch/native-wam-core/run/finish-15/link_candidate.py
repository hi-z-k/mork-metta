import json
from pathlib import Path
import subprocess

run = Path(__file__).resolve().parent
root = run.parents[3]
libraries = {}
binary = None
for line in (run / "pinned-build.jsonl").read_text().splitlines():
    if not line.startswith('{"reason":'):
        continue
    event = json.loads(line)
    if event["reason"] != "compiler-artifact":
        continue
    target = event["target"]
    if target["name"] in ("wam_core", "mork_metta") and "lib" in target["kind"]:
        for name in event["filenames"]:
            if name.endswith(".rlib"):
                libraries[target["name"]] = name
    if target["name"] == "wam_core":
        for name in event["filenames"]:
            if name.endswith(".rlib"):
                libraries[target["name"]] = name
    if target["name"] == "mork-metta" and "bin" in target["kind"]:
        binary = event["executable"]

assert binary, "Missing candidate CLI artifact"
assert libraries.keys() == {"wam_core", "mork_metta"}, libraries
subprocess.run(
    [
        "rustc", "--edition=2024", "-O",
        "-L", f"dependency={root / 'target/release/deps'}",
        "--extern", f"mork_metta={libraries['mork_metta']}",
        "--extern", f"wam_core={libraries['wam_core']}",
        str(run / "phases.rs"), "-o", str(run / "phases-candidate"),
    ],
    check=True,
)
(run / "candidate-path").write_text(str(run / "candidate-cli") + "\n")
