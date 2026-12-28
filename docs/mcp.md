# MCP integration

Run the [official Python SDK](https://github.com/modelcontextprotocol/python-sdk) over stdio from a dedicated virtual environment.

```bash
python -m pip install -e ".[mcp]"
python -m aislepilot.mcp_server
```

The server waits for an MCP client. Configure your host with its absolute interpreter path after installing the package. On Windows select the virtual environment's `Scripts/python.exe`. Each call starts from the supplied arguments. The server accepts no shell commands, file paths or hardware endpoints.

## Audit an external trajectory excerpt

Install Node.js 20+ on the host PATH. Send `audit_trajectories` up to 64 KiB of UTF-8 CSV in seconds and metres. The example below is synthetic. Shared time origin and XY frame are required.

```json
{"csv":"time,robot_id,x,y\n0,A,-1,0\n0,B,0,-1\n0.2,A,1,0\n0.2,B,0,1","radius_m":0.5,"skew_ms":100,"max_gap_s":0.2,"error_m":0,"budget":9}
```

Expect `pairs[0].status == "flip"`. Inspect the probes' times, offsets in seconds and brackets before making a claim. Preserve `unknown` and `missing` as unresolved. The browser and CLI accept larger logs. The MCP tool limits response size to 100,000 characters. Your MCP host may forward arguments and results to its model provider. Use the offline page for sensitive logs.

## Compare two aligned sources

Pass `primary_csv`, `secondary_csv` (combined maximum 64 KiB), optional `radius_m` (0.30), `review_fraction` (0.10) and `start_s` (first primary sample) to `review_trackers`. Include at least five seconds of coverage for both robots, with gaps no larger than 0.2 seconds. The secondary stream cannot influence the ranking. Each selected pair-window includes the source rows bracketing the minima. A nominal disagreement triggers up to three follow-up checks inside that window. Preserve the distinction between `disagree` at zero offset and `state == "conflict"` across the allowed offsets. See [the protocol](transfer.md).

## Host configuration

```json
{
  "mcpServers": {
    "aislepilot": {
      "command": "/absolute/path/to/.venv/bin/python",
      "args": ["-m", "aislepilot.mcp_server"]
    }
  }
}
```

## Counterfactual audit workflow

The two research tools use a **weighted** synthetic shift with hidden controller preferences. Start with `audit_counterfactual` and arguments `{"seed":8,"end":60,"budget":2}`. Read the two witness IDs, signs and `calibration` tree. When a node contains a test, pass its three entries to `compare_directions` with the same seed, for example `{"seed":8,"robot":"R3","a":"S","b":"W"}`. Follow the returned letter in `answers`. At a leaf, issue a verdict only when exactly one sign remains. Otherwise report ambiguity.

The comparator simulates a diagnostic interface. The budget constrains the returned tree. The stateless server does not enforce quotas across separate calls. For an abstention example use seed 20672. Simulator exports from the original UI can be inspected with the local command `python -m aislepilot.evidence --log trace.json`.

## Original operator workflow

Ask the host to investigate J01 on seed 1000 with mixed incidents. Require evidence from each tool before proposing any change.

| Tool | Example input | Evidence |
| --- | --- | --- |
| `inspect_fleet` | `{"tick":23}` | Positions, closed gates, remaining downtime, deliveries |
| `explain_dispatch` | `{"tick":12}` | Candidate plans and projected outcomes |
| `compare_policies` | `{"seed":1000}` | Matched full-shift scores |
| `simulate_incident` | `{"tick":12,"kind":"pause","target":"R2","duration":12}` | Before, after, signed deltas and immediate decision |
| `diagnose_order` | `{"order":"J01"}` | Delivery after removing each single incident |
| `find_recovery` | `{"order":"J01","budget":32}` | Shortest feasible reduction found, per-trial outcomes, stopping status |

Defaults are seed 1000, mode `mixed` and policy `rollout`. A call to compare evaluates all policies. Extra incidents in the browser stay in that browser session. MCP outputs are structured JSON. The client supplies its own language model if desired.

## Integration test

```bash
python -m pip install -e ".[dev,mcp]"
python -m pytest tests/test_mcp.py -q
```

The test opens a real subprocess, negotiates a session, lists and invokes all ten tools, checks the recovery and audit responses, and sends an invalid gate ID. It does not require an LLM or a cloud account.
