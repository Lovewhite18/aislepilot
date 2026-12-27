"""Offline case series. Choose the first missed deadline from each mixed shift."""

import json
from pathlib import Path

from aislepilot.simulation import manifest
from aislepilot.tools import recover, replay


def main():
    rows = []
    for seed in range(1000, 1100):
        shift = manifest(seed)
        done = replay(shift, "rollout")["frames"][-1]["done"]
        missed = sorted((j.due, j.name) for j in shift.jobs if done.get(j.name, 999) > j.due)
        if missed:
            order = missed[0][1]
            report = recover(shift, "rollout", order)
            rows.append(dict(seed=seed, **report))
    result = {
        "cases": len(rows),
        "found": sum(r["status"] == "found" for r in rows),
        "budget_exhausted": sum(r["status"] == "budget_exhausted" for r in rows),
        "trials": sum(len(r["trials"]) for r in rows),
    }
    print(result)
    Path("results/recovery.json").write_text(
        json.dumps({"summary": result, "cases": rows}, indent=2) + "\n", encoding="utf-8"
    )


if __name__ == "__main__":
    main()
