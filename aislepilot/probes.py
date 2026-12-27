"""Decision-directed calibration. Each test compares two equal-cost directions.

The selector never receives the hidden controller. It operates solely on
surviving bit sets and the counterfactual outcome partition.
"""

import math

from .twins import MASK, PROBES


def sign(x):
    return (x > 0) - (x < 0)


def outcomes(blocks):
    masks = [0, 0, 0]
    for b in blocks:
        masks[1 + sign(b.delta)] |= b.mask
    return tuple(masks)


def labels(mask, classes):
    return [i - 1 for i, c in enumerate(classes) if mask & c]


def branches(mask):
    for q in PROBES:
        left = mask & MASK[q]
        if left and left != mask:
            yield q, left, mask ^ left


def edges(counts):
    a, b, c = counts
    return a * b + b * c + a * c


def entropy_mass(counts):
    n = sum(counts)
    return n * math.log2(n) - sum(c * math.log2(c) for c in counts if c)


def choose(mask, classes, budget=2, method="targeted"):
    """Maximise the mass of certified leaves after up to two comparisons.

    Tie-break by immediate certified mass, then lowest expected remaining
    discordant pairs (EC²), then canonical query order. Integer arithmetic.
    """
    if method not in {"targeted", "balanced", "information", "ec2", "myopic"}:
        raise ValueError("Unknown strategy")
    if type(budget) is not int or budget not in (0, 1, 2):
        raise ValueError("Budget must be 0, 1 or 2")
    if not mask:
        raise ValueError("Inconsistent probe answers")
    if budget == 0 or len(labels(mask, classes)) == 1:
        return None, mask.bit_count() if len(labels(mask, classes)) == 1 else 0

    def certified(m):
        return m.bit_count() if len(labels(m, classes)) == 1 else 0

    def one_more(m):
        if certified(m):
            return m.bit_count()
        return max((certified(a) + certified(b) for _, a, b in branches(m)), default=0)

    ranked = []
    for q, left, right in branches(mask):
        children = (left, right)
        immediate = sum(certified(m) for m in children)
        sizes = [m.bit_count() for m in children]
        counts = [[(m & c).bit_count() for c in classes] for m in children]
        residual = sum(n * edges(h) for n, h in zip(sizes, counts))
        if method == "targeted":
            value = sum(one_more(m) for m in children) if budget == 2 else immediate
            key = (value, immediate, -residual)
        elif method == "myopic":
            key = (immediate, -residual)
        elif method == "balanced":
            key = (min(sizes),)
        elif method == "information":
            key = (-round(sum(entropy_mass(h) for h in counts), 10),)
        else:
            key = (-residual,)
        ranked.append((key, q))
    key, q = max(ranked, key=lambda pair: pair[0])
    return q, key[0] if method == "targeted" else None


def probe_tree(mask, classes, budget=2, method="targeted"):
    """Return an executable decision tree. Terminal labels are unanimous or unknown."""
    possible = labels(mask, classes)
    q, _ = choose(mask, classes, budget, method)
    result = {"worlds": mask.bit_count(), "signs": possible}
    if q is not None:
        r, a, b = q
        result["test"] = [r, a, b]
        result["answers"] = {
            d: probe_tree(mask & MASK[r, d, e], classes, budget - 1, method)
            for d, e in [(a, b), (b, a)]
        }
    return result


def certified_count(tree):
    if "test" not in tree:
        return tree["worlds"] if len(tree["signs"]) == 1 else 0
    return sum(certified_count(t) for t in tree["answers"].values())
