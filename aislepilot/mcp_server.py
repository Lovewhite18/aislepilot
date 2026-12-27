"""Start with python -m aislepilot.mcp_server. Every request is a fresh simulation."""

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


if __name__ == "__main__":
    mcp.run(transport="stdio")
