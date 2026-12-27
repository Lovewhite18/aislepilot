"""Verify checked-in evidence and optionally rerun all deterministic dispatch cases."""

import argparse
import csv
import json
from pathlib import Path

from .fleet import evaluate, summary


def read_json(name):
    return Path(name).read_text(encoding="utf-8")


def verify(replay=False):
    with Path("results/episodes.csv").open(encoding="utf-8") as f:
        rows = [
            {
                k: (v if k in ("policy", "mode") else float(v) if k == "ms" else int(v))
                for k, v in row.items()
            }
            for row in csv.DictReader(f)
        ]
    assert len(rows) == len({(r["seed"], r["mode"], r["policy"]) for r in rows}) == 1600
    actual = summary(rows)
    recorded = json.loads(read_json("results/fleet.json"))
    actual["python"] = recorded["python"]
    assert actual == recorded
    if replay:
        for saved, rerun in zip(rows, evaluate(range(1000, 1100)), strict=True):
            rerun.pop("ms")
            saved.pop("ms")
            assert saved == rerun, (saved, rerun)
    cases = json.loads(read_json("bench/language.json"))
    for records in json.loads(read_json("results/language.json")).values():
        for case, record in zip(cases, records, strict=True):
            text, tool, *args = case
            expected = {"tool": tool}
            if args:
                expected.update(target=args[0], duration=args[1])
            assert text == record["request"] and record["expected"] == expected
            assert record["correct"] == (record["actual"] == expected)
    recovery = json.loads(read_json("results/recovery.json"))
    reports = recovery["cases"]
    assert [r["seed"] for r in reports] == list(range(1000, 1100))
    assert recovery["summary"] == {
        "cases": len(reports),
        "found": sum(r["status"] == "found" for r in reports),
        "budget_exhausted": sum(r["status"] == "budget_exhausted" for r in reports),
        "trials": sum(len(r["trials"]) for r in reports),
    }
    for report in reports:
        trials = report["trials"]
        assert [t["cut"] for t in trials] == sorted(t["cut"] for t in trials)
        valid = [
            t
            for t in trials
            if t["delivery"] is not None
            and t["delivery"] <= report["due"]
            and t["points"] >= report["points"]
        ]
        assert valid == ([report["solution"]] if report["status"] == "found" else [])
    print(
        "Evidence consistent."
        + (" Matched 1,600 replay metrics, excluding elapsed time." if replay else "")
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--replay", action="store_true")
    verify(parser.parse_args().replay)
