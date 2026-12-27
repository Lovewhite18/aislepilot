"""Online dispatch. Policies receive the current state, never the Shift."""

from itertools import permutations

from .traffic import advance
from .world import INF, State, distances

BASES = ("nearest", "deadline", "weighted")
POLICIES = (*BASES, "rollout")
HORIZON = 30


def assign(s: State, policy: str):
    """Bind free robots. Only uncollected orders are eligible for reassignment."""
    if policy not in BASES:
        raise ValueError("Unknown base policy")
    taken = {r.job.name for r in s.robots if r.loaded}
    pool = [j for j in s.pending.values() if j.name not in taken]
    free = [r for r in s.robots if not r.loaded and r.resume <= s.tick]
    old = {r.name: r.job for r in s.robots}
    for r in s.robots:
        if not r.loaded:
            r.job = None
    blocked = s.blocked
    approach = {r.name: distances(r.pos, blocked - {r.pos}) for r in free}

    def cost(r, j):
        return approach[r.name].get(j.pickup, INF)

    if policy == "nearest":
        while pool and free:
            r, j = min(
                ((r, j) for r in free for j in pool),
                key=lambda pair: (cost(*pair), pair[1].due, pair[0].name),
            )
            r.job = j
            free.remove(r)
            pool.remove(j)
    elif policy == "deadline":
        for j in sorted(pool, key=lambda j: (j.due, -j.value)):
            if not free:
                break
            r = min(free, key=lambda r: cost(r, j))
            r.job = j
            free.remove(r)
    elif free and pool:
        # Small rectangular assignment. Top k per robot suffice for k robots:
        # at most k-1 better jobs can be taken by the others.
        k = len(free)

        def utility(r, j):
            pickup = max(1, cost(r, j))
            trip = pickup + distances(j.drop, blocked).get(j.pickup, INF)
            slack = j.due - s.tick - trip
            reward = 28 * j.value + max(0, 12 - slack) if slack >= 0 else 0
            return (
                reward
                - 1.3 * trip
                - 0.35 * pickup
                + min(15, (s.tick - j.release) * 0.35)
                + (3 if j == old[r.name] else 0)
            )

        score = {(r.name, j.name): utility(r, j) for r in free for j in pool}
        shortlist = set()
        for r in free:
            shortlist.update(sorted(pool, key=lambda j: -score[r.name, j.name])[:k])
        choices = sorted(shortlist, key=lambda j: j.name) + [None] * max(0, k - len(pool))
        best = max(
            permutations(choices, k),
            key=lambda batch: sum(score[r.name, j.name] for r, j in zip(free, batch) if j),
        )
        for r, j in zip(free, best):
            r.job = j
    return sum(old[r.name] is not None and old[r.name] != r.job for r in s.robots)


def forecast(observation: State, policy: str, horizon: int):
    """Simulate known work, including visible timers, without future arrivals."""
    sim = observation.fork()
    start = sim.tick
    changes = assign(sim, policy)
    mapping = tuple(r.job.name if r.job else None for r in sim.robots)
    initial = sim.fork()
    for _ in range(horizon):
        if not sim.pending:
            break
        advance(sim)
        if (
            sim.tick in sim.delivered.values()
            or any(r.resume == sim.tick for r in sim.robots)
            or sim.tick in sim.gates.values()
        ):
            assign(sim, policy)
    jobs = observation.pending.values()
    delivered = [j for j in jobs if j.name in sim.delivered]
    points = sum(j.value for j in delivered if sim.delivered[j.name] <= j.due)
    flow = sum(sim.delivered[j.name] - start for j in delivered) + horizon * len(sim.pending)
    # Completion and flow time break ties in projected priority points.
    rank = (points, len(delivered), -flow, -changes, -(sim.moves - observation.moves))
    return (
        rank,
        initial,
        {
            "policy": policy,
            "plan": mapping,
            "points": points,
            "drops": len(delivered),
            "flow": flow,
            "changes": changes,
            "moves": sim.moves - observation.moves,
        },
    )


def dispatch(s: State, policy: str, horizon: int = HORIZON):
    if policy not in POLICIES:
        raise ValueError("Unknown dispatch policy")
    if policy != "rollout":
        s.changes += assign(s, policy)
        return {"selected": policy, "candidates": []}
    # Use only the first assignment from the winning forecast. Reconsider on events.
    trials = [forecast(s, base, horizon) for base in BASES]
    _, winner, info = max(trials, key=lambda item: item[0])
    for r, choice in zip(s.robots, winner.robots):
        r.job = choice.job
    s.changes += info["changes"]
    return {
        "selected": info["policy"],
        "horizon": horizon,
        "candidates": [entry for _, _, entry in trials],
    }
