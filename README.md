# AislePilot

**A dispatch agent and incident replay lab for a simulated warehouse fleet.**

Order J01 is due at tick 31. A gate closes at tick 12 and the robot carrying the order stalls at tick 23. J01 arrives ten ticks late. Which incident mattered? How much downtime could the fleet tolerate?

AislePilot schedules three robots, records the decisions behind each movement, and lets an operator test a different history. The local language model selects an analysis tool. A deterministic planner makes the dispatch decisions.

[中文导览](docs/guide.zh.md) · [Design & evaluation](docs/evaluation.md) · [MCP setup](docs/mcp.md) · [Per-episode results](results/episodes.csv)

![Replay of seed 1000 with a closed gate, dispatch forecasts and order recovery analysis](docs/replay.png)

## Run the lab

Python 3.11+ is sufficient for the simulator, browser UI and command grammar. Run from the repository root.

```bash
python -m aislepilot serve --open
```

The server binds to [localhost](http://127.0.0.1:8765). Windows users can also double-click **Start demo.cmd**. It selects local Qwen weights if installed. Stop with Ctrl+C.

1. Keep seed **1000**, **Mixed incidents**, **Rollout agent**. At T12 all three forecasts earn six points. Deadline wins the tie with five projected deliveries.
2. Click **Pause R2 for 12 ticks**. This preview reduces shift points from 11 to 8. Use **View branch** and **Undo incident** to inspect both histories.
3. In **Order analysis**, remove each incident in turn. Without the R1 pause, J01 arrives at T28. Removing the first G1 closure leaves its delivery at T41.
4. Click **Find minimum outage reduction**. Ten replay trials establish that shortening R1's outage from 15 to 5 ticks delivers J01 at T31 and changes shift points from 11 to 14.
5. Change the seed to **1029**. In this mixed shift the weighted heuristic beats rollout 21 to 15. Export the JSON trace and inspect its candidate forecasts.

### Local language model

The optional [Qwen3-0.6B](https://huggingface.co/Qwen/Qwen3-0.6B) router uses a single CPU forward pass to score six labels. A separate parser validates entity IDs and tick counts. Weights are downloaded once, outside Git. Inference uses local files only. The screenshot shows this mode.

```bash
python -m pip install -e ".[model]"
python -m bench.download
python -m aislepilot serve --model .models/qwen3-0.6b --open
```

Try `封闭 G1 10 步`, `Pause R2 for 12 ticks`, `Why this plan?` or `Compare policies`. Simulated incidents require an explicit preview before changing a replay. The two order-level tools are available through the UI, CLI and [MCP](docs/mcp.md).

### CLI

```bash
python -m aislepilot run --seed 1000 --trace
python -m aislepilot compare --seed 1029
python -m aislepilot ask "Pause R2 for 12 ticks" --tick 12
python -m aislepilot diagnose J01
python -m aislepilot recover J01
```

## How the agent works

```mermaid
flowchart LR
  A[Released orders and visible incidents] --> B[Dispatch agent]
  B --> C[Forecast three policies on state copies]
  C --> D[Commit the first assignment]
  D --> E[Plan and validate a joint move]
  E --> F[Advance one tick]
  F --> A
  F --> G[Replay trace]
  H[Local router or MCP client] --> I[Inspection and replay tools]
  G --> I
  I --> J[Counterfactual results]
```

- **Online planner.** Re-evaluate when work arrives, a delivery frees a robot or an incident changes. Compare up to 30 ticks of nearest, earliest-deadline and weighted assignment in isolated state copies. Future releases and unsignalled failures remain outside the planner.
- **Traffic controller.** Reverse breadth-first search supplies distance fields. A priority-ordered search backtracks over joint actions. An independent validator rejects collisions, edge swaps, illegal steps and movement during downtime.
- **Retrospective analysis.** Remove one event at a time or search shorter single-robot pauses. Every alternative preserves the original history before the intervention. These tools can examine the full shift after the fact.

## Evidence

100 order streams × 4 incident conditions × 4 policies = **1,600 simulated runs**. Each policy sees the same 400 shifts and 7,200 orders, worth 11,168 possible points. On-time ordinary orders earn 1 point and rush orders earn 3. All 200,000 recorded joint transitions passed replay checks.

| Policy | On-time points ↑ | Orders on time ↑ | Delivered by T125 ↑ | Median ms / shift ↓ |
| --- | ---: | ---: | ---: | ---: |
| Nearest | 5,555 | 3,623 | 6,089 | 2.74 |
| Earliest deadline | 2,291 | 1,499 | 5,508 | 2.51 |
| Weighted assignment | 7,329 | 4,187 | 5,931 | 3.09 |
| Rollout | **7,435** | **4,325** | **6,115** | 47.28 |

Rollout earned **33.8% more points than nearest**. Its advantage over weighted assignment was 1.45% and the paired 95% interval for the mean difference included zero. Weighted assignment is a compelling choice when compute is limited. [Protocol and limitations](docs/evaluation.md) · [Summary](results/fleet.json)

- **Language routing.** Qwen plus validation matched the full tool call on 33/36 bilingual examples. Keywords plus the same validation matched 20/36. [Predictions, mistakes and latency](results/language.json)
- **Recovery analysis.** On the earliest missed deadline of each mixed shift, 17/100 cases admitted a shorter single outage that restored timeliness without sacrificing total points. The search evaluated 1,055 alternatives. [Trial log](results/recovery.json)

These are synthetic grid simulations and a small authored language suite. The project does not connect to physical robots, model dynamics, or establish a real deployment improvement.

## Reproduce

```bash
python -m pip install -e ".[dev,mcp]"
python -m pytest -q
python -m bench.verify --replay
python -m playwright install chromium
python -m bench.browser
```

Regenerate the artifacts with `python -m bench.fleet`, `python -m bench.recovery` and, after model setup, `python -m bench.language .models/qwen3-0.6b`. Timings are machine-dependent. [Run the six MCP tools](docs/mcp.md) with a local client or use the integration test.

## Source map

| Area | Entry points |
| --- | --- |
| Shift generation & replay | [world.py](aislepilot/world.py), [simulation.py](aislepilot/simulation.py) |
| Planning & validation | [dispatch.py](aislepilot/dispatch.py), [traffic.py](aislepilot/traffic.py) |
| Operator tools | [tools.py](aislepilot/tools.py), [language.py](aislepilot/language.py), [mcp_server.py](aislepilot/mcp_server.py) |
| Browser and CLI | [server.py](aislepilot/server.py), [static](aislepilot/static), [__main__.py](aislepilot/__main__.py) |
| Evaluation | [bench](bench), [tests](tests), [results](results) |
