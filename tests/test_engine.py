import json
from dataclasses import replace

import pytest

from aislepilot.dispatch import POLICIES, dispatch, forecast
from aislepilot.simulation import audit, manifest, run
from aislepilot.traffic import MotionError, validate
from aislepilot.world import GATES, Incident, State


@pytest.mark.parametrize("policy", POLICIES)
@pytest.mark.parametrize("mode", ["mixed", "clear", "outage", "closure"])
def test_replay(policy, mode):
    shift = manifest(17, mode)
    trace = run(shift, policy)
    assert audit(json.loads(json.dumps(trace))) == 125
    assert run(shift, policy, trace=False)["summary"] == trace["summary"]
    assert 0 < trace["summary"]["on_time"] <= trace["summary"]["delivered"] <= 18


def test_future_is_invisible():
    shift = manifest(32, "clear")
    altered = replace(
        shift,
        jobs=tuple(j if j.release < 29 else replace(j, value=15, due=100) for j in shift.jobs),
        incidents=(Incident(29, "close", "G2", 10),),
    )
    original = run(shift)["frames"]
    other = run(altered)["frames"]
    assert original[:29] == other[:29]
    assert original[29] != other[29]


def test_forecast_does_not_mutate_live_state():
    s = State()
    s.pending = {j.name: j for j in manifest(23).jobs if j.release == 0}
    before = s.fork()
    forecast(s, "weighted", 30)
    assert before == s
    info = dispatch(s, "rollout")
    win = next(x for x in info["candidates"] if x["policy"] == info["selected"])
    assert win["plan"] == tuple(r.job.name for r in s.robots)
    assert s.tick == 0 and s.delivered == {}


def test_crossings_and_vertices_rejected():
    s = State()
    s.robots[1].pos = (2, 1)
    with pytest.raises(MotionError, match="swap"):
        validate(s, {"R1": (2, 1), "R2": (1, 1), "R3": (1, 9)})
    with pytest.raises(MotionError, match="Vertex"):
        validate(s, {"R1": (2, 1), "R2": (2, 1), "R3": (1, 9)})


def test_gate_closes_on_occupant():
    s = State()
    s.robots[1].pos = GATES["G1"]
    s.gates[GATES["G1"]] = 6
    move = {"R1": (1, 1), "R2": (4, 5), "R3": (1, 9)}
    validate(s, move)
    s.robots[1].pos = (4, 5)
    with pytest.raises(MotionError, match="Closed"):
        validate(s, {**move, "R2": (3, 5)})


def test_overlapping_pauses_preserve_cargo():
    shift = manifest(
        1000,
        "clear",
        [
            {"at": 23, "kind": "pause", "target": "R1", "duration": 15},
            {"at": 25, "kind": "pause", "target": "R1", "duration": 2},
        ],
    )
    trace = run(shift)
    frames = trace["frames"]
    assert audit(trace) == 125
    assert frames[27]["robots"][0]["pause"] == 11
    assert len({f["robots"][0]["pos"] for f in frames[23:39]}) == 1


@pytest.mark.parametrize("corruption", ["points", "incident", "path", "ledger", "truncate"])
def test_audit_rejects_tampering(corruption):
    trace = run(manifest(23), "nearest")
    if corruption == "points":
        trace["summary"]["points"] += 1
    if corruption == "incident":
        trace["frames"][24]["robots"][0]["pause"] = 99
    if corruption == "path":
        trace["frames"][1]["robots"][0]["pos"] = (15, 8)
    if corruption == "ledger":
        trace["frames"][2]["done"] = {"J01": 2}
    if corruption == "truncate":
        trace["frames"].pop()
    with pytest.raises(ValueError):
        audit(trace)


def test_stranded_fleet_holds_position():
    shift = manifest(
        15,
        "clear",
        [{"at": 0, "kind": "pause", "target": r, "duration": 20} for r in ("R1", "R2", "R3")],
    )
    trace = run(shift)
    assert trace["frames"][20]["moves"] == 0
    assert trace["frames"][21]["moves"] > 0
    audit(trace)
