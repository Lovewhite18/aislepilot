"""One synchronous tick with priority-ordered, backtracking joint moves."""

from .world import FLOOR, INF, NEIGHBORS, Cell, State, distances


class MotionError(RuntimeError):
    """Rejected joint action, before positions or order state have changed."""


def choices(s: State):
    closed = s.blocked

    def priority(r):
        # Stalled robots hold their vertex. Waiting gradually raises priority.
        return (
            r.resume <= s.tick,
            r.job is None,
            -r.waits,
            not r.loaded,
            (int(r.name[1:]) + s.tick) % 3,
        )

    order = sorted(s.robots, key=priority)
    options = {}
    ranks = {}
    for r in order:
        here = r.pos
        possible = [here]
        if r.resume <= s.tick:
            possible.extend(p for p in NEIGHBORS[here] if p not in closed)
        costs = distances(r.goal, closed)
        ranks[r.name] = {p: (costs.get(p, INF), p != here) for p in possible}
        options[r.name] = sorted(possible, key=ranks[r.name].__getitem__)
    return order, options, ranks


def joint_move(order, options) -> dict[str, Cell]:
    chosen = {}
    edges = set()

    def search(i):
        if i == len(order):
            return True
        r = order[i]
        for p in options[r.name]:
            if p in chosen.values() or (p, r.pos) in edges:
                continue
            chosen[r.name] = p
            edges.add((r.pos, p))
            if search(i + 1):
                return True
            edges.remove((r.pos, p))
            del chosen[r.name]
        return False

    if not search(0):
        raise MotionError("No legal joint move")
    return chosen


def plan_moves(s: State) -> dict[str, Cell]:
    order, options, _ = choices(s)
    return joint_move(order, options)


def validate(s: State, action: dict[str, Cell]):
    if set(action) != {r.name for r in s.robots}:
        raise MotionError("Missing or unknown robot")
    if len(set(action.values())) != len(action):
        raise MotionError("Vertex conflict")
    closed = s.blocked
    edges = set()
    for r in s.robots:
        p = action[r.name]
        if p not in FLOOR or (p != r.pos and p not in NEIGHBORS[r.pos]):
            raise MotionError("Invalid step")
        if p != r.pos and (p in closed or r.resume > s.tick):
            raise MotionError("Closed gate or paused robot")
        if (p, r.pos) in edges:
            raise MotionError("Head-on swap")
        edges.add((r.pos, p))


def advance(s: State, motion=plan_moves):
    action = motion(s)
    validate(s, action)
    events = []
    for r in s.robots:
        if r.pos != action[r.name]:
            s.moves += 1
            r.waits = 0
        elif r.job:
            r.waits += 1
        r.pos = action[r.name]
        if not r.job or r.resume > s.tick or r.pos != r.goal:
            continue
        name = r.job.name
        if r.loaded:
            s.delivered[name] = s.tick + 1
            del s.pending[name]
            events.append(f"{r.name} dropped {name}")
            r.job = None
            r.loaded = False
        else:
            r.loaded = True
            events.append(f"{r.name} picked {name}")
    s.tick += 1
    return events
