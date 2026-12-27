"""Replayable episodes, incident branching and a second check on recorded paths."""

from dataclasses import asdict, replace

from .dispatch import HORIZON, POLICIES, dispatch
from .traffic import advance, plan_moves
from .world import BAYS, DOCKS, FLOOR, GATES, SHELVES, Incident, Shift, State, scenario


def snapshot(s, events, decision):
    return {
        "tick": s.tick,
        "robots": [
            {
                "name": r.name,
                "pos": r.pos,
                "goal": r.goal,
                "job": r.job.name if r.job else None,
                "loaded": r.loaded,
                "pause": max(0, r.resume - s.tick),
            }
            for r in s.robots
        ],
        "closed": [g for g, p in GATES.items() if s.gates.get(p, 0) > s.tick],
        "events": events,
        "decision": decision,
        "done": dict(s.delivered),
        "moves": s.moves,
    }


def metrics(s, shift):
    timely = [j for j in shift.jobs if s.delivered.get(j.name, float("inf")) <= j.due]
    return {
        "delivered": len(s.delivered),
        "orders": len(shift.jobs),
        "on_time": len(timely),
        "points": sum(j.value for j in timely),
        "available": sum(j.value for j in shift.jobs),
        "moves": s.moves,
        "changes": s.changes,
        "decisions": 0,
    }


def run(shift: Shift, policy="rollout", trace=True, *, motion=plan_moves, until=None):
    """Stop logging at 'until' without shortening the dispatcher's horizon."""
    end = shift.limit if until is None else until
    if type(end) is not int or not 0 <= end <= shift.limit:
        raise ValueError("Invalid observation horizon")
    if policy not in POLICIES:
        raise ValueError("Unknown policy")
    s = State()
    history = []
    events = []
    decisions = 0
    while s.tick <= end:
        t = s.tick
        decision = None
        if t < shift.limit:
            refresh = t in s.delivered.values()
            for name, p in GATES.items():
                if s.gates.get(p) == t:
                    events.append(f"{name} reopened")
                    refresh = True
            for r in s.robots:
                if r.resume == t and t > 0:
                    events.append(f"{r.name} resumed")
                    refresh = True
            for j in shift.jobs:
                if j.release == t:
                    s.pending[j.name] = j
                    events.append(f"{j.name} released")
                    refresh = True
            for inc in shift.incidents:
                if inc.at != t:
                    continue
                until = t + inc.duration
                if inc.kind == "close":
                    p = GATES[inc.target]
                    s.gates[p] = max(until, s.gates.get(p, 0))
                    events.append(f"{inc.target} closed for {inc.duration} ticks")
                else:
                    r = next(r for r in s.robots if r.name == inc.target)
                    r.resume = max(until, r.resume)
                    events.append(f"{inc.target} paused for {inc.duration} ticks")
                refresh = True
            if refresh and s.pending:
                decision = dispatch(s, policy, min(HORIZON, shift.limit - t))
                decisions += 1
        if trace:
            history.append(snapshot(s, events, decision))
        if t == end:
            break
        events = advance(s, motion)
    stats = metrics(s, shift)
    stats["decisions"] = decisions
    result = {"seed": shift.seed, "policy": policy, "summary": stats, "limit": end}
    if trace:
        result.update(
            frames=history,
            jobs=[asdict(j) for j in shift.jobs],
            incidents=[asdict(i) for i in shift.incidents],
            layout={"shelves": sorted(SHELVES), "bays": BAYS, "docks": DOCKS, "gates": GATES},
        )
    return result


def manifest(seed=1000, mode="mixed", edits=()):
    shift = scenario(seed, mode)
    if len(edits) > 8:
        raise ValueError("At most eight injected incidents per shift")
    extra = tuple(Incident(**data) for data in edits)
    if any(i.at >= shift.limit for i in extra):
        raise ValueError("Choose a tick before the shift ends")
    return replace(shift, incidents=shift.incidents + extra)


def audit(trace):
    """Check saved frames independently, including JSON-roundtripped lists."""
    frames = trace["frames"]
    if len(frames) != trace["limit"] + 1:
        raise ValueError("Incomplete replay")
    jobs = {j["name"]: j for j in trace["jobs"]}
    drops = {}
    moves = 0
    for tick, frame in enumerate(frames):
        robots = frame["robots"]
        active = {}
        for event in trace["incidents"]:
            remaining = event["at"] + event["duration"] - tick
            if event["at"] <= tick and remaining > 0:
                key = event["target"]
                active[key] = max(remaining, active.get(key, 0))
        if set(frame["closed"]) != set(GATES).intersection(active) or any(
            r["pause"] != active.get(r["name"], 0) for r in robots
        ):
            raise ValueError("Incident state mismatch")
        positions = [tuple(r["pos"]) for r in robots]
        assigned = [r["job"] for r in robots if r["job"]]
        if frame["tick"] != tick or [r["name"] for r in robots] != ["R1", "R2", "R3"]:
            raise ValueError("Invalid tick or robot list")
        if len(set(positions)) != 3 or not set(positions) <= FLOOR:
            raise ValueError("Vertex conflict or invalid cell")
        if len(set(assigned)) != len(assigned) or any(
            j not in jobs or j in frame["done"] or jobs[j]["release"] > tick for j in assigned
        ):
            raise ValueError("Invalid assignment")
        if tick == 0:
            if tuple(positions) != BAYS or frame["done"] or any(r["loaded"] for r in robots):
                raise ValueError("Bad initial state")
            continue
        previous = frames[tick - 1]
        edges = set()
        for a, b in zip(previous["robots"], robots):
            src, dst = tuple(a["pos"]), tuple(b["pos"])
            if sum(abs(x - y) for x, y in zip(src, dst)) > 1 or (dst, src) in edges:
                raise ValueError("Jump or edge swap")
            if src != dst and (a["pause"] or dst in {GATES[g] for g in previous["closed"]}):
                raise ValueError("Movement restriction")
            moves += src != dst
            edges.add((src, dst))
            name = a["job"]
            loaded = a["loaded"]
            if name and not a["pause"]:
                if loaded and dst == tuple(jobs[name]["drop"]):
                    drops[name] = tick
                    loaded = False
                elif not loaded and dst == tuple(jobs[name]["pickup"]):
                    loaded = True
            if loaded != b["loaded"] or (loaded and name != b["job"]):
                raise ValueError("Cargo continuity")
        if drops != frame["done"]:
            raise ValueError("Invalid delivery ledger")
        if moves != frame["moves"]:
            raise ValueError("Invalid movement count")
    timely = [jobs[name] for name, t in drops.items() if t <= jobs[name]["due"]]
    stats = trace["summary"]
    if (
        len(timely) != stats["on_time"]
        or sum(j["value"] for j in timely) != stats["points"]
        or len(drops) != stats["delivered"]
        or moves != stats["moves"]
        or len(jobs) != stats["orders"]
        or sum(j["value"] for j in jobs.values()) != stats["available"]
    ):
        raise ValueError("Incorrect shift summary")
    return len(frames) - 1
