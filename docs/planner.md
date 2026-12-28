# Does replanning help a two-tool robot audit?

**Replanning changed the evidence more than it changed the answer.** A local model picked the required tools on all 36 primary alerts after seeing the first result. It misread 17 complete records. For this small, fully specified policy, keep the deterministic controller in charge. Use the model desk to inspect decisions, reproduce errors and test alternatives.

[Locked protocol](planner-protocol.md) · [Runtime and selected windows](../results/planner/manifest.json) · [Per-task records](../results/planner/traces.jsonl) · [Scores](../results/planner/summary.json) · [Post-hoc diagnosis](../results/planner/diagnosis.json)

## What the agent controls

An operator specifies two aligned logs, robot IDs, a five-second window and a radius. The local model sees the primary distance, threshold side and policy. It proposes two distinct tools in order, or stops. The executor runs the first tool. The feedback arm sees only the initial facts and the resulting evidence, then chooses a remaining tool or stops. The final model request chooses among six verdicts using the acquired evidence. The frozen arm executes the original plan in full and makes its own final request.

- **peer** measures the secondary stream over the same window.
- **clock** probes the two tracks under relative clock offsets within ±50 ms. Each stream gets up to nine internal probes. The model sees the resulting status per stream.
- **trim** removes 50 ms at each edge and recomputes both threshold sides. All modes reserve another 25 ms at each edge for symmetric time shifts.

A missing peer yields **missing**. Agreement at nominal time requires a clock check. Two invariant results yield **stable**. A demonstrated flip or an unresolved bound requires **escalate**. Initial disagreement requires trimming. Agreement after trimming yields **edge**, continued disagreement **persistent**. Incomplete evidence calls for **abstain**. The threshold is inclusive. Two trackers can agree and still be wrong.

[Python](../aislepilot/planner.py) constrains the syntax with a llama.cpp grammar and validates the budget. The prompt explicitly teaches the policy. The grammar permits wrong choices. The second prompt omits the tentative suffix. The [Node worker](../aislepilot/static/investigate.cjs) receives only an allowlisted action and the operator's query. The model cannot set paths, change thresholds or send motor commands. The guard can only retain a supported verdict or abstain. The UI shows a separate rule interpretation of exactly the same observations.

## Run the live desk

From the checkout root use Python 3.11+ and Node.js 20+. A virtual environment is recommended.

```sh
python -m pip install -e ".[dev,mcp,transfer]"
python -m bench.robocup --download
```

The second command prepares three development excerpts. Download the [pinned 4-bit weights](https://huggingface.co/bartowski/Qwen_Qwen3-4B-Instruct-2507-GGUF/resolve/ae44f08e1392f39c0e474af10c3ff8355c8b6688/Qwen_Qwen3-4B-Instruct-2507-Q4_K_M.gguf) to `.models/qwen3-4b-instruct.gguf` and extract [llama.cpp b13755 Windows CPU x64](https://github.com/ggml-org/llama.cpp/releases/download/b13755/llama-b13755-bin-win-cpu-x64.zip) with its DLLs to `.local/llama/`. Check the SHA-256 values before use.

| File | SHA-256 |
| --- | --- |
| GGUF, 2,497,280,736 bytes | `2fde00ce69dd4899c70d020845e2638353015bba0fdf161b3eb965f2bca4464e` |
| Windows CPU ZIP | `8ef46ae03336652efd4066b942d3ceae539f1eafda8c587bbe2179be04cb2489` |

On Windows double-click **Start Planner.cmd**. On other platforms use the corresponding [llama.cpp build](https://github.com/ggml-org/llama.cpp/releases/tag/b13755) and replace the server path in the examples.

```sh
python -m aislepilot.planner_lab --server .local/llama/llama-server.exe --weights .models/qwen3-4b-instruct.gguf --open
```

Visit [the local desk](http://127.0.0.1:8766/planner). Click **第三场 · 边缘分歧 → 开始调查**. The nominal distances for Y3 and Y4 are 0.301493 and 0.296858 m. Trimming makes both exceed 0.30 m. The correct review label is edge. Compare the adjacent interval and download the JSON. Each submission runs inference. The standalone field page runs the deterministic audit only. Press Ctrl+C to stop the desk. Local inference defaults to port 18971. A compatible llama-server already running on loopback can be used by passing only its `--port` to the desk.

For your own inputs append `--primary a.csv --secondary b.csv` and set both IDs, time and radius in the form. Each CSV needs columns `time,robot_id,x,y` in seconds and metres, the same coordinate system and clock, unique samples per robot and timestamp, and no interpolation gap over 0.2 s across the window. Each input is limited to 64 MiB. A missing primary window is an input error. Missing secondary coverage is evidence. Only use local files you trust.

A model-free command for the same case is

```sh
python -m aislepilot.planner .local/ssl-3-ER-FORCE.csv .local/ssl-3-TIGERs.csv --ids Y3 Y4 --start 25.5 --radius .30 --mode rule
```

## Reproduce the study

**Offline, no weights or match files required.** The first command checks the stored prompts, allowed actions, evidence, reference labels, paired initial plans, selected task identities and aggregates. The snapshot test reruns control flow with recorded decisions. This checks consistency of the archive. A fresh inference run requires the next steps.

```sh
python -m bench.planner --verify
python -m bench.planner_diagnosis
python -m pytest -q tests/test_planner.py
```

**With the source logs.** The [league archive](https://ssl.robocup.org/collected-data/) provides the 2024 Division B logs. The [extractor](../bench/planner_data.py) pins the first 16 MiB of each of the next six chronological group games by SHA-256. It uses only the initial 188 seconds of receipt time. A 10-second median offset calibration aligns native tracker clocks. Duplicate frames use the first publication. See [ingest metadata](../results/planner/ingest.json) for calibration residuals. No raw CSV or model file is in Git.

```sh
python -m bench.planner_data --download
python -m bench.check_planner_data
```

The NumPy check verifies all twelve input hashes and recomputes 152 nominal or trimmed minima and 382 recorded clock probes across 38 tasks. The [largest difference](../results/planner/verification.json) was below 1e-14 m. It checks the sampled offsets and their inclusion in the bounds. It does not independently prove the continuous bound or physical accuracy.

**New model rollouts.** Stop the live desk first or choose a different model port. The benchmark requires the pinned weight hash. Keep new outputs separate.

```sh
python -m bench.planner --server .local/llama/llama-server.exe --weights .models/qwen3-4b-instruct.gguf --out .local/rerun
python -m bench.planner --verify --out .local/rerun
python -m bench.check_planner_data --out .local/rerun
python -m bench.planner_diagnosis --out .local/rerun
```

The frozen development protocol is in commit `34f1d3c`. The first three games were used in development. The next six supplied 1,728,693 robot-position rows and 8,744 eligible primary pair-windows. On each game the primary tracker alone selected two distinct windows near each of 0.20, 0.30 and 0.50 m. This samples challenging boundaries. It cannot estimate the prevalence of failures during normal play. Two additional disagreements selected using both trackers are reported separately.

## What happened

Each cell counts tasks out of 36 unless the header specifies a different unit. A grounded success requires both the rubric label and all required evidence. An unsupported claim is a non-abstaining answer that fails this joint test.

| Policy | Evidence complete | Label matches | Grounded | Unsupported | Abstained | Tool calls | Model calls | Median ms |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| No tools, model | 0 | 0 | 0 | 0 | 36 | 0 | 36 | 1007.12 |
| Fixed peer then clock | 31 | 31 | 31 | 0 | 5 | 72 | 0 | 1.25 |
| Branching rule | 36 | 36 | 36 | 0 | 0 | 72 | 0 | 1.12 |
| Frozen model | 5 | 19 | 4 | 32 | 0 | 72 | 72 | 1266.85 |
| Feedback model | 36 | 19 | 19 | 17 | 0 | 72 | 108 | 2073.89 |
| Feedback + reject-only guard | 36 | 19 | 19 | 0 | 17 | 72 | 108 | 2073.89 |

The rule implements the scoring rubric directly. Its perfect score is a consistency check. The no-tool control can never satisfy the evidence requirement. The strongest comparison for feedback is the matched frozen arm. Both arms use the same initial proposal and final instructions. Replanning adds a model request, so it is a comparison at equal tool budget with unequal inference cost.

All 36 first plans were **peer trim**. Feedback switched to **clock** in 31 cases. Grounded successes broke down as 4 shared, 15 feedback only, 0 frozen only and 17 neither. Both arms matched the raw label 19 times. Only G4-main-2 changed the final answer, from stable to missing, both incorrect. The two diagnostic cases were persistent disagreements. Both model arms answered both correctly with evidence. They are excluded from the table.

**Inspect G4-main-1.** At 110.5 s, B3 and B5 give 0.202246 m and 0.202424 m, both outside 0.20 m. The two clock intervals span 0.191363–0.213075 and 0.193242–0.211576 m. Both statuses are unknown. The model obtained the correct check and said stable. The rubric requires escalation. Absence of an observed flip is insufficient to certify invariance.

**Post-hoc decomposition.** With the same stored evidence, deterministic interpretation would succeed on 5 frozen and 36 feedback tasks. This is a diagnostic, with no new model calls. Feedback failures comprised all 16 escalate cases and the single edge case. The guard withheld all 17, leaving 19/36 coverage. The result gives no evidence for paying the model cost when this short rule suffices.

**Timing.** Windows CPU, llama.cpp build 13755, six decoding threads, eight batch threads, single slot, 4096-token context, greedy constrained output, seed 42 and prompt caching. Times sum model requests and executed tools, excluding startup, CSV ingestion, primary scan and scoring. Both arms are charged for the shared initial call. Model calls are sequential with warm caches and fixed order. The feedback arm consumed 43,596 reported input and 252 output tokens across 36 cases. These are descriptive costs, sensitive to hardware and execution order.

## Limits and a falsifiable next experiment

The software trackers can share perception errors. These are real trajectories with programmatic review targets. There are no contact annotations or measured safety outcomes. Match excerpts share teams, pair-windows are correlated, and only one model, quantization, prompt and seed were tested. The six matches are now spent for model selection.

A stronger study could hold out entire policy families as well as matches. Give every controller the same previously unseen written review rules, heterogeneous tool costs and missing observations. Compare a rule compiler, a learned selector, a model selecting tools with deterministic interpretation, and a full model. Freeze prompts on development data. Score evidence acquisition, conditional interpretation errors, unsupported claims, coverage, time and human adjudication separately. Use match-level uncertainty estimates on enough independent games. If a compiled controller matches the model at lower cost, the case for model-based tool choice fails.
