"""Receding-horizon LLM planner for two real, aligned robot logs."""

import argparse
import contextlib
import itertools
import json
import shutil
import subprocess
import time
import urllib.request
from pathlib import Path

TOOLS = ("peer", "clock", "trim")
ANSWERS = ("stable", "escalate", "edge", "persistent", "missing", "abstain")
SYSTEM = """You are the investigator of a robot proximity alert. You have two tool calls.
During planning return tool names separated by spaces, or stop. Only give a verdict in the final phase.
TOOLS
peer: read the second tracker's untrimmed side (IN or OUT or no data).
clock: check each tracker's sensitivity to time shifts. inside/outside mean stable, flip/unknown do not.
trim: recompute both sides after removing 50 ms from each edge of the window.
DECISION POLICY
A supported answer needs peer evidence. With peer data missing, report missing.
If the original sides agree, check clocks. Return stable if both are stable; otherwise escalate.
If the original sides disagree, test the shorter window. Return edge if the trimmed sides agree; otherwise persistent.
Use available calls to obtain required evidence before deciding. Only abstain if out of calls.
Never infer physical contact. Your initial plan is tentative, not an observation.
Examples of choosing a NEXT TOOL with one call left:
Primary IN, peer IN -> clock
Primary OUT, peer IN -> trim
Primary IN, peer OUT -> trim
Primary OUT, peer OUT -> clock
Examples of final decisions after all required observations:
IN and IN, clock inside + flip -> escalate
OUT and OUT, clock outside + outside -> stable
OUT and IN, trim IN + IN -> edge
IN and OUT, trim IN + OUT -> persistent
Plan ahead using the remaining budget. After observing a tool you may revise the remaining plan.
Allowed decisions: stable, escalate, edge, persistent, missing, abstain."""


def label(primary, seen):
    """Check sufficiency from disclosed results only. Used by the independent guard."""
    if "peer" not in seen:
        return "abstain"
    if seen["peer"] is None:
        return "missing"
    if primary["side"] == seen["peer"]["side"]:
        if not all(seen.get("clock", [None])):
            return "abstain"
        ok = all(x["status"] in ("inside", "outside") for x in seen["clock"])
        return "stable" if ok else "escalate"
    if not all(seen.get("trim", [None])):
        return "abstain"
    a, b = seen["trim"]
    return "edge" if a["side"] == b["side"] else "persistent"


def options(seen):
    remaining = 2 - len(seen)
    # Syntax restricts the vocabulary, never the correct branch or verdict.
    moves = itertools.permutations([t for t in TOOLS if t not in seen], remaining)
    return [" ".join(p) for p in moves] + ["stop"] if remaining else []


def describe(tool, item):
    def value(p):
        if p is None:
            return "no data"
        if tool == "clock":
            return p["status"]
        return f"{p['side']} ({p['minimum']:.6f}m)"

    if isinstance(item, list):
        return value(item[0]) + " + " + value(item[1])
    return value(item)


def compact(primary, radius, seen, previous="", finish=False):
    text = f"Threshold {radius:g}m. Primary: {describe('start', primary)}."
    if not seen and not finish:
        return text + "\nPlanning phase. Output your initial two-tool plan or stop."
    # Deliberately withhold the tentative suffix. Observations alone drive reassessment.
    facts = ["Primary " + primary["side"]]
    for name, item in seen.items():
        if name == "peer":
            facts.append("peer " + (item["side"] if item else "no data"))
        elif name == "clock":
            facts.append("clock " + describe(name, item))
        else:
            facts.append("trim " + " + ".join(p["side"] if p else "no data" for p in item))
    if finish:
        text += "\nFinal decision from observed evidence only. No peer tool -> abstain. Peer no data -> missing. If original sides match, require clock (flip or unknown -> escalate, both stable -> stable). If different, require trim (trimmed sides match -> edge, different -> persistent). If required tool absent -> abstain."
    else:
        text += "\nOne call left. Select the tool using the original pair: IN/IN or OUT/OUT -> clock. IN/OUT or OUT/IN -> trim. Missing peer reading -> stop. If peer has not been called, get peer."
    return text + "\n" + ", ".join(facts) + " ->"


class LocalModel:
    """Local llama.cpp only. Do not inherit proxy settings or follow redirects."""

    def __init__(self, port=18971):
        if not 1 <= port <= 65535:
            raise ValueError("Invalid local model port")
        self.base = f"http://127.0.0.1:{port}"
        self.http = urllib.request.build_opener(urllib.request.ProxyHandler({}), NoRedirect())

    def decide(self, primary, radius, seen, previous="", finish=False):
        allowed = list(ANSWERS) if finish else options(seen)
        prompt = compact(primary, radius, seen, previous, finish)
        body = {
            "model": "qwen3-4b",
            "messages": [
                {"role": "system", "content": SYSTEM},
                {"role": "user", "content": prompt},
            ],
            "temperature": 0,
            "seed": 42,
            "max_tokens": 24,
            "grammar": "root ::= " + " | ".join(json.dumps(a) for a in allowed),
            "cache_prompt": True,
        }
        req = urllib.request.Request(
            self.base + "/v1/chat/completions",
            data=json.dumps(body).encode(),
            headers={"Content-Type": "application/json"},
        )
        start = time.perf_counter()
        with self.http.open(req, timeout=90) as response:
            data = json.load(response)
        action = data["choices"][0]["message"]["content"].strip()
        if action not in allowed:
            raise ValueError("Invalid plan returned by local model")
        return {
            "output": action,
            "prompt": prompt,
            "latency_ms": round((time.perf_counter() - start) * 1000, 2),
            "input_tokens": data["usage"]["prompt_tokens"],
            "output_tokens": data["usage"]["completion_tokens"],
        }


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


@contextlib.contextmanager
def inference(binary, weights, port):
    model = LocalModel(port)
    if not binary:
        yield model
        return
    if not weights:
        raise ValueError("Pass --weights with --server")
    args = [
        str(Path(binary).resolve()),
        "-m",
        str(Path(weights).resolve()),
        "--host",
        "127.0.0.1",
        "--port",
        str(port),
        "--no-webui",
        "-np",
        "1",
        "-c",
        "4096",
        "-t",
        "6",
        "-tb",
        "8",
        "-a",
        "qwen3-4b",
        "--log-disable",
    ]
    with subprocess.Popen(
        args, stdout=subprocess.DEVNULL, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)
    ) as proc:
        try:
            for _ in range(180):
                if proc.poll() is not None:
                    raise RuntimeError("Local llama-server failed to start")
                try:
                    with model.http.open(model.base + "/health", timeout=1) as r:
                        if json.load(r)["status"] == "ok":
                            break
                except OSError:
                    time.sleep(0.25)
            else:
                raise TimeoutError("Local model is not ready")
            yield model
        finally:
            if proc.poll() is None:
                proc.terminate()
                try:
                    proc.wait(timeout=6)
                except subprocess.TimeoutExpired:
                    proc.kill()


class Evidence:
    def __init__(self, primary, secondary):
        node = shutil.which("node")
        if not node:
            raise ValueError("Install Node.js 20+")
        runner = Path(__file__).parent / "static" / "investigate.cjs"
        self.proc = subprocess.Popen(
            [node, str(runner), str(primary), str(secondary)],
            text=True,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            encoding="utf8",
        )

    def __enter__(self):
        return self

    def __exit__(self, *args):
        self.proc.stdin.close()
        self.proc.stdout.close()
        try:
            self.proc.wait(timeout=3)
        except subprocess.TimeoutExpired:
            self.proc.kill()
            self.proc.wait()

    def get(self, tool, query):
        self.proc.stdin.write(json.dumps({"tool": tool, "query": query}) + "\n")
        self.proc.stdin.flush()
        raw = self.proc.stdout.readline()
        if not raw:
            raise RuntimeError("Trajectory worker failed. Check CSV files and coverage.")
        data = json.loads(raw)
        if "error" in data:
            raise ValueError(data["error"])
        return data["data"]


def run(model, tools, q, mode="loop", initial=None, primary=None):
    """One investigation. No reference labels or undisclosed observations enter the policy."""
    if mode not in ("loop", "frozen", "direct", "fixed", "rule"):
        raise ValueError(mode)
    primary = primary or tools.get("start", q)
    seen, turns = {}, []
    times = []

    def execute(name):
        if name not in TOOLS or name in seen or len(seen) >= 2:
            raise ValueError("Tool not authorized or budget exhausted")
        start = time.perf_counter()
        seen[name] = tools.get(name, q)
        times.append(round((time.perf_counter() - start) * 1000, 3))

    if mode in ("fixed", "rule"):
        execute("peer")
        if mode == "fixed":
            execute("clock")
        elif seen["peer"]:
            execute("clock" if primary["side"] == seen["peer"]["side"] else "trim")
        answer = label(primary, seen)
    else:
        direct = mode == "direct"
        first = initial or model.decide(primary, q["radius"], {}, finish=direct)
        turns.append(first)
        action = first["output"]
        if action not in (ANSWERS if direct else options({})):
            raise ValueError("Invalid first action")
        if not direct:
            if action != "stop":
                plan = action.split()
                execute(plan[0])
                if mode == "loop":
                    turns.append(model.decide(primary, q["radius"], seen, action))
                    next_step = turns[-1]["output"]
                    if next_step not in options(seen):
                        raise ValueError("Invalid replanning action")
                else:
                    next_step = plan[1]
                if next_step != "stop":
                    execute(next_step)
            turns.append(model.decide(primary, q["radius"], seen, action, finish=True))
        answer = turns[-1]["output"]
        if answer not in ANSWERS:
            raise ValueError("Invalid verdict")
    supported = label(primary, seen)
    return {
        "mode": mode,
        "turns": turns,
        "tools": list(seen),
        "observations": seen,
        "tool_ms": times,
        "answer": answer,
        "guarded": answer if supported == answer else "abstain",
        "supported": answer == supported and answer != "abstain",
    }


def add_runtime(parser):
    parser.add_argument(
        "--server", help="llama-server binary to launch locally, otherwise use a running server"
    )
    parser.add_argument("--weights", help="Local GGUF weights")
    parser.add_argument("--port", type=int, default=18971)


def main():
    parser = argparse.ArgumentParser()
    add_runtime(parser)
    parser.add_argument("primary")
    parser.add_argument("secondary")
    parser.add_argument("--ids", nargs=2, required=True)
    parser.add_argument("--start", type=float, required=True)
    parser.add_argument("--radius", type=float, default=0.3)
    parser.add_argument(
        "--mode", choices=["loop", "frozen", "direct", "fixed", "rule"], default="loop"
    )
    args = parser.parse_args()
    q = {"ids": args.ids, "start": args.start, "radius": args.radius}
    ctx = (
        inference(args.server, args.weights, args.port)
        if args.mode in ("loop", "frozen", "direct")
        else contextlib.nullcontext()
    )
    with Evidence(args.primary, args.secondary) as tools, ctx as model:
        primary = tools.get("start", q)
        result = run(model, tools, q, args.mode, primary=primary)
        print(json.dumps({"query": q, "primary": primary, "result": result}, indent=2))


if __name__ == "__main__":
    main()
