# MCP integration

Run the [official Python SDK](https://github.com/modelcontextprotocol/python-sdk) over stdio from a dedicated virtual environment.

```bash
python -m pip install -e ".[mcp]"
python -m aislepilot.mcp_server
```

The server waits for an MCP client. Configure your host with its absolute interpreter path after installing the package. On Windows select the virtual environment's `Scripts/python.exe`. Each call reconstructs a shift from its arguments. The server accepts no shell commands, file paths or hardware endpoints.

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

## Operator workflow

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

The test opens a real subprocess, negotiates a session, lists and invokes all six tools, checks the recovery response, and sends an invalid gate ID. It does not require an LLM or a cloud account.
