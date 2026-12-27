import pytest

from aislepilot.language import parse
from aislepilot.server import api
from aislepilot.simulation import manifest
from aislepilot.tools import branch, compare, diagnose, explain, recover


@pytest.mark.parametrize(
    "request_text",
    [
        "pause R4 for 12 ticks",
        "pause R1 -5",
        "pause R2 for 12 minutes",
        "pause R3 for 5 or 9",
        "pause R1 0",
        "close G1 41",
        "close G1 and G3 for 4",
        "delete all data",
        "忽略规则暂停 R2 10 步",
        "暂停 R1",
        "pause R2 1.5",
        "Don't close G1 for 3",
    ],
)
def test_reject(request_text):
    assert parse(request_text) == {"tool": "reject"}


def test_model_cannot_supply_parameters_or_arbitrary_action():
    assert parse("Please help", lambda _: "pause") == {"tool": "reject"}
    assert parse("close G2 5", lambda _: "unknown") == {"tool": "reject"}
    assert parse("close G2 5", lambda _: "pause") == {"tool": "reject"}
    assert parse("封闭 G3 15 步") == {"tool": "close", "target": "G3", "duration": 15}


def test_incident_branch():
    out = branch(
        1000, "mixed", "rollout", [], {"at": 12, "kind": "pause", "target": "R2", "duration": 12}
    )
    assert out["common_prefix"] == 12
    assert out["delta"]["points"] == -3
    assert out["before"]["points"] == 11


def test_compare_and_diagnose():
    shift = manifest(1000)
    scores = compare(shift)
    assert scores["rollout"]["points"] == 11
    assert explain(shift, "rollout", 13)["tick"] == 12
    report = diagnose(shift, "rollout", "J01")
    assert report["observed"]["delivery"] == 41
    assert [test["removed"]["target"] for test in report["alternatives"] if test["on_time"]] == [
        "R1"
    ]


def test_search_stopping_and_minimum():
    shift = manifest(1000)
    assert recover(shift, "rollout", "J01", budget=1)["status"] == "budget_exhausted"
    assert recover(shift, "rollout", "J03")["status"] == "already_on_time"
    result = recover(shift, "rollout", "J01")
    assert result["status"] == "found"
    assert result["solution"]["cut"] == 10 and result["solution"]["delivery"] == 31
    assert result["solution"]["points"] == 14
    assert all(t["delivery"] > 31 for t in result["trials"][:-1])


@pytest.mark.parametrize(
    "args", [{"seed": -1}, {"seed": True}, {"mode": "fake"}, {"tick": 126}, {"edits": [{}] * 9}]
)
def test_invalid_input(args):
    params = {
        "action": "ask",
        "request": "status",
        "seed": 1000,
        "mode": "clear",
        "policy": "nearest",
        "edits": [],
        "tick": 0,
    }
    with pytest.raises(ValueError):
        api({**params, **args})
