"""Exact counterfactual replay with unknown local routing tie breaks.

A world fixes one permutation of E,S,W,N per robot. The central dispatch policy
and its internal forecasts stay fixed. Only the executed motion uses firmware.
"""

import json
from dataclasses import dataclass, replace
from itertools import combinations, permutations, product

from .simulation import audit, run
from .traffic import MotionError, choices, joint_move
from .world import Shift

DIR = {(1, 0): "E", (0, 1): "S", (-1, 0): "W", (0, -1): "N", (0, 0): "."}
NAMES = ("R1", "R2", "R3")
ORDERS = tuple("".join(p) for p in permutations("ESWN"))
WORLDS = tuple(product(ORDERS, repeat=3))
ALL = (1 << len(WORLDS)) - 1


# A bitset index for each possible pairwise controller test.
def _probe_masks():
    masks = {}
    for i, r in enumerate(NAMES):
        for a, b in combinations("ESWN", 2):
            mask = sum(1 << j for j, w in enumerate(WORLDS) if w[i].index(a) < w[i].index(b))
            masks[r, a, b] = mask
            masks[r, b, a] = ALL ^ mask
    return masks


MASK = _probe_masks()
PROBES = tuple((r, a, b) for r in NAMES for a, b in combinations("ESWN", 2))


def direction(r, p):
    return DIR[p[0] - r.pos[0], p[1] - r.pos[1]]


def first(mask):
    if not mask:
        raise ValueError("No matching firmware")
    return (mask & -mask).bit_length() - 1


def compatible_step(order, options, ranks, action):
    """Controllers selecting exactly this joint move, including forced detours.

    An earlier feasible alternative wins iff a suffix can be completed while
    fixing higher-priority robots. Suffix feasibility is independent of tie order.
    """
    match = ALL
    constrained = options.copy()
    for r in order:
        key = r.name
        here = action[key]
        if here not in options[key]:
            return 0
        for alt in options[key]:
            if alt == here or ranks[key][alt] > ranks[key][here]:
                continue
            constrained[key] = [alt]
            try:
                joint_move(order, constrained)
            except MotionError:
                continue
            if ranks[key][alt] < ranks[key][here]:
                return 0
            match &= MASK[key, direction(r, here), direction(r, alt)]
        constrained[key] = [here]
    # Legality of the action itself is checked independently by advance.
    return match


class Controller:
    """Execute a fixed controller or read back logged moves. Track matching worlds."""

    def __init__(self, index=0, *, frames=None, collect=True):
        if type(index) is not int or not 0 <= index < len(WORLDS):
            raise ValueError("Invalid controller index")
        self.rules = dict(zip(NAMES, WORLDS[index]))
        self.frames = frames
        self.collect = collect
        self.mask = ALL

    def compare(self, robot, a, b):
        """A synthetic bench test of two equally ranked directions."""
        return min((a, b), key=self.rules[robot].index)

    def __call__(self, s):
        order, options, ranks = choices(s)
        if self.frames is not None:
            action = {r["name"]: tuple(r["pos"]) for r in self.frames[s.tick + 1]["robots"]}
        else:
            for r in order:
                key = r.name
                options[key].sort(
                    key=lambda p: (ranks[key][p], self.rules[key].find(direction(r, p)))
                )
            action = joint_move(order, options)
        if self.collect:
            self.mask &= compatible_step(order, options, ranks, action)
            if not self.mask:
                raise ValueError(f"Log contradicts controller family at T{s.tick}")
        return action


def same(left, right):
    """Tolerate only the tuple-to-list normalization of JSON coordinates."""
    return left == right or json.dumps(left, sort_keys=True) == json.dumps(right, sort_keys=True)


def identify(shift: Shift, policy, observed):
    """Reconstruct constraints from the log, without a ground truth controller."""
    readback = Controller(frames=observed["frames"])
    verify_history(shift, policy, observed, readback)
    return readback.mask


def verify_history(shift, policy, observed, readback):
    audit(observed)
    regenerated = run(shift, policy, motion=readback, until=observed["limit"])
    # Normalise coordinates after JSON import. Reject inconsistent dispatch logs.
    for key in ("seed", "policy", "limit", "jobs", "incidents", "frames", "summary", "layout"):
        if not same(observed[key], regenerated[key]):
            raise ValueError(f"Replay mismatch in {key}")


def prevent(shift, occurrence=0):
    pauses = sorted((e.at, i) for i, e in enumerate(shift.incidents) if e.kind == "pause")
    if type(occurrence) is not int or not 0 <= occurrence < len(pauses):
        raise ValueError("Pause does not exist")
    _, i = pauses[occurrence]
    return replace(
        shift, incidents=shift.incidents[:i] + shift.incidents[i + 1 :]
    ), shift.incidents[i]


@dataclass(frozen=True)
class Block:
    mask: int
    controller: int
    delta: int


def partition(shift, policy, observed, occurrence=0):
    """One simulation per distinct counterfactual path, no sampling."""
    remaining = identify(shift, policy, observed)
    alternative, event = prevent(shift, occurrence)
    blocks = []
    while remaining:
        index = first(remaining)
        recorder = Controller(index)
        replay = run(alternative, policy, motion=recorder, until=observed["limit"])
        audit(replay)
        if not same(replay["frames"][: event.at], observed["frames"][: event.at]):
            raise RuntimeError("Intervention changed the factual prefix")
        group = remaining & recorder.mask
        if not group & (1 << index):
            raise RuntimeError("Representative missing from its own equivalence class")
        blocks.append(
            Block(group, index, replay["summary"]["points"] - observed["summary"]["points"])
        )
        remaining ^= group
    return blocks
