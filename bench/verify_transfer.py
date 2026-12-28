"""Independent NumPy cross-check on the two CSV streams. No JavaScript engine calls."""

import csv
import json
import math
from collections import defaultdict
from itertools import combinations
from pathlib import Path

import numpy as np

ROOT = Path("results/transfer")


def load(path):
    tracks = defaultdict(list)
    with path.open(encoding="utf8") as f:
        for row in csv.DictReader(f):
            tracks[row["robot_id"]].append((float(row["time"]), float(row["x"]), float(row["y"])))
    return {name: np.asarray(sorted(rows)) for name, rows in tracks.items()}


def window(tracks, start):
    valid = {}
    for key, values in tracks.items():
        time = values[:, 0]
        i = time.searchsorted(start, side="right") - 1
        j = time.searchsorted(start + 5)
        if i >= 0 and j < len(time) and np.max(np.diff(time[i : j + 1])) <= 0.200000001:
            valid[key] = values[i : j + 1]
    return valid


def minimum(a, b, start, delta, trim=0):
    # Interpolate on a merged grid. Use triangle altitude if the perpendicular
    # intersects the segment and the nearer endpoint otherwise.
    ta, tb = a[:, 0] + delta / 2, b[:, 0] - delta / 2
    t = np.union1d(ta, tb)
    left, right = start + 0.025 + trim, start + 4.975 - trim
    t = np.r_[left, t[(t > left) & (t < right)], right]
    x, y = (np.interp(t, ta, a[:, k]) - np.interp(t, tb, b[:, k]) for k in (1, 2))
    dx, dy = np.diff(x), np.diff(y)
    interior = ((x[:-1] * dx + y[:-1] * dy) < 0) & ((x[1:] * dx + y[1:] * dy) > 0)
    end = np.min(np.hypot(x, y))
    if not np.any(interior):
        return float(end)
    area = np.abs(x[:-1] * dy - y[:-1] * dx)
    return float(min(end, np.min(area[interior] / np.hypot(dx[interior], dy[interior]))))


def width(lo, hi):
    # Measure the set of thresholds in [0.20, 0.50] on which decisions differ.
    return max(0.0, min(hi, 0.5) - max(lo, 0.2))


def verify(game, entries):
    a, b = [load(Path(f".local/ssl-{game}-{source}.csv")) for source in ("ER-FORCE", "TIGERs")]
    lookup = {(float(r["start"]), r["a"], r["b"]): r for r in entries}
    if len(lookup) != len(entries):
        raise ValueError("Repeated pair windows")
    largest, checks, nonzero, separated, mass, lower_mass = 0.0, 0, 0, 0, 0.0, 0.0
    compared = 0
    for start in (10.5 + 5 * i for i in range(36)):
        aw, bw = window(a, start), window(b, start)
        for left, right in combinations(sorted(aw), 2):
            row = lookup.pop((start, left, right))
            other = left in bw and right in bw
            if bool(row["secondary_m"]) != other:
                raise ValueError("Coverage mismatch")
            for w, column, label in ((aw, "primary_m", "a"), (bw, "secondary_m", "b")):
                if not row[column]:
                    continue
                lo, hi = (float(row[key + label]) for key in ("low_", "high_"))
                for delta in (-0.05, -0.025, 0, 0.025, 0.05):
                    d = minimum(w[left], w[right], start, delta)
                    if not math.isfinite(d) or not lo - 1e-8 <= d <= hi + 1e-8:
                        raise ValueError("Out-of-bound probe")
                    checks += 1
                    if delta == 0:
                        largest = max(largest, abs(d - float(row[column])))
            if not other:
                continue
            compared += 1
            nominal = width(*sorted([float(row["primary_m"]), float(row["secondary_m"])]))
            robust = width(
                min(float(row["high_a"]), float(row["high_b"])),
                max(float(row["low_a"]), float(row["low_b"])),
            )
            if robust > nominal + 1e-8:
                raise ValueError("Inconsistent bounds")
            nonzero += nominal > 0
            separated += robust > 0
            mass += nominal
            lower_mass += robust
    if lookup or largest > 1e-8:
        raise ValueError("Unexpected primary windows or minima")
    return {
        "game": game,
        "compared": compared,
        "offset_checks": checks,
        "max_nominal_delta_m": largest,
        "nominal_windows_with_positive_width": nonzero,
        "nominal_width_sum_m": mass,
        "windows_with_separated_bounds": separated,
        "guaranteed_width_sum_m": lower_mass,
    }


if __name__ == "__main__":
    with (ROOT / "cases.csv").open(encoding="utf8") as f:
        rows = list(csv.DictReader(f))
    result = [verify(game, [x for x in rows if int(x["game"]) == game]) for game in (1, 2, 3)]
    text = json.dumps(result, indent=2) + "\n"
    (ROOT / "verification.json").write_text(text, encoding="utf8", newline="\n")
    print(text)
