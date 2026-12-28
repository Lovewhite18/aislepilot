"""Exercise a real client/server exchange with no model or external services."""

import asyncio
import sys

import pytest

pytest.importorskip("mcp")
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client


def test_stdio():
    async def talk():
        params = StdioServerParameters(command=sys.executable, args=["-m", "aislepilot.mcp_server"])
        async with stdio_client(params) as (read, write), ClientSession(read, write) as client:
            await client.initialize()
            tools = await client.list_tools()

            def stationary(x):
                return "time,id,x,y\n" + "".join(
                    f"{i / 10},a,0,0\n{i / 10},b,{x},0\n" for i in range(51)
                )

            calls = {
                "inspect_fleet": {"tick": 12},
                "explain_dispatch": {"tick": 13},
                "compare_policies": {},
                "diagnose_order": {"order": "J01"},
                "simulate_incident": {"tick": 12, "target": "R2", "kind": "pause", "duration": 12},
                "find_recovery": {"order": "J01"},
                "audit_counterfactual": {"seed": 8},
                "audit_trajectories": {
                    "csv": "time,robot_id,x,y\n0,A,-1,0\n0,B,0,-1\n0.2,A,1,0\n0.2,B,0,1",
                },
                "compare_directions": {"robot": "R3", "a": "S", "b": "W", "seed": 8},
                "review_trackers": {
                    "primary_csv": stationary(0.28),
                    "secondary_csv": stationary(0.32),
                },
            }
            assert {tool.name for tool in tools.tools} == set(calls)
            for name, args in calls.items():
                result = await client.call_tool(name, args)
                assert not result.isError and result.structuredContent
                if name == "find_recovery":
                    assert result.structuredContent["solution"]["cut"] == 10
                if name == "audit_counterfactual":
                    assert result.structuredContent["matching"] == 60
                if name == "audit_trajectories":
                    pair = result.structuredContent["pairs"][0]
                    assert pair["status"] == "flip"
                    assert pair["probes"][0]["min"] == pytest.approx(0)
                if name == "compare_directions":
                    assert result.structuredContent["answer"] == "S"
                if name == "review_trackers":
                    row = result.structuredContent["selected"][0]
                    assert row["state"] == "conflict"
                    assert len(row["trims"]) == 3
            bad = await client.call_tool(
                "simulate_incident", {"tick": 12, "target": "G9", "kind": "close", "duration": 30}
            )
            assert bad.isError

    asyncio.run(talk())
