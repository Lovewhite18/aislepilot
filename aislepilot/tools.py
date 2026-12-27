"""Stateless tools shared by the web UI, CLI and MCP clients."""

from dataclasses import asdict, replace

from .dispatch import POLICIES
from .simulation import audit, manifest, run
from .world import Shift


def replay(shift, policy):
    trace = run(shift, policy)
    trace["checked_steps"] = audit(trace)
    return trace


def compare(shift):
    return {p: run(shift, p, trace=False)["summary"] for p in POLICIES}


def check_tick(shift, tick):
    if type(tick) is not int or not 0 <= tick <= shift.limit:
        raise ValueError("Tick outside shift")


def inspect(shift, policy, tick):
    check_tick(shift, tick)
    frame = replay(shift, policy)["frames"][tick]
    return {k: v for k, v in frame.items() if k != "decision"}


def explain(shift, policy, tick):
    check_tick(shift, tick)
    for frame in reversed(replay(shift, policy)["frames"][: tick + 1]):
        if frame["decision"]:
            return {"tick": frame["tick"], **frame["decision"]}
    return {"tick": None}


def diagnose(shift: Shift, policy: str, order: str):
    """Leave one incident out at a time. Interactions make effects non-additive."""
    job = next((j for j in shift.jobs if j.name == order), None)
    if job is None:
        raise ValueError("Order must be J01–J18")

    def outcome(trace):
        t = trace["frames"][-1]["done"].get(order)
        return {
            "delivery": t,
            "on_time": t is not None and t <= job.due,
            "points": trace["summary"]["points"],
        }

    base = replay(shift, policy)
    tests = []
    for i, event in enumerate(shift.incidents):
        alt = replace(shift, incidents=shift.incidents[:i] + shift.incidents[i + 1 :])
        trace = replay(alt, policy)
        if trace["frames"][: event.at] != base["frames"][: event.at]:
            raise RuntimeError("Inconsistent history before intervention")
        tests.append({"removed": asdict(event), **outcome(trace)})
    return {"order": order, "due": job.due, "observed": outcome(base), "alternatives": tests}


def recover(shift: Shift, policy: str, order: str, budget: int = 32):
    """Find a shorter single outage that rescues the order without losing shift points.

    Offline sensitivity analysis. Each replay is one trial. No monotonicity assumption.
    """
    if type(budget) is not int or not 1 <= budget <= 64:
        raise ValueError("Trial budget must be between 1 and 64")
    job = next((j for j in shift.jobs if j.name == order), None)
    if job is None:
        raise ValueError("Order must be J01–J18")
    base = replay(shift, policy)
    before = base["frames"][-1]["done"].get(order)
    trials = []
    report = {
        "order": order,
        "due": job.due,
        "observed": before,
        "points": base["summary"]["points"],
        "budget": budget,
        "trials": trials,
    }
    if before is not None and before <= job.due:
        return {**report, "status": "already_on_time"}
    # A pause that starts on or after the deadline cannot change the delivery by then.
    candidates = sorted(
        (cut, i)
        for i, inc in enumerate(shift.incidents)
        if inc.kind == "pause" and inc.at < job.due
        for cut in range(1, inc.duration + 1)
    )
    for cut, i in candidates:
        if len(trials) == budget:
            return {**report, "status": "budget_exhausted"}
        event = shift.incidents[i]
        new = event.duration - cut
        replacement = (replace(event, duration=new),) if new else ()
        alt = replace(shift, incidents=shift.incidents[:i] + replacement + shift.incidents[i + 1 :])
        trace = replay(alt, policy)
        if trace["frames"][: event.at] != base["frames"][: event.at]:
            raise RuntimeError("Inconsistent history before intervention")
        delivery = trace["frames"][-1]["done"].get(order)
        points = trace["summary"]["points"]
        trial = {
            "robot": event.target,
            "tick": event.at,
            "from": event.duration,
            "to": new,
            "cut": cut,
            "delivery": delivery,
            "points": points,
        }
        trials.append(trial)
        if delivery is not None and delivery <= job.due and points >= report["points"]:
            return {**report, "status": "found", "solution": trial}
    return {**report, "status": "no_single_pause_fix"}


def branch(seed, mode, policy, edits, event):
    base = replay(manifest(seed, mode, edits), policy)
    after = replay(manifest(seed, mode, [*edits, event]), policy)
    t = event["at"]
    if base["frames"][:t] != after["frames"][:t]:
        raise RuntimeError("Inconsistent history before intervention")
    delta = {
        k: after["summary"][k] - base["summary"][k]
        for k in ("points", "moves", "delivered", "on_time")
    }
    return {
        "event": event,
        "before": base["summary"],
        "after": after["summary"],
        "delta": delta,
        "common_prefix": t,
        "response": after["frames"][t]["decision"],
    }


def invoke(call, seed=1000, mode="mixed", policy="rollout", tick=12, edits=()):
    shift = manifest(seed, mode, edits)
    check_tick(shift, tick)
    tool = call["tool"]
    if tool == "inspect":
        return inspect(shift, policy, tick)
    if tool == "explain":
        return explain(shift, policy, tick)
    if tool == "compare":
        return compare(shift)
    if tool in {"pause", "close"}:
        event = {"at": tick, "kind": tool, "target": call["target"], "duration": call["duration"]}
        return branch(seed, mode, policy, edits, event)
    if tool == "diagnose":
        return diagnose(shift, policy, call["order"])
    if tool == "recover":
        return recover(shift, policy, call["order"])
    raise ValueError("Try ‘compare policies’, ‘why this plan?’ or ‘pause R1 for 10 ticks’.")
