"""Optional independent geometry check using the pinned CSVs and NumPy."""

import argparse
import hashlib
import json
import math
from pathlib import Path

from .planner import DEST, write
from .verify_transfer import load, minimum, window


def check(folder):
    manifest = json.loads((folder / "manifest.json").read_text(encoding="utf8"))
    records = [json.loads(r) for r in (folder / "traces.jsonl").read_text().splitlines()]
    results = []
    for game, meta in manifest["games"].items():
        tracks = []
        for source, entry in zip(("ER-FORCE", "TIGERs"), meta["files"], strict=True):
            path = Path(f".local/ssl-{game}-{source}.csv")
            with path.open("rb") as f:
                if hashlib.file_digest(f, "sha256").hexdigest() != entry["sha256"]:
                    raise ValueError(f"CSV hash mismatch for {path}")
            tracks.append(load(path))
        errors = []
        probes = 0
        cases = [r for r in records if str(r["game"]) == game]
        for row in cases:
            q, full = row["query"], row["full"]
            t = q["start"]
            for i, source in enumerate(tracks):
                covered = window(source, t)
                a, b = (covered[k] for k in q["ids"])
                nominal = row["primary"] if i == 0 else full["peer"]
                for trim, obs in [(0, nominal), (0.05, full["trim"][i])]:
                    d = minimum(a, b, t, 0, trim)
                    if (d <= q["radius"]) != (obs["side"] == "IN"):
                        raise ValueError("Side mismatch on " + row["id"])
                    errors.append(abs(d - obs["minimum"]))
                clock = full["clock"][i]
                for delta, value in clock["probes"]:
                    d = minimum(a, b, t, delta)
                    if not clock["lower"] - 1e-8 <= d <= clock["upper"] + 1e-8:
                        raise ValueError("Probe outside clock bounds on " + row["id"])
                    probes += 1
                    errors.append(abs(d - value))
        if not all(math.isfinite(e) and e <= 1e-8 for e in errors):
            raise ValueError("Geometry mismatch on game " + game)
        results.append(
            {
                "game": int(game),
                "tasks": len(cases),
                "clock_probes": probes,
                "nominal_and_trim": len(errors) - probes,
                "max_delta_m": max(errors),
            }
        )
    return results


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, default=DEST)
    folder = parser.parse_args().out
    result = check(folder)
    write(folder / "verification.json", result)
    print(json.dumps(result, indent=2))
