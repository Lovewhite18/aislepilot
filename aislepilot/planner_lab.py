"""Local comparison desk. The operator selects the input files at startup."""

import argparse
import math
from pathlib import Path

from .planner import SYSTEM, Evidence, add_runtime, inference, label, run
from .server import serve


def investigate(model, tools, body):
    ids = body["ids"]
    if (
        not isinstance(ids, list)
        or len(ids) != 2
        or any(not isinstance(x, str) or not 0 < len(x) <= 64 for x in ids)
        or ids[0] == ids[1]
    ):
        raise ValueError("请选择两个不同的机器人编号。")
    for key, lo, hi in (("start", -1e10, 1e10), ("radius", 0.001, 10000)):
        x = body[key]
        if type(x) not in (int, float) or not math.isfinite(x) or not lo <= x <= hi:
            raise ValueError("Invalid " + key)
    q = {k: body[k] for k in ("ids", "radius", "start")}
    primary = tools.get("start", q)
    loop = run(model, tools, q, primary=primary)
    runs = {"loop": loop}
    if body.get("compare") is True:
        runs["frozen"] = run(model, tools, q, "frozen", loop["turns"][0], primary)
        for mode in ("fixed", "rule", "direct"):
            runs[mode] = run(model, tools, q, mode, primary=primary)
    return {
        "query": q,
        "primary": primary,
        "runs": runs,
        "system": SYSTEM,
        "rule_from_loop_evidence": label(primary, loop["observations"]),
    }


def main():
    p = argparse.ArgumentParser()
    add_runtime(p)
    p.add_argument("--primary", type=Path, default=Path(".local/ssl-3-ER-FORCE.csv"))
    p.add_argument("--secondary", type=Path, default=Path(".local/ssl-3-TIGERs.csv"))
    p.add_argument("--web-port", type=int, default=8766)
    p.add_argument("--open", action="store_true")
    args = p.parse_args()
    if not (args.primary.is_file() and args.secondary.is_file()):
        p.error("Supply two local CSVs or first run python -m bench.robocup --download")
    if args.port == args.web_port:
        p.error("Choose distinct web and model ports")
    with (
        inference(args.server, args.weights, args.port) as model,
        Evidence(args.primary, args.secondary) as tools,
    ):

        def handle(body):
            names = [args.primary.name, args.secondary.name]
            if body.get("list") is True:
                return {"files": names}
            return {"files": names, **investigate(model, tools, body)}

        serve(args.web_port, open_browser=args.open, planner=handle)


if __name__ == "__main__":
    main()
