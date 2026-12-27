"""Independent hidden-controller evaluation and paired uncertainty estimates."""

import argparse
import csv
import json
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from random import Random
from statistics import mean, median
from time import perf_counter

from aislepilot.probes import certified_count, labels, outcomes, probe_tree, sign
from aislepilot.simulation import manifest, run
from aislepilot.twins import WORLDS, Controller, first, identify, partition, prevent

COHORTS = {"weighted": (20000, 1000), "nearest": (21000, 300), "rollout": (22000, 100)}
METHODS = ("balanced", "information", "ec2", "myopic", "targeted")


def read_controller(tree, hardware):
    """The test harness alone can query the hidden comparator."""
    used = 0
    while "test" in tree:
        r, a, b = tree["test"]
        answer = hardware.compare(r, a, b)
        tree = tree["answers"][answer]
        used += 1
    return (tree["signs"][0] if len(tree["signs"]) == 1 else None), used


def evaluate(seed, policy, t, firmware, long_mask):
    shift = manifest(seed)
    real = Controller(firmware, collect=False)
    history = run(shift, policy, motion=real, until=t)
    cf = prevent(shift)[0]
    target = (
        run(cf, policy, motion=real, until=t, trace=False)["summary"]["points"]
        - history["summary"]["points"]
    )
    start = perf_counter()
    blocks = partition(shift, policy, history)
    classes = outcomes(blocks)
    mask = sum(classes)
    seconds = perf_counter() - start
    assert (long_mask & mask) == long_mask and (1 << firmware) & long_mask
    assert [b.delta for b in blocks if b.mask & (1 << firmware)] == [target]
    size = mask.bit_count()
    low = min(b.delta for b in blocks)
    high = max(b.delta for b in blocks)
    modal = max((0, 1, -1), key=lambda v: classes[v + 1].bit_count())
    row = {
        "seed": seed,
        "policy": policy,
        "end": t,
        "firmware": firmware,
        "observed": history["summary"]["points"],
        "true_delta": target,
        "low": low,
        "high": high,
        "worlds": size,
        "paths": len(blocks),
        "ambiguous": int(sign(low) != sign(high)),
        "reversal": int(low < 0 < high),
        "modal_wrong": int(modal != sign(target)),
        "wait_unanimous": int(len(labels(long_mask, classes)) == 1),
    }
    for method in METHODS:
        for budget in (1, 2):
            tree = probe_tree(mask, classes, budget, method)
            cert = certified_count(tree)
            answer, used = read_controller(tree, real)
            assert answer is None or answer == sign(target)
            row[f"{method}_{budget}_cert"] = cert
            row[f"{method}_{budget}_resolved"] = int(answer is not None)
            row[f"{method}_{budget}_used"] = used
    if 20000 <= seed < 20024 and t == 60:
        # Bypass representative selection and all inference in the counterfactual control.
        start = perf_counter()
        left = mask
        while left:
            w = first(left)
            score = run(cf, policy, motion=Controller(w, collect=False), until=t, trace=False)[
                "summary"
            ]["points"]
            assert [b.delta for b in blocks if b.mask & (1 << w)] == [score - row["observed"]]
            left ^= 1 << w
        return row, (size, len(blocks), seconds, perf_counter() - start)
    return row, None


def drift(seed, firmware):
    shift = manifest(seed)
    late = Random(3_000_000 + seed).randrange(len(WORLDS))
    a, b = (Controller(w, collect=False) for w in (firmware, late))

    def moving(s):
        return a(s) if s.tick < 30 else b(s)

    log = run(shift, "weighted", motion=moving, until=60)
    try:
        blocks = partition(shift, "weighted", log)
    except ValueError as exc:
        if "contradicts controller family" not in str(exc):
            raise
        return "contradiction"
    target = (
        run(prevent(shift)[0], "weighted", motion=moving, until=60, trace=False)["summary"][
            "points"
        ]
        - log["summary"]["points"]
    )
    predictions = {sign(r.delta) for r in blocks}
    if len(predictions) > 1:
        return "ambiguous"
    return "correct" if sign(target) in predictions else "wrong"


def case(task):
    policy, seed = task
    firmware = Random(2_000_000 + seed).randrange(len(WORLDS))
    shift = manifest(seed)
    full = run(shift, policy, motion=Controller(firmware, collect=False))
    long_mask = identify(shift, policy, full)
    short, check = evaluate(seed, policy, 60, firmware, long_mask)
    long, _ = evaluate(seed, policy, 125, firmware, long_mask)
    short["drift"] = drift(seed, firmware) if policy == "weighted" else ""
    long["drift"] = ""
    return short, long, check


def interval(xs):
    if not xs:
        return None
    rng = Random(9713)
    draws = sorted(sum(rng.choices(xs, k=len(xs))) / len(xs) for _ in range(5000))
    return [round(x, 6) for x in (mean(xs), draws[125], draws[4874])]


def summarize(rows):
    ambiguous = [r for r in rows if r["ambiguous"]]
    summary = {
        "logs": len(rows),
        "ambiguous": len(ambiguous),
        "strict_reversals": sum(r["reversal"] for r in rows),
        "modal_errors": sum(r["modal_wrong"] for r in rows),
        "wait_resolved": sum(r["wait_unanimous"] for r in ambiguous),
        "worlds": sum(r["worlds"] for r in rows),
        "paths": sum(r["paths"] for r in rows),
        "median_worlds": median(r["worlds"] for r in rows),
        "median_paths": median(r["paths"] for r in rows),
        "drift": dict(Counter(r["drift"] for r in rows if r["drift"])),
    }
    if ambiguous:
        for method in METHODS:
            for b in (1, 2):
                name = f"{method}_{b}"
                expected = [r[name + "_cert"] / r["worlds"] for r in ambiguous]
                differences = [
                    (r[f"targeted_{b}_cert"] - r[name + "_cert"]) / r["worlds"] for r in ambiguous
                ]
                assert all(x >= 0 for x in differences)
                summary[name] = {
                    "resolved": sum(r[name + "_resolved"] for r in ambiguous),
                    "expected": round(mean(expected), 6),
                    "paired_gap_95": interval(differences),
                    "probes": sum(r[name + "_used"] for r in ambiguous),
                }
    return summary


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, default=Path("results/twins"))
    parser.add_argument("--workers", type=int, default=3)
    parser.add_argument("--smoke", action="store_true")
    args = parser.parse_args()
    if args.smoke and args.out == Path("results/twins"):
        parser.error("Use a separate --out directory for smoke tests")
    args.out.mkdir(exist_ok=True, parents=True)
    report = {}
    checks = []
    with ProcessPoolExecutor(max_workers=args.workers) as pool:
        for policy, (start, n) in COHORTS.items():
            rows = []
            tasks = [(policy, i) for i in range(start, start + (3 if args.smoke else n))]
            for short, long, check in pool.map(case, tasks, chunksize=2):
                rows.extend([short, long])
                if check:
                    checks.append(check)
            with (args.out / (policy + ".csv")).open("w", newline="", encoding="utf8") as f:
                writer = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator="\n")
                writer.writeheader()
                writer.writerows(rows)
            for end in (60, 125):
                name = policy + "_" + str(end)
                report[name] = summarize([r for r in rows if r["end"] == end])
                print(name, report[name]["ambiguous"], report[name]["strict_reversals"], flush=True)
    report["direct_check"] = dict(
        zip(("worlds", "paths", "partition_seconds", "direct_seconds"), map(sum, zip(*checks)))
    )
    (args.out / "report.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf8")


if __name__ == "__main__":
    main()
