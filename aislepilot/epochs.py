"""Exact intervention audit across a recorded controller update.

A log fixes the update time, but neither the old nor the new routing profile.
Factor the joint space by first-epoch path, then by second-epoch path
conditional on that prefix. Never construct a 13,824 by 13,824 table.
"""

from dataclasses import dataclass

from .probes import sign
from .simulation import audit, run
from .twins import Controller, first, prevent, same, verify_history


class Versions:
    def __init__(self, at, old, new):
        self.at = at
        self.old = old
        self.new = new

    def __call__(self, s):
        return (self.old if s.tick < self.at else self.new)(s)


@dataclass(frozen=True)
class Rectangle:
    old: int
    new: int
    delta: int

    @property
    def size(self):
        return self.old.bit_count() * self.new.bit_count()


def split_paths(shift, policy, observed, at):
    end = observed["limit"]
    if type(at) is not int or not 0 < at < end:
        raise ValueError("Update must fall within the observed transitions")
    readback = Versions(
        at, Controller(frames=observed["frames"]), Controller(frames=observed["frames"])
    )
    verify_history(shift, policy, observed, readback)
    pending = readback.old.mask
    alternative, event = prevent(shift)
    paths = []
    while pending:
        i = first(pending)
        suffix = readback.new.mask
        prefix = None
        while suffix:
            j = first(suffix)
            twin = Versions(at, Controller(i), Controller(j))
            replay = run(alternative, policy, motion=twin, until=end)
            audit(replay)
            if not same(replay["frames"][: event.at], observed["frames"][: event.at]):
                raise RuntimeError("Intervention changed history before its start")
            group = pending & twin.old.mask
            if prefix is not None and group != prefix:
                raise RuntimeError("A later controller changed an earlier decision")
            prefix = group
            matched = suffix & twin.new.mask
            if not prefix & (1 << i) or not matched & (1 << j):
                raise RuntimeError("Missing representative")
            paths.append(
                Rectangle(
                    prefix, matched, replay["summary"]["points"] - observed["summary"]["points"]
                )
            )
            suffix ^= matched
        pending ^= prefix
    if sum(p.size for p in paths) != readback.old.mask.bit_count() * readback.new.mask.bit_count():
        raise RuntimeError("Incomplete epoch partition")
    return paths


def epoch_report(paths):
    def describe(p):
        return {"before": first(p.old), "after": first(p.new), "delta": p.delta}

    return {
        "pairs": sum(p.size for p in paths),
        "paths": len(paths),
        "signs": sorted({sign(p.delta) for p in paths}),
        "low": describe(min(paths, key=lambda p: p.delta)),
        "high": describe(max(paths, key=lambda p: p.delta)),
    }
