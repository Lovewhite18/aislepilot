"""No model files, network or match CSVs required for these tests."""

import json
import shutil

import pytest

from aislepilot.planner import Evidence, compact, label, options, run
from aislepilot.planner_lab import investigate
from bench.planner import DEST, MODES, reference, verify, verify_manifest

Q = {"ids": ["A", "B"], "radius": 0.3, "start": 0}
PRIMARY = {"side": "IN", "minimum": 0.2}


class Script:
    def __init__(self, *outputs):
        self.outputs = iter(outputs)
        self.views = []

    def decide(self, primary, radius, seen, previous="", finish=False):
        self.views.append((list(seen), finish))
        return {
            "output": next(self.outputs),
            "prompt": compact(primary, radius, seen, previous, finish),
        }


class Tools:
    def __init__(self, **values):
        self.values = values
        self.calls = []

    def get(self, tool, q):
        self.calls.append(tool)
        return self.values[tool]


def test_same_plan_different_actions_and_reject_only():
    model = Script("peer trim", "clock", "stable")
    tools = Tools(peer=PRIMARY, clock=[{"status": "inside"}, {"status": "flip"}])
    loop = run(model, tools, Q, primary=PRIMARY)
    assert model.views == [([], False), (["peer"], False), (["peer", "clock"], True)]
    assert tools.calls == ["peer", "clock"]
    assert loop["answer"] == "stable" and loop["guarded"] == "abstain"
    assert label(PRIMARY, loop["observations"]) == "escalate"
    frozen = run(
        Script("escalate"),
        Tools(peer=PRIMARY, trim=[PRIMARY] * 2),
        Q,
        "frozen",
        loop["turns"][0],
        PRIMARY,
    )
    assert frozen["tools"] == ["peer", "trim"]
    assert frozen["guarded"] == "abstain"  # lucky guess without required clock


def test_stopping_and_missing_data():
    early = run(Script("stop", "missing"), Tools(), Q, primary=PRIMARY)
    assert early["tools"] == [] and not early["supported"]
    missing = run(Script("peer clock", "stop", "missing"), Tools(peer=None), Q, primary=PRIMARY)
    assert missing["tools"] == ["peer"] and missing["supported"]
    assert label(PRIMARY, {"peer": PRIMARY, "clock": [None, None]}) == "abstain"
    assert label(PRIMARY, {"peer": {"side": "OUT"}, "trim": [PRIMARY, None]}) == "abstain"
    assert reference(0.3, PRIMARY, {"peer": None}) == ("missing", ["peer"])


def test_grammar_allows_suboptimal_choices_but_no_duplicate_tools():
    assert len(options({})) == 7
    assert options({"peer": PRIMARY}) == ["clock", "trim", "stop"]
    assert not options({"trim": [], "clock": []})
    for first in ["peer peer", "peer shell", "stable", "clock peer trim"]:
        with pytest.raises(ValueError):
            run(Script(first), Tools(), Q, primary=PRIMARY)
    with pytest.raises(ValueError):
        run(Script("peer trim", "peer"), Tools(peer=PRIMARY), Q, primary=PRIMARY)
    with pytest.raises(ValueError):
        run(Script("stop", "peer"), Tools(), Q, primary=PRIMARY)


def test_snapshot_and_reexecution():
    rows = [json.loads(line) for line in (DEST / "traces.jsonl").read_text().splitlines()]
    meta = json.loads((DEST / "manifest.json").read_text(encoding="utf8"))
    verify_manifest(rows, meta)
    verify(rows)
    for row in rows:
        for mode in MODES:
            actual = row["runs"][mode]
            turns = [{k: t[k] for k in ("output", "prompt")} for t in actual["turns"]]
            replay = run(
                Script(*(t["output"] for t in turns)),
                Tools(**row["full"]),
                row["query"],
                mode,
                primary=row["primary"],
            )
            assert turns == replay["turns"]
            for key in ("tools", "observations", "answer", "guarded", "supported"):
                assert replay[key] == actual[key]
    rows[0]["runs"]["loop"]["turns"][1]["prompt"] += " leaked answer"
    with pytest.raises(AssertionError):
        verify(rows)
    with pytest.raises(AssertionError):
        verify_manifest(rows[1:], meta)


@pytest.mark.parametrize(
    "change",
    [
        {"start": float("inf")},
        {"radius": True},
        {"radius": 0},
        {"ids": ["A", "A"]},
        {"ids": ["A"]},
        {"ids": "AB"},
    ],
)
def test_invalid_request_never_reaches_worker(change):
    with pytest.raises(ValueError):
        investigate(None, None, {**Q, **change})


@pytest.mark.skipif(not shutil.which("node"), reason="Node required for CSV tools")
def test_csv_subprocess_and_comparison(tmp_path):
    def csv(name, x):
        path = tmp_path / name
        path.write_text(
            "time,robot_id,x,y\n"
            + "".join(f"{t / 10},A,0,0\n{t / 10},B,{x},0\n" for t in range(51))
        )
        return path

    with Evidence(csv("a.csv", 0.2), csv("b.csv", 0.4)) as tools:
        with pytest.raises(ValueError, match="Unknown tool"):
            tools.get("delete", Q)
        with pytest.raises(ValueError, match="coverage"):
            tools.get("start", {**Q, "start": -1})
        model = Script("peer clock", "trim", "persistent", "edge", "abstain")
        data = investigate(model, tools, {**Q, "compare": True})
        assert data["rule_from_loop_evidence"] == "persistent"
        assert data["runs"]["loop"]["supported"]
        assert data["runs"]["frozen"]["guarded"] == "abstain"
        assert data["runs"]["rule"]["supported"]
        assert data["runs"]["fixed"]["answer"] == "abstain"
        assert data["runs"]["direct"]["tools"] == []
