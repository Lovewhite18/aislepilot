"""Start with python -m aislepilot.mcp_server. All tools are stateless."""

import json
import shutil
import subprocess
from pathlib import Path
from typing import Any, Literal

from mcp.server.fastmcp import FastMCP

from . import tools
from .simulation import manifest

mcp = FastMCP("AislePilot")
Mode = Literal["mixed", "clear", "closure", "outage"]
Policy = Literal["rollout", "nearest", "deadline", "weighted"]


@mcp.tool()
def inspect_fleet(
    tick: int, seed: int = 1000, mode: Mode = "mixed", policy: Policy = "rollout"
) -> dict[str, Any]:
    """Get the three robots, deliveries, and closed gates at tick 0–125."""
    return tools.inspect(manifest(seed, mode), policy, tick)


@mcp.tool()
def explain_dispatch(
    tick: int, seed: int = 1000, mode: Mode = "mixed", policy: Policy = "rollout"
) -> dict[str, Any]:
    """Return the latest decision and candidate forecasts available by this tick."""
    return tools.explain(manifest(seed, mode), policy, tick)


@mcp.tool()
def compare_policies(seed: int = 1000, mode: Mode = "mixed") -> dict[str, Any]:
    """Replay four policies on one identical full shift. Higher points are better."""
    return tools.compare(manifest(seed, mode))


@mcp.tool()
def simulate_incident(
    tick: int,
    kind: Literal["pause", "close"],
    target: str,
    duration: int,
    seed: int = 1000,
    mode: Mode = "mixed",
    policy: Policy = "rollout",
) -> dict[str, Any]:
    """Compare with an extra pause (R1–R3) or closure (G1–G3) for 1–40 ticks."""
    return tools.branch(
        seed, mode, policy, [], {"at": tick, "kind": kind, "target": target, "duration": duration}
    )


@mcp.tool()
def diagnose_order(
    order: str, seed: int = 1000, mode: Mode = "mixed", policy: Policy = "rollout"
) -> dict[str, Any]:
    """Replay without each single incident. Compare one order J01–J18 against its due tick."""
    return tools.diagnose(manifest(seed, mode), policy, order)


@mcp.tool()
def find_recovery(
    order: str, seed: int = 1000, mode: Mode = "mixed", policy: Policy = "rollout", budget: int = 32
) -> dict[str, Any]:
    """Offline search for the smallest single pause reduction restoring an order and preserving shift points."""
    return tools.recover(manifest(seed, mode), policy, order, budget)


@mcp.tool()
def audit_counterfactual(
    seed: int = 8, end: Literal[60, 125] = 60, budget: int = 2
) -> dict[str, Any]:
    """Audit first-pause prevention in a weighted synthetic fleet with hidden tie rules.

    Return matching worlds, verified extremal witnesses and a budget 0–2 test tree.
    Report ambiguity if surviving signs disagree. No hardware access.
    """
    from .evidence import example, investigate

    return investigate(example(seed, end), budget=budget)


@mcp.tool()
def compare_directions(
    robot: Literal["R1", "R2", "R3"],
    a: Literal["E", "S", "W", "N"],
    b: Literal["E", "S", "W", "N"],
    seed: int = 8,
) -> dict[str, Any]:
    """Read a noiseless simulated tie preference for the audit case, one pair per call."""
    from .evidence import sampled
    from .twins import Controller

    if a == b or not 0 <= seed <= 999999:
        raise ValueError("Use two different directions and a valid seed")
    return {"seed": seed, "robot": robot, "answer": Controller(sampled(seed)).compare(robot, a, b)}


@mcp.tool()
def audit_trajectories(
    csv: str,
    radius_m: float = 0.5,
    skew_ms: float = 100,
    max_gap_s: float = 0.2,
    error_m: float = 0,
    budget: int = 9,
) -> dict[str, Any]:
    """Audit inline time,robot_id,x,y CSV (seconds and metres) for proximity.

    Use aligned tracks in one XY frame. Reports centre distances under constant
    clock offsets, never collision labels. For large files use the offline UI.
    """
    request = {
        "csv": csv,
        "radius": radius_m,
        "skew": skew_ms,
        "gap": max_gap_s,
        "error": error_m,
        "budget": budget,
    }
    return _field_call(request)


@mcp.tool()
def review_trackers(
    primary_csv: str,
    secondary_csv: str,
    radius_m: float = 0.3,
    review_fraction: float = 0.1,
    start_s: float | None = None,
) -> dict[str, Any]:
    """Cross-check two aligned time,robot_id,x,y logs with the same clock, ID and XY frame.

    Prioritize 5 s windows by primary distance to threshold. Test alternate
    evidence under ±50 ms skew. Inspect trims on disagreement. No collision labels.
    """
    return _field_call(
        {
            "csv": primary_csv,
            "other": secondary_csv,
            "radius": radius_m,
            "fraction": review_fraction,
            "start": start_s,
        }
    )


def _field_call(request):
    if sum(len(request.get(k, "").encode("utf8")) for k in ("csv", "other")) > 65536:
        raise ValueError("Use at most 64 KiB of CSV")
    node = shutil.which("node")
    if not node:
        raise ValueError("The trajectory tools require Node.js 20+")
    cli = Path(__file__).parent / "static" / "field-cli.cjs"
    response = subprocess.run(
        [node, str(cli), "--inline"],
        input=json.dumps(request, allow_nan=False),
        encoding="utf8",
        capture_output=True,
        timeout=30,
        check=False,
    )
    if response.returncode:
        raise ValueError(response.stderr.strip()[:250])
    result = json.loads(response.stdout)
    if len(response.stdout) > 100_000:
        raise ValueError("Use a shorter interval or fewer robots, or use the offline UI")
    return result


if __name__ == "__main__":
    mcp.run(transport="stdio")
