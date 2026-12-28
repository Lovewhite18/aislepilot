"""Post-hoc decomposition using existing observations, without new model calls."""

import argparse
import json
from collections import Counter
from pathlib import Path

from aislepilot.planner import label

from .planner import DEST, verify, verify_manifest, write


def diagnose(records):
    rows = [r for r in records if r["group"] == "main"]
    output = {"scope": "post-hoc, main only, no additional calls", "n": len(rows)}
    for mode in ("frozen", "loop"):
        states, confusion = Counter(), Counter()
        for row in rows:
            res = row["runs"][mode]
            target = row["target"]
            numeric = label(row["primary"], res["observations"])
            enough = set(row["required"]) <= set(res["tools"])
            assert numeric == (target if enough else "abstain")
            states["insufficient_evidence"] += not enough
            states["misread_complete_evidence"] += enough and res["answer"] != target
            states["grounded"] += enough and res["answer"] == target
            states["rule_readout_from_same_observations"] += numeric == target
            confusion[target + " -> " + res["answer"]] += 1
        output[mode] = {**states, "target_to_answer": dict(confusion)}
    output["initial_plans"] = dict(Counter(r["runs"]["loop"]["turns"][0]["output"] for r in rows))
    output["raw_answer_changed"] = [
        r["id"] for r in rows if r["runs"]["frozen"]["answer"] != r["runs"]["loop"]["answer"]
    ]
    return output


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, default=DEST)
    folder = parser.parse_args().out
    rows = [json.loads(line) for line in (folder / "traces.jsonl").read_text().splitlines()]
    verify_manifest(rows, json.loads((folder / "manifest.json").read_text(encoding="utf8")))
    verify(rows)
    report = diagnose(rows)
    write(folder / "diagnosis.json", report)
    print(json.dumps(report, indent=2))
