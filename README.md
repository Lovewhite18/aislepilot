# AislePilot · A robot trajectory agent under a two-tool budget

**Can an LLM collect the right evidence and still make the wrong call?** On six held-out RoboCup match excerpts, local Qwen3-4B changed its plan on 31/36 alerts. Replanning raised evidence coverage from 5/36 to 36/36. Label accuracy stayed at 19/36. A two-branch rule answered all 36 under the specified rubric. We kept the rule as the operational default and exposed the model in a separate live investigation desk.

[Run the local planner](docs/planner.md#run-the-live-desk) · [Study design](docs/planner-protocol.md) · [Results and failure analysis](docs/planner.md) · [38 recorded investigations](results/planner/traces.jsonl)

| Six matches · 36 primary alerts | Required evidence | Correct with evidence | Median decision |
| --- | ---: | ---: | ---: |
| Fixed peer then clock | 31 | 31 | 1.25 ms |
| Rule using the first result | 36 | 36 | 1.12 ms |
| Qwen with a frozen tool plan | 5 | 4 | 1,266.85 ms |
| Qwen with observation feedback | 36 | 19 | 2,073.89 ms |

Each pair shares its initial model plan. These are policy adherence tests on real tracker data. There are no collision labels. Run `python -m bench.planner --verify` to check the decisions and scores offline, without the model or the source logs.

## Field audit

**Two trackers watched the same robots. One measured 30.15 cm, the other 29.69 cm. Should a 30 cm alert stand?** On a real RoboCup sequence the answer changed when we trimmed 50 ms from each end of the review window. AislePilot traces a claim to the original rows, probes clock offsets and asks for more evidence when the verdict is unstable.

[Download standalone HTML](https://github.com/Lovewhite18/aislepilot/raw/refs/heads/main/docs/twin-lab.html) · [中文操作与方法](docs/field.zh.md) · [Cross-tracker study](docs/transfer.md) · [CSV template](examples/crossing.csv) · [MCP tools](docs/mcp.md)

**Try it in a minute.** Save the HTML and open it locally. Choose **双源复核 → 试用教学反例** for a synthetic contradiction. Move the threshold from 0.30 to 0.40 m and run again. For the real example, clone the repo and [prepare the two tracker streams](docs/transfer.md#reproduce). Custom CSV import and teaching examples work without an install.

| Evidence | Engineering decision |
| --- | --- |
| 435,114 pose rows from five UTIAS robots | Find continuous closest approaches between samples and bound the effect of clock offsets. |
| 883,309 tracker rows from three RoboCup game excerpts | Prioritize windows using the primary stream alone. Request secondary evidence, check disagreement and challenge window boundaries. |
| 5,166 comparable pair-windows at 0.30 m | One nominal disagreement and zero opposing stable verdicts. Independent NumPy checks cover both streams at five offsets. |

**Stack** · Python, NumPy, Protobuf, Node.js, Web Workers, llama.cpp, Qwen3, MCP, pytest, Playwright, GitHub Actions. The planner calls bounded trajectory tools and issues its own verdict. The dispatch simulator has a separate optional language router.

![Field Lab on five UTIAS robot tracks](docs/field.png)

## Audit your own trajectories

Download and open **docs/twin-lab.html** in a desktop browser. Choose **导入我的轨迹** for one or more UTF-8 CSV files with `time,robot_id,x,y` in seconds and metres. All robots must share a clock origin and coordinate frame. You can map column names and units in the import dialog. **运行教学样例** runs a four-row synthetic crossing. The page uses a local worker and needs no server, API key or cloud upload.

The deterministic agent checks for missing coverage, computes continuous closest approaches on piecewise-linear paths, and selects clock offsets to test using velocity bounds. It can return two contradictory alignments, a stable pair-level conclusion over a continuous offset range, or a request for more evidence. Click a probe to inspect the original input rows and replay the encounter. Export the evidence JSON, summary CSV or a local time slice. The same engine powers the CLI and the `audit_trajectories` MCP tool.

```bash
node aislepilot/static/field-cli.cjs --radius 0.5 --skew 100 examples/crossing.csv
python -m bench.field_data --download
node bench/field.cjs
```

The second command prepares the optional five-robot dataset under `.local/` for **运行 UTIAS 实测** in the offline page. Alternatively, select the five `RobotN_Groundtruth.dat` files together. The local server also supports manual imports at `/field`. Use Node.js 20+ for the CLI, field benchmark, MCP trajectory tool and JS tests. Python 3.11+ runs the optional downloader and simulator.

**Field evidence.** We processed 435,114 pose rows from [UTIAS MR.CLAM Dataset 1](https://asrl.utias.utoronto.ca/datasets/mrclam/) via a [pinned mirror](https://github.com/1988kramer/UTIAS-practice/tree/ed9ec8192b803c90aa0335b6c77850f17e5e8f4c/MRCLAM_Dataset1). With an illustrative 0.5 m threshold, ±100 ms stress range, 0.2 s maximum gap and zero assumed position error, 6/10 pairs entered the range at least once for every allowed offset over the covered intervals. At 1.10 m, R1–R3 change verdict between 0 and −100 ms. These offsets are hypothetical. There are no collision labels, live controls or measured operational gains here.

The [exploratory sweep](results/field/sweep.jsonl) compares 380 correlated pair/threshold/skew settings on this one recording. Adaptive and fixed-order early stopping used 647 and 650 probes respectively. Both left eight cases unresolved. This is a small difference and provides no general speed claim.

Data credit goes to K. Y. K. Leung, Y. Halpern, T. D. Barfoot and H. H. T. Liu, [The UTIAS Multi-Robot Cooperative Localization and Mapping Dataset](https://doi.org/10.1177/0278364911398404), IJRR 30(8), 969–974 (2011).

## Simulation lab · When perfect replay gives opposite answers

**Two controllers reproduce all 61 frames of a robot fleet log. Prevent the same outage and one scores 9 points, the other 15. The observed score was 12.**

This is a research prototype for auditing an agent's what-if claims. AislePilot finds every compatible controller in a finite family, returns executable examples of conflicting predictions, then selects up to two simulated tests to settle the direction of the effect. When the evidence still disagrees, it abstains.

[Research report](docs/identification.md) · [中文研究导读](docs/twins.zh.md) · [Offline interactive demo](docs/simulation-lab.html) · [Raw experiments](results/twins) · [MCP tools](docs/mcp.md)

![Two controllers fit the same evidence but disagree when the first pause is removed](docs/twins.png)

## Try the experiment in 60 seconds

Open **[docs/simulation-lab.html](docs/simulation-lab.html)** locally after cloning or downloading the file. It contains five bilingual examples with replay data embedded. For a new simulation, run `python -m aislepilot serve --open` and choose **Twin audit**.

1. Choose **Observed log**. Three robots score 12 points. Two different profiles reproduce the history exactly.
2. Select **Remove pause** and **First split**. At T31, R3 goes west in one replay and south in the other. The two outcomes imply opposite signs.
3. Click **Run simulated test**. The agent asks R3 which of two equally ranked moves it prefers. The answer resolves the sign while 45 profiles remain possible.
4. Choose **Inconclusive · 20672**. Two tests leave conflicting evidence. The agent declines to guess.

### Findings from controlled simulations

| Question | Result |
| --- | --- |
| How often does a matching replay leave the sign unclear? | 108 of 1,000 weighted T60 logs. 36 admit both a strict gain and a strict loss. |
| Can targeted calibration help? | At most two noiseless tests resolve 107 of 108 sampled cases. Sign information gain resolves 106. Waiting for the remaining 65 ticks resolves 69. |
| What does path grouping save? | 96,321 compatible controller instances collapse to 5,137 intervention paths, **94.7% fewer replays** than testing every survivor. |
| What if controller preferences change? | With a known T30 update, the two-version method resolves 796 of 1,000 fresh cases correctly and abstains on the other 204. |

The method assumes known dynamics and unrecorded tie preferences. The controlled experiment varies the physical execution simulator's local preferences while keeping the dispatcher fixed. The local LLM is optional and plays no role in these certification results.

```bash
python -m aislepilot.evidence --seed 8
python -m aislepilot.evidence --seed 20845 --simulate-switch 30
python -m aislepilot.evidence --seed 20845 --simulate-switch 30 --update 30
python -m bench.check_twins
```

The last two audits of seed 20845 use the same log. Assuming fixed preferences gives a wrong, confident prediction. Supplying the version boundary exposes the disagreement. See the [method, proofs, baselines and limitations](docs/identification.md).

## The dispatch simulator

The original lab schedules three robots, records the decisions behind each movement, and lets an operator test a different history with a known controller. A local language model selects an analysis tool. A deterministic planner makes the dispatch decisions.

[中文导览](docs/guide.zh.md) · [Dispatch evaluation](docs/evaluation.md) · [Per-episode results](results/episodes.csv)

<details><summary>View the original dispatch dashboard</summary>

![Replay of seed 1000 with a closed gate, dispatch forecasts and order recovery analysis](docs/replay.png)

</details>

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
node --test tests/field.test.cjs
python -m pytest -q
python -m bench.verify --replay
python -m bench.planner --verify
python -m playwright install chromium
python -m bench.browser
```

Regenerate both standalone pages with `python -m bench.demo`. Regenerate the dispatch artifacts with `python -m bench.fleet`, `python -m bench.recovery` and, after model setup, `python -m bench.language .models/qwen3-0.6b`. Timings are machine-dependent. [Run the ten MCP tools](docs/mcp.md) with a local client or use the integration test.

## Source map

| Area | Entry points |
| --- | --- |
| LLM investigation | [Planner and guard](aislepilot/planner.py), [CSV tools](aislepilot/static/investigate.cjs), [local desk](aislepilot/planner_lab.py), [paired benchmark](bench/planner.py), [error analysis](bench/planner_diagnosis.py) |
| Field audit | [Trajectory engine](aislepilot/static/audit.js), [worker and UI](aislepilot/static/field.js), [CLI](aislepilot/static/field-cli.cjs) |
| Cross-tracker review | [Protobuf reader](bench/robocup.py), [review policy](aislepilot/static/review.js), [benchmark](bench/transfer.cjs), [NumPy verifier](bench/verify_transfer.py) |
| Counterfactual identification | [Constraint extraction](aislepilot/twins.py), [version changes](aislepilot/epochs.py) |
| Active tests and witnesses | [Probe selection](aislepilot/probes.py), [evidence](aislepilot/evidence.py) |
| Shift generation & replay | [world.py](aislepilot/world.py), [simulation.py](aislepilot/simulation.py) |
| Planning & validation | [dispatch.py](aislepilot/dispatch.py), [traffic.py](aislepilot/traffic.py) |
| Operator tools | [tools.py](aislepilot/tools.py), [language.py](aislepilot/language.py), [mcp_server.py](aislepilot/mcp_server.py) |
| Browser and CLI | [server.py](aislepilot/server.py), [static](aislepilot/static), [__main__.py](aislepilot/__main__.py) |
| Evaluation | [bench](bench), [tests](tests), [results](results) |
