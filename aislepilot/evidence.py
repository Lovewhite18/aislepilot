"""Evidence for claims about preventing a pause. All examples are simulations."""

import argparse
import json
from dataclasses import asdict, replace
from pathlib import Path
from random import Random

from .epochs import Versions, epoch_report, split_paths
from .probes import certified_count, outcomes, probe_tree
from .simulation import audit, manifest, run
from .twins import WORLDS, Controller, partition, prevent, same
from .world import Incident


def sampled(seed):
    """Public demonstration fixtures and the benchmark's independent profile draw."""
    return {8: 12391, 31: 1977}.get(seed, Random(2_000_000 + seed).randrange(len(WORLDS)))


def example(seed=8, end=60, policy="weighted", *, switch=None):
    shift = manifest(seed)
    hardware = Controller(sampled(seed), collect=False)
    if switch is not None:
        if type(switch) is not int or not 0 < switch < end:
            raise ValueError("Specify a switch inside the logged interval")
        hardware = Versions(
            switch,
            hardware,
            Controller(Random(3_000_000 + seed).randrange(len(WORLDS)), collect=False),
        )
    return run(shift, policy, motion=hardware, until=end)


def restore(log):
    """Replay AislePilot exports, including extra browser incidents."""
    base = manifest(log["seed"])
    if len(log["incidents"]) > 12:
        raise ValueError("Too many events")
    return replace(base, incidents=tuple(Incident(**item) for item in log["incidents"]))


def points_by_tick(trace):
    return [
        sum(j["value"] for j in trace["jobs"] if f["done"].get(j["name"], 999) <= j["due"])
        for f in trace["frames"]
    ]


def compact(trace):
    return {
        "points": points_by_tick(trace),
        "positions": [[r["pos"] for r in f["robots"]] for f in trace["frames"]],
        "closed": [f["closed"] for f in trace["frames"]],
    }


def investigate(log, *, budget=2, include_frames=False):
    """Input is a factual log only. No reference to the sampled controller."""
    shift = restore(log)
    end = log["limit"]
    policy = log["policy"]
    alternative, event = prevent(shift)
    if end <= event.at:
        raise ValueError("Choose an observation horizon after the first pause")
    blocks = partition(shift, policy, log)
    classes = outcomes(blocks)
    mask = sum(classes)
    tree = probe_tree(mask, classes, budget)
    report = {
        "seed": shift.seed,
        "policy": policy,
        "end": end,
        "removed": asdict(event),
        "observed": log["summary"]["points"],
        "candidates": len(WORLDS),
        "matching": mask.bit_count(),
        "paths": len(blocks),
        "sign_counts": dict(zip(("loss", "flat", "gain"), [c.bit_count() for c in classes])),
        "status": "determined" if len(tree["signs"]) == 1 else "ambiguous",
        "calibration": tree,
        "resolvable": certified_count(tree),
    }
    witnesses = []
    alternatives = []
    for extreme in (min, max):
        block = extreme(blocks, key=lambda b: b.delta)
        device = Controller(block.controller, collect=False)
        factual = run(shift, policy, motion=device, until=end)
        if not same(factual["frames"], log["frames"]):
            raise RuntimeError("Witness fails the factual replay")
        changed = run(alternative, policy, motion=device, until=end)
        audit(changed)
        if changed["summary"]["points"] != report["observed"] + block.delta:
            raise RuntimeError("Wrong counterfactual witness")
        witnesses.append(
            {
                "id": block.controller,
                "orders": WORLDS[block.controller],
                "points": changed["summary"]["points"],
                "delta": block.delta,
            }
        )
        alternatives.append(compact(changed))
    report["witnesses"] = witnesses
    report["first_split"] = next(
        (i for i, (a, b) in enumerate(zip(*(x["positions"] for x in alternatives))) if a != b), None
    )
    if include_frames:
        report.update(layout=log["layout"], factual=compact(log), alternatives=alternatives)
    return report


def calibrate(seed, tree):
    """Simulated test bench. Used after the decision tree has been computed."""
    hardware = Controller(sampled(seed), collect=False)
    answers = []
    while "test" in tree:
        answer = hardware.compare(*tree["test"])
        answers.append(answer)
        tree = tree["answers"][answer]
    return answers


def demonstrate(seed=8, end=60):
    report = investigate(example(seed, end), include_frames=True)
    report["responses"] = calibrate(seed, report["calibration"])
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seed", type=int, default=8)
    parser.add_argument("--end", type=int, default=60)
    parser.add_argument(
        "--policy", default="weighted", choices=("weighted", "rollout", "nearest", "deadline")
    )
    parser.add_argument("--log", type=Path, help="Use a JSON trace instead of generating a sample")
    parser.add_argument("--export-log", type=Path)
    parser.add_argument("--update", type=int, help="Assume one known controller update tick")
    parser.add_argument(
        "--simulate-switch",
        type=int,
        help="Generate a switched log. Use --update separately to inform the analyst.",
    )
    parser.add_argument("--budget", type=int, default=2, choices=(0, 1, 2))
    args = parser.parse_args()
    log = (
        json.loads(args.log.read_text(encoding="utf-8-sig"))
        if args.log
        else example(args.seed, args.end, args.policy, switch=args.simulate_switch)
    )
    if args.update is not None:
        report = epoch_report(split_paths(restore(log), log["policy"], log, args.update))
    else:
        report = investigate(log, budget=args.budget)
    if args.export_log:
        with args.export_log.open("x", encoding="utf8") as f:
            json.dump(log, f)
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
