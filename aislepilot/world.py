"""Domain model. Only the environment sees the entire shift manifest."""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass, field
from functools import lru_cache
from random import Random

Cell = tuple[int, int]
WIDTH, HEIGHT = 17, 11
SHELVES = frozenset((x, y) for x in (2, 3, 5, 6, 9, 10, 12, 13) for y in (2, 3, 4, 6, 7, 8))
FLOOR = frozenset((x, y) for x in range(1, 16) for y in range(1, 10)) - SHELVES
BAYS = ((1, 1), (1, 5), (1, 9))
DOCKS = ((15, 1), (15, 5), (15, 9))
GATES = {"G1": (3, 5), "G2": (9, 5), "G3": (12, 5)}
PICKS = tuple((x, y) for x in (1, 4, 7, 8, 11, 14) for y in (2, 4, 6, 8))
NEIGHBORS = {
    p: tuple(
        q
        for q in ((p[0] + 1, p[1]), (p[0], p[1] + 1), (p[0] - 1, p[1]), (p[0], p[1] - 1))
        if q in FLOOR
    )
    for p in FLOOR
}
INF = 999


@lru_cache(maxsize=2048)
def distances(target: Cell, closed: frozenset[Cell]) -> dict[Cell, int]:
    """Reverse BFS. A gate prohibits entry, but a current occupant may leave."""
    queue = deque([target])
    cost = {target: 0}
    while queue:
        p = queue.popleft()
        if p in closed:
            continue
        for q in NEIGHBORS[p]:
            if q not in cost:
                cost[q] = cost[p] + 1
                queue.append(q)
    return cost


@dataclass(frozen=True, slots=True)
class Job:
    name: str
    pickup: Cell
    drop: Cell
    release: int
    due: int
    value: int


@dataclass(frozen=True, slots=True)
class Incident:
    at: int
    kind: str
    target: str
    duration: int

    def __post_init__(self):
        valid = {"pause": {"R1", "R2", "R3"}, "close": set(GATES)}
        if self.kind not in valid or self.target not in valid[self.kind]:
            raise ValueError("Expected pause R1–R3 or close G1–G3")
        if (
            type(self.at) is not int
            or self.at < 0
            or type(self.duration) is not int
            or not 1 <= self.duration <= 40
        ):
            raise ValueError("Invalid tick or duration (1–40)")


@dataclass(frozen=True)
class Shift:
    seed: int
    jobs: tuple[Job, ...]
    incidents: tuple[Incident, ...]
    limit: int = 125


@dataclass(slots=True)
class Robot:
    name: str
    pos: Cell
    job: Job | None = None
    loaded: bool = False
    resume: int = 0
    waits: int = 0

    @property
    def goal(self):
        if self.job:
            return self.job.drop if self.loaded else self.job.pickup
        return self.pos


@dataclass
class State:
    tick: int = 0
    robots: list[Robot] = field(
        default_factory=lambda: [Robot(f"R{i}", p) for i, p in enumerate(BAYS, 1)]
    )
    pending: dict[str, Job] = field(default_factory=dict)
    delivered: dict[str, int] = field(default_factory=dict)
    gates: dict[Cell, int] = field(default_factory=dict)
    moves: int = 0
    changes: int = 0

    @property
    def blocked(self):
        return frozenset(p for p, end in self.gates.items() if end > self.tick) | frozenset(
            r.pos for r in self.robots if r.resume > self.tick
        )

    def fork(self):
        # Jobs and coordinates are immutable. Copies share no mutable world data.
        return State(
            self.tick,
            [Robot(r.name, r.pos, r.job, r.loaded, r.resume, r.waits) for r in self.robots],
            self.pending.copy(),
            self.delivered.copy(),
            self.gates.copy(),
            self.moves,
            self.changes,
        )


def scenario(seed: int, mode: str = "mixed") -> Shift:
    """Create the same order stream in every incident stratum for a given seed."""
    if type(seed) is not int or not 0 <= seed <= 999999:
        raise ValueError("Seed must be an integer between 0 and 999999")
    if mode not in ("clear", "closure", "outage", "mixed"):
        raise ValueError("Unknown shift type")
    rng = Random(seed)
    jobs = []
    for i, t in enumerate((0, 0, 0, 0, 5, 9, 14, 20, 24, 29, 35, 39, 43, 49, 55, 61, 66, 72), 1):
        pickup = rng.choice(PICKS)
        drop = rng.choice(DOCKS)
        value = rng.choices([1, 3], weights=[7, 3])[0]
        due = t + distances(drop, frozenset())[pickup] + rng.randint(13, 27)
        jobs.append(Job(f"J{i:02d}", pickup, drop, t, due, value))
    closures = (
        Incident(12, "close", rng.choice(list(GATES)), 25),
        Incident(54, "close", rng.choice(list(GATES)), 22),
    )
    outages = (
        Incident(23, "pause", rng.choice(["R1", "R2", "R3"]), 15),
        Incident(64, "pause", rng.choice(["R1", "R2", "R3"]), 12),
    )
    incidents = {"clear": (), "closure": closures, "outage": outages, "mixed": closures + outages}[
        mode
    ]
    return Shift(seed, tuple(jobs), incidents)
