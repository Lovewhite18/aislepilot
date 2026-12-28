"""Reaggregate checked-in trials and verify exact reference and offline artifacts."""

import csv
import json
from pathlib import Path

from .demo import build, field
from .twins import COHORTS, summarize


def verify():
    root = Path("results/twins")
    report = json.loads((root / "report.json").read_text())
    epochs = json.loads((root / "epochs.json").read_text())
    for name, (start, n) in COHORTS.items():
        with (root / f"{name}.csv").open() as f:
            rows = [
                {k: v if k in ("drift", "policy") else int(v) for k, v in r.items()}
                for r in csv.DictReader(f)
            ]
        assert len(rows) == 2 * n
        for end in (60, 125):
            group = [r for r in rows if r["end"] == end]
            assert [r["seed"] for r in group] == list(range(start, start + n))
            assert all(
                r["low"] <= r["true_delta"] <= r["high"] and r["paths"] <= r["worlds"]
                for r in group
            )
            assert summarize(group) == report[f"{name}_{end}"]
    for name, start in (("stress", 20000), ("replication", 30000)):
        with (root / f"{name}.csv").open() as f:
            rows = list(csv.DictReader(f))
        expected = epochs[name]
        assert [int(r["seed"]) for r in rows] == list(range(start, start + 1000))
        for key in ("certified", "known_new_certified", "pairs", "paths"):
            assert sum(int(r[key]) for r in rows) == expected[key]
        for status in ("contradiction", "correct", "ambiguous", "wrong"):
            group = [r for r in rows if r["fixed"] == status]
            assert [len(group), sum(int(r["certified"]) for r in group)] == expected[status]
        assert all(int(r["low"]) <= int(r["delta"]) <= int(r["high"]) for r in rows)
    assert build() == Path("docs/simulation-lab.html").read_text(encoding="utf8")
    assert field() == Path("docs/twin-lab.html").read_text(encoding="utf8")
    print("Verified all cohort aggregates and the five offline replay records.")


if __name__ == "__main__":
    verify()
