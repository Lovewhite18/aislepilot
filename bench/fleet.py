"""Paired comparisons. Resample seeds as clusters, keeping their four shifts together."""

import argparse
import csv
import json
import math
import platform
import random
from collections import defaultdict
from pathlib import Path
from statistics import mean, median
from time import perf_counter

from aislepilot.simulation import POLICIES, audit, manifest, run

MODES = ("clear", "closure", "outage", "mixed")


def evaluate(seeds):
    for seed in seeds:
        for mode in MODES:
            shift = manifest(seed, mode)
            for policy in POLICIES:
                start = perf_counter()
                trace = run(shift, policy)
                elapsed = 1000 * (perf_counter() - start)
                transitions = audit(trace)
                yield dict(
                    seed=seed,
                    mode=mode,
                    policy=policy,
                    **trace["summary"],
                    transitions=transitions,
                    ms=round(elapsed, 3),
                )


def summary(rows):
    result = {"python": platform.python_version(), "policies": {}, "paired": {}, "modes": {}}
    for policy in POLICIES:
        group = [r for r in rows if r["policy"] == policy]
        times = sorted(r["ms"] for r in group)
        result["policies"][policy] = {
            "episodes": len(group),
            **{
                key: sum(r[key] for r in group)
                for key in (
                    "points",
                    "available",
                    "on_time",
                    "delivered",
                    "orders",
                    "moves",
                    "changes",
                    "decisions",
                    "transitions",
                )
            },
            "median_ms": round(median(times), 2),
            "p95_ms": round(times[math.ceil(0.95 * len(times)) - 1], 2),
        }
        result["modes"][policy] = {
            mode: round(mean(r["points"] for r in group if r["mode"] == mode), 3) for mode in MODES
        }
    scores = {(r["seed"], r["mode"], r["policy"]): r["points"] for r in rows}
    for baseline in POLICIES[:-1]:
        deltas = defaultdict(list)
        for (seed, mode, policy), value in scores.items():
            if policy == "rollout":
                deltas[seed].append(value - scores[seed, mode, baseline])
        rng = random.Random(314159)
        clusters = [mean(group) for group in deltas.values()]
        draws = sorted(
            sum(rng.choices(clusters, k=len(clusters))) / len(clusters) for _ in range(5000)
        )
        all_deltas = [x for group in deltas.values() for x in group]
        result["paired"][baseline] = {
            "mean_point_delta": round(mean(clusters), 3),
            "seed_bootstrap_95": [round(draws[i], 3) for i in (125, 4874)],
            "wins": sum(d > 0 for d in all_deltas),
            "ties": all_deltas.count(0),
            "losses": sum(d < 0 for d in all_deltas),
        }
    return result


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--seeds", type=int, default=100)
    parser.add_argument("--out", type=Path, default=Path("results"))
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    rows = list(evaluate(range(1000, 1000 + args.seeds)))
    with (args.out / "episodes.csv").open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    report = json.dumps(summary(rows), indent=2)
    (args.out / "fleet.json").write_text(report + "\n", encoding="utf-8")
    print(report)


if __name__ == "__main__":
    main()
