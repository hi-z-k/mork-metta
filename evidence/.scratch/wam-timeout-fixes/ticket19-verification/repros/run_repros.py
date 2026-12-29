import json
import subprocess
from pathlib import Path

verif = Path("/verif")
repros_dir = verif / "repros"
raw_dir = repros_dir / "raw"
baseline_bin = verif / "bin/baseline-mork-metta"
candidate_bin = verif / "bin/candidate-mork-metta"

results = []
for metta_file in sorted(repros_dir.glob("*.metta")):
    name = metta_file.stem
    row = {"name": name, "runs": {}}
    for label, cmd in [
        ("baseline_wam", ["timeout", "10", str(baseline_bin), "--wam", str(metta_file)]),
        ("candidate_wam", ["timeout", "10", str(candidate_bin), "--wam", str(metta_file)]),
        ("candidate_vm", ["timeout", "10", str(candidate_bin), str(metta_file)]),
    ]:
        p = subprocess.run(cmd, capture_output=True, text=True)
        (raw_dir / f"{name}.{label}.stdout").write_text(p.stdout)
        (raw_dir / f"{name}.{label}.stderr").write_text(p.stderr)
        row["runs"][label] = {
            "exit_code": p.returncode,
            "stdout": p.stdout,
            "stderr": p.stderr,
        }
    row["wam_parity"] = (
        row["runs"]["baseline_wam"]["exit_code"] == row["runs"]["candidate_wam"]["exit_code"]
        and row["runs"]["baseline_wam"]["stdout"] == row["runs"]["candidate_wam"]["stdout"]
        and row["runs"]["baseline_wam"]["stderr"] == row["runs"]["candidate_wam"]["stderr"]
    )
    results.append(row)
    print(f"=== {name} | wam_parity={row['wam_parity']} ===")
    for label in ("baseline_wam", "candidate_wam", "candidate_vm"):
        r = row["runs"][label]
        so = r["stdout"].strip().replace("\n", " | ")
        se = r["stderr"].strip().replace("\n", " | ")
        if len(so) > 180:
            so = so[:180] + "...(" + str(len(r["stdout"])) + " chars)"
        print(f"  {label}: exit={r['exit_code']} stdout={so!r} stderr={se!r}")

(repros_dir / "repros_summary.json").write_text(json.dumps(results, indent=2))
