"""Post-hoc study of known update times. Uses an independent replication set."""

import argparse
import csv
import json
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from random import Random

from aislepilot.epochs import Versions, split_paths
from aislepilot.probes import sign
from aislepilot.simulation import manifest, run
from aislepilot.twins import WORLDS, Controller, partition, prevent


def study(seed):
    i, j = [Random(k + seed).randrange(len(WORLDS)) for k in (2_000_000, 3_000_000)]
    shift = manifest(seed)
    hardware = Versions(30, Controller(i, collect=False), Controller(j, collect=False))
    log = run(shift, "weighted", motion=hardware, until=60)
    cf = run(prevent(shift)[0], "weighted", motion=hardware, until=60)
    target = cf["summary"]["points"] - log["summary"]["points"]
    try:
        static = {sign(b.delta) for b in partition(shift, "weighted", log)}
        status = (
            "ambiguous" if len(static) > 1 else ("correct" if sign(target) in static else "wrong")
        )
    except ValueError as e:
        if "contradicts controller family" not in str(e):
            raise
        status = "contradiction"
    paths = split_paths(shift, "weighted", log, 30)
    assert [b.delta for b in paths if b.old & (1 << i) and b.new & (1 << j)] == [target]
    # Ask what could be inferred even if the entire current configuration were known.
    known_new = {sign(b.delta) for b in paths if b.new & (1 << j)}
    assert sign(target) in known_new
    scores = [p.delta for p in paths]
    return {
        "seed": seed,
        "old": i,
        "new": j,
        "delta": target,
        "fixed": status,
        "pairs": sum(b.size for b in paths),
        "paths": len(paths),
        "low": min(scores),
        "high": max(scores),
        "certified": int(sign(min(scores)) == sign(max(scores))),
        "known_new_certified": int(len(known_new) == 1),
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--workers", type=int, default=4)
    parser.add_argument("--out", type=Path, default=Path("results/twins"))
    args = parser.parse_args()
    args.out.mkdir(exist_ok=True, parents=True)
    with ProcessPoolExecutor(max_workers=args.workers) as pool:
        summary = {}
        for name, start in [("stress", 20000), ("replication", 30000)]:
            rows = list(pool.map(study, range(start, start + 1000), chunksize=3))
            with (args.out / f"{name}.csv").open("w", newline="", encoding="utf8") as f:
                writer = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator="\n")
                writer.writeheader()
                writer.writerows(rows)
            summary[name] = {
                k: sum(r[k] for r in rows)
                for k in ("pairs", "paths", "certified", "known_new_certified")
            }
            for status in ("correct", "wrong", "contradiction", "ambiguous"):
                group = [r for r in rows if r["fixed"] == status]
                summary[name][status] = [len(group), sum(r["certified"] for r in group)]
            print(name, summary[name], flush=True)
    (args.out / "epochs.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf8")


if __name__ == "__main__":
    main()
