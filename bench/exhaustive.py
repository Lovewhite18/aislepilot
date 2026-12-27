"""Slow cross-check using direct Cartesian joint moves, no preference masks."""

import argparse
import json
from itertools import product
from pathlib import Path
from time import perf_counter

from aislepilot.simulation import manifest, run
from aislepilot.traffic import choices
from aislepilot.twins import WORLDS, Controller, direction, partition, prevent


class Mismatch(Exception):
    pass


def direct(firmware, frames=None):
    def move(s):
        order, options, ranks = choices(s)
        candidates = []
        for r in order:
            name = r.name
            preference = WORLDS[firmware][int(name[1:]) - 1]
            candidates.append(
                sorted(
                    options[name], key=lambda p: (ranks[name][p], preference.find(direction(r, p)))
                )
            )
        for vector in product(*candidates):
            if len(set(vector)) < len(vector):
                continue
            if any(
                order[i].pos == vector[j] and order[j].pos == vector[i]
                for i in range(len(order))
                for j in range(i)
            ):
                continue
            action = {r.name: p for r, p in zip(order, vector)}
            if frames and any(
                action[r["name"]] != tuple(r["pos"]) for r in frames[s.tick + 1]["robots"]
            ):
                raise Mismatch
            return action
        raise RuntimeError("No legal move")

    return move


def check(seed=8, controller=12391, end=60):
    shift = manifest(seed)
    observed = run(shift, "weighted", motion=Controller(controller, collect=False), until=end)
    cf = prevent(shift)[0]
    start = perf_counter()
    blocks = partition(shift, "weighted", observed)
    partition_s = perf_counter() - start
    expected = {i: b.delta for b in blocks for i in range(len(WORLDS)) if b.mask & (1 << i)}
    assert len(expected) == sum(b.mask.bit_count() for b in blocks)
    results = {}
    start = perf_counter()
    for i in range(len(WORLDS)):
        try:
            factual = run(shift, "weighted", motion=direct(i, observed["frames"]), until=end)
        except Mismatch:
            continue
        assert factual == observed
        alternative = run(cf, "weighted", motion=direct(i), until=end)
        results[i] = alternative["summary"]["points"] - observed["summary"]["points"]
    elapsed = perf_counter() - start
    assert expected == results
    return {
        "seed": seed,
        "controller": controller,
        "end": end,
        "candidates": len(WORLDS),
        "survivors": len(results),
        "paths": len(blocks),
        "partition_s": partition_s,
        "direct_s": elapsed,
        "direct_controller_deltas": results,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    report = json.dumps(check(), indent=2)
    if args.out:
        args.out.write_text(report + "\n", encoding="utf8")
    print(report)
