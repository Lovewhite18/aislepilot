import json
from itertools import combinations

import pytest

from aislepilot.epochs import split_paths
from aislepilot.evidence import demonstrate, example, investigate
from aislepilot.probes import certified_count, labels, outcomes, probe_tree
from aislepilot.simulation import manifest, run
from aislepilot.twins import PROBES, WORLDS, Controller, identify, partition, prevent
from bench.exhaustive import direct
from bench.twins import read_controller


def indices(mask):
    while mask:
        x = mask & -mask
        yield x.bit_length() - 1
        mask ^= x


@pytest.mark.parametrize("policy", ["weighted", "nearest", "deadline", "rollout"])
def test_nominal_controller_preserves_original_simulator(policy):
    shift = manifest(1000)
    baseline = run(shift, policy)
    partial = run(shift, policy, until=60, motion=Controller(0))
    assert partial["frames"] == baseline["frames"][:61]
    assert identify(shift, policy, partial) & 1


def test_extreme_witnesses_and_json_import():
    log = json.loads(json.dumps(example()))
    report = investigate(log)
    assert report["matching"] == 60
    assert report["paths"] == 9
    assert report["sign_counts"] == {"loss": 12, "flat": 0, "gain": 48}
    assert report["first_split"] == 31
    for w in report["witnesses"]:
        shift = manifest(8)
        actual = run(shift, "weighted", until=60, motion=direct(w["id"]))
        changed = run(prevent(shift)[0], "weighted", until=60, motion=direct(w["id"]))
        assert json.loads(json.dumps(actual)) == log
        assert changed["summary"]["points"] == w["points"]


def test_reject_inconsistent_dispatch_metadata():
    log = example()
    log["frames"][0]["decision"]["selected"] = "invalid"
    with pytest.raises(ValueError, match="Replay mismatch"):
        investigate(log)


def test_version_intersection_and_counterfactual_partition():
    shift = manifest(8)
    observed = example()
    compatible = identify(shift, "weighted", observed)
    later = identify(shift, "weighted", example(end=125))
    assert (later & compatible) == later
    blocks = partition(shift, "weighted", observed)
    assert sum(b.mask.bit_count() for b in blocks) == compatible.bit_count()
    for a, b in combinations(blocks, 2):
        assert not a.mask & b.mask
    for b in blocks:
        for i in indices(b.mask):
            replay = run(prevent(shift)[0], "weighted", until=60, motion=direct(i))
            assert replay["summary"]["points"] == 12 + b.delta


@pytest.mark.parametrize("seed", [8, 31, 20310, 20672])
def test_two_test_optimum_via_independent_enumeration(seed):
    shift = manifest(seed)
    blocks = partition(shift, "weighted", example(seed, 125 if seed == 31 else 60))
    classes = outcomes(blocks)
    mask = sum(classes)
    y = {i: k for k, m in enumerate(classes) for i in indices(m)}
    tests = []
    for name, a, b in PROBES:
        group = set()
        for i in y:
            order = WORLDS[i][int(name[1:]) - 1]
            if order.index(a) < order.index(b):
                group.add(i)
        tests.append(group)

    def optimum(group, budget):
        if len({y[i] for i in group}) <= 1:
            return len(group)
        if budget == 0:
            return 0
        return max(optimum(group & t, budget - 1) + optimum(group - t, budget - 1) for t in tests)

    for budget in range(3):
        tree = probe_tree(mask, classes, budget)
        assert certified_count(tree) == optimum(set(y), budget)
        outcomes_seen = 0
        for i, value in y.items():
            answer, used = read_controller(tree, Controller(i))
            assert used <= budget
            if answer is not None:
                outcomes_seen += 1
                assert answer == value - 1
        assert outcomes_seen == certified_count(tree)


def test_one_probe_and_abstention():
    resolved = demonstrate()
    assert resolved["responses"] == ["S"]
    assert resolved["calibration"]["answers"]["S"]["signs"] == [1]
    inconclusive = demonstrate(20672)
    leaf = inconclusive["calibration"]
    for a in inconclusive["responses"]:
        leaf = leaf["answers"][a]
    assert "test" not in leaf and len(leaf["signs"]) > 1


@pytest.mark.parametrize("at", [1, 20, 30, 59])
def test_epoch_rectangles_are_disjoint_and_cover_true_pair(at):
    shift = manifest(8)
    log = example()
    idx = 12391
    blocks = split_paths(shift, "weighted", log, at)
    assert [b.delta for b in blocks if b.old & (1 << idx) and b.new & (1 << idx)] == [3]
    for a, b in combinations(blocks, 2):
        assert not (a.old & b.old and a.new & b.new)


def test_fixed_controller_can_be_silently_wrong():
    log = example(20845, switch=30)
    static = partition(manifest(20845), "weighted", log)
    assert labels(sum(outcomes(static)), outcomes(static)) == [-1]
    paths = split_paths(manifest(20845), "weighted", log, 30)
    assert {p.delta for p in paths} == {-2, 1}
    actual = [p for p in paths if p.old & (1 << 624) and p.new & (1 << 12651)]
    assert len(actual) == 1 and actual[0].delta == 1


def test_family_mismatch_abstains():
    with pytest.raises(ValueError, match="contradicts controller family"):
        investigate(example(20000, switch=30))
