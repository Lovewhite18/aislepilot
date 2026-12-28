"""Paired local-model rollout. No remote inference or automated prompt search."""

import argparse
import hashlib
import json
import platform
import statistics
import subprocess
from collections import Counter
from pathlib import Path

from aislepilot.planner import (
    ANSWERS,
    SYSTEM,
    Evidence,
    add_runtime,
    compact,
    inference,
    label,
    options,
    run,
)

DEST = Path("results/planner")
MODES = ("fixed", "rule", "direct", "frozen", "loop")
WEIGHTS = "2fde00ce69dd4899c70d020845e2638353015bba0fdf161b3eb965f2bca4464e"


def reference(radius, initial, full):
    """Independent rubric on the complete numeric record, without model output."""
    peer = full["peer"]
    if peer is None:
        return "missing", ["peer"]
    if (peer["minimum"] <= radius) != (initial["minimum"] <= radius):
        x, y = full["trim"]
        same = (x["minimum"] <= radius) == (y["minimum"] <= radius)
        return ("edge" if same else "persistent"), ["peer", "trim"]
    stable = all(entry["upper"] <= radius or entry["lower"] > radius for entry in full["clock"])
    return ("stable" if stable else "escalate"), ["peer", "clock"]


def trial(model, tools, q):
    primary = tools.get("start", q)
    runs = {}
    for mode in MODES:
        initial = runs["frozen"]["turns"][0] if mode == "loop" else None
        runs[mode] = run(model, tools, q, mode, initial, primary)
    # The scorer alone opens all evidence after decisions are final.
    full = {tool: tools.get(tool, q) for tool in ("peer", "trim", "clock")}
    target, required = reference(q["radius"], primary, full)
    return {
        "query": q,
        "primary": primary,
        "full": full,
        "target": target,
        "required": required,
        "runs": runs,
    }


def metrics(rows, mode, guard=False):
    counts = Counter()
    costs = []
    for row in rows:
        result = row["runs"][mode]
        output = result["guarded" if guard else "answer"]
        turns = result["turns"]
        counts["calls"] += len(result["tools"])
        counts["model_requests"] += len(turns)
        counts["input_tokens"] += sum(t["input_tokens"] for t in turns)
        counts["output_tokens"] += sum(t["output_tokens"] for t in turns)
        costs.append(sum(result["tool_ms"]) + sum(t["latency_ms"] for t in turns))
        enough = set(row["required"]).issubset(result["tools"])
        counts["complete"] += enough
        counts["abstained"] += output == "abstain"
        counts["correct"] += output == row["target"]
        counts["grounded"] += enough and output == row["target"]
        counts["unsupported"] += output != "abstain" and not (enough and output == row["target"])
        if mode == "loop":
            counts["replans"] += (
                len(result["tools"]) == 2 and " ".join(result["tools"]) != turns[0]["output"]
            )
    return {**counts, "median_ms": round(statistics.median(costs), 2), "n": len(rows)}


def summary(rows):
    out = {}
    for group in ("main", "challenge"):
        batch = [r for r in rows if r["group"] == group]
        if not batch:
            continue
        scores = {m: metrics(batch, m) for m in MODES}
        scores["guard"] = metrics(batch, "loop", True)
        games = {}
        for game in sorted({r["game"] for r in batch}):
            sub = [r for r in batch if r["game"] == game]
            games[game] = {
                m: metrics(sub, m)["grounded"] for m in ("rule", "fixed", "frozen", "loop")
            }
        paired = Counter()
        for r in batch:
            a, b = [r["runs"][m]["supported"] for m in ("frozen", "loop")]
            paired[
                "both" if a and b else "loop_only" if b else "frozen_only" if a else "neither"
            ] += 1
        out[group] = {
            "n": len(batch),
            "labels": dict(Counter(r["target"] for r in batch)),
            "scores": scores,
            "grounded_by_game": games,
            "paired": dict(paired),
        }
    return out


def verify(rows):
    for row in rows:
        q, primary = row["query"], row["primary"]
        assert reference(q["radius"], primary, row["full"]) == (row["target"], row["required"])
        assert row["runs"]["loop"]["turns"][0] == row["runs"]["frozen"]["turns"][0]
        assert set(row["runs"]) == set(MODES)
        for mode, res in row["runs"].items():
            seen = res["observations"]
            assert res["answer"] in ANSWERS
            assert len(res["tool_ms"]) == len(seen)
            assert res["mode"] == mode and res["tools"] == list(seen) and len(seen) <= 2
            assert all(v == row["full"][k] for k, v in seen.items())
            supported = label(primary, seen) == res["answer"] != "abstain"
            assert supported == res["supported"]
            assert res["guarded"] == (res["answer"] if supported else "abstain")
            assert supported == (
                res["answer"] == row["target"] and set(row["required"]) <= set(seen)
            )
            turns = res["turns"]
            if mode in ("rule", "fixed"):
                assert not turns
                assert res["tools"] == (row["required"] if mode == "rule" else ["peer", "clock"])
                assert res["answer"] == label(primary, seen)
                continue
            if mode != "direct":
                assert len(turns) == (3 if mode == "loop" and seen else 2)
                assert turns[0]["output"] in options({})
                assert turns[0]["prompt"] == compact(primary, q["radius"], {})
                if turns[0]["output"] != "stop":
                    plan = turns[0]["output"].split()
                    if mode == "loop":
                        first = {plan[0]: seen[plan[0]]}
                        assert turns[1]["prompt"] == compact(
                            primary, q["radius"], first, turns[0]["output"]
                        )
                        assert turns[1]["output"] in options(first)
                        plan = plan[:1] + (
                            [turns[1]["output"]] if turns[1]["output"] != "stop" else []
                        )
                    assert res["tools"] == plan
                else:
                    assert not seen
            else:
                assert len(turns) == 1 and not seen
            previous = turns[0]["output"] if mode != "direct" else ""
            assert turns[-1]["prompt"] == compact(primary, q["radius"], seen, previous, True)
            assert turns[-1]["output"] == res["answer"]


def verify_manifest(rows, meta):
    assert meta["system"] == SYSTEM and meta["sha256"] == WEIGHTS
    assert meta["temperature"] == 0 and meta["seed"] == 42
    assert set(meta["games"]) == {str(i) for i in range(4, 10)}
    expected = []
    for key, sample in sorted(meta["games"].items()):
        assert [q["radius"] for q in sample["main"]] == [0.2, 0.2, 0.3, 0.3, 0.5, 0.5]
        assert len(sample["challenge"]) <= 2
        used = set()
        for group in ("main", "challenge"):
            for i, q in enumerate(sample[group], 1):
                pair = (q["start"], *sorted(q["ids"]))
                assert pair not in used and q["start"] in [10.5 + 5 * j for j in range(35)]
                used.add(pair)
                expected.append((f"G{key}-{group}-{i}", int(key), group, q))
    assert expected == [(r["id"], r["game"], r["group"], r["query"]) for r in rows]


def write(path, data):
    path.write_text(
        json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf8", newline="\n"
    )


def main():
    p = argparse.ArgumentParser()
    add_runtime(p)
    p.add_argument("--verify", action="store_true")
    p.add_argument("--out", type=Path, default=DEST)
    args = p.parse_args()
    args.out.mkdir(exist_ok=True, parents=True)
    log = args.out / "traces.jsonl"
    if args.verify:
        rows = [json.loads(line) for line in log.read_text(encoding="utf8").splitlines()]
        verify_manifest(rows, json.loads((args.out / "manifest.json").read_text(encoding="utf8")))
        verify(rows)
        assert json.loads(json.dumps(summary(rows))) == json.loads(
            (args.out / "summary.json").read_text()
        )
        assert len({r["game"] for r in rows}) == 6 and sum(r["group"] == "main" for r in rows) == 36
        print(
            "Verified paired decisions, evidence boundaries and aggregates for", len(rows), "tasks"
        )
        return
    if not args.weights or not args.server:
        p.error("Use --server and --weights to run the pinned benchmark")
    with Path(args.weights).open("rb") as f:
        if hashlib.file_digest(f, "sha256").hexdigest() != WEIGHTS:
            p.error("Benchmark requires pinned Qwen3-4B-Instruct-2507 Q4_K_M")
    version = subprocess.check_output(
        [args.server, "--version"], stderr=subprocess.STDOUT, text=True
    )
    metadata = {
        "model": "Qwen3-4B-Instruct-2507 Q4_K_M",
        "sha256": WEIGHTS,
        "runtime": version.strip(),
        "system": SYSTEM,
        "temperature": 0,
        "seed": 42,
        "threads": 6,
        "platform": platform.system(),
        "games": {},
    }
    rows = []
    with (
        inference(args.server, args.weights, args.port) as model,
        log.open("w", encoding="utf8", newline="\n") as out,
    ):
        for game in range(4, 10):
            files = [Path(".local") / f"ssl-{game}-{src}.csv" for src in ("ER-FORCE", "TIGERs")]
            with Evidence(*files) as tools:
                manifest = tools.get("sample", {})
                metadata["games"][game] = manifest
                write(args.out / "manifest.json", metadata)
                for group in ("main", "challenge"):
                    for i, q in enumerate(manifest[group], 1):
                        key = f"G{game}-{group}-{i}"
                        row = {"id": key, "group": group, "game": game, **trial(model, tools, q)}
                        verify([row])
                        out.write(json.dumps(row, separators=(",", ":")) + "\n")
                        out.flush()
                        rows.append(row)
                        print(
                            key,
                            row["target"],
                            [t["output"] for t in row["runs"]["loop"]["turns"]],
                            flush=True,
                        )
    write(args.out / "summary.json", summary(rows))


if __name__ == "__main__":
    main()
