# Evaluation and design notes

The project answers three different questions. How well does the online dispatcher allocate robots? Can an operator phrase a valid tool call in English or Chinese? Can a post-shift replay find a smaller outage that would have rescued an order? Each has a separate evaluation.

## 1. Online decisions

### What information can the planner use?

The environment owns a `Shift`. It admits new jobs and incidents at the beginning of each tick. The dispatcher sees only `State`, which contains released work, robot observations, deliveries and timers for known incidents. A newly announced outage includes its expected duration. Future orders and incident start times are hidden. The test suite changes future orders and inserts a future closure, then compares the complete recorded prefixes.

Three single-load robots move synchronously on a 15 × 9 interior grid with 48 shelf cells. Each robot moves one orthogonal step or waits. Reaching a pickup loads cargo at the end of a move. Reaching the assigned dock unloads it. A paused robot holds position and cargo. At an incident boundary a gate occupant may leave, while entry is prohibited. Overlapping incidents on one resource extend its timer to the latest end.

The routing layer uses cached shortest-path fields and a priority-ordered backtracking search over one joint step. It prevents vertex conflicts and head-on edge swaps. This local search has no global optimality or eventual-delivery guarantee. There is no acceleration, battery, sensor noise, uncertain downtime or continuous geometry. Coordinates describe a synthetic warehouse.

### Four policies, one traffic controller

All policies can reassign orders until pickup. They share traffic rules and decision triggers.

| Policy | Selection rule |
| --- | --- |
| Nearest | Repeatedly match the shortest available robot-to-pickup path. Break ties by due time, then robot. |
| Deadline | Assign earliest due work first, breaking ties by priority. Use the nearest available robot for each order. Overdue work remains eligible. |
| Weighted | Maximize a hand-designed additive score for the current batch. Combine feasible priority reward, urgency, age, travel costs and a bonus for retaining an assignment. |
| Rollout | Simulate all three base policies for up to 30 ticks or the remaining shift, using copies of known state. Commit the first assignment only. |

For the weighted policy, let `p` be pickup distance with a one-tick minimum, `d` total trip distance, and `s = due − tick − d`. Reward is zero for negative slack. Otherwise it is `28 × value + max(0, 12 − s)`. Utility adds `min(15, 0.35 × age)` and 3 for retaining the job, then subtracts `1.3 × d + 0.35 × p`. The coefficients are heuristic. With k free robots, considering each robot's k best jobs suffices for this additive objective, since at most k−1 can be occupied by other robots. Three robots make enumeration practical.

Rollout ranks forecasts lexicographically by on-time points, completed jobs, lower flow time, fewer immediate reassignments and fewer moves. Flow time sums elapsed ticks until delivery from the current decision, charging the full forecast horizon for each unfinished job. Exact ties use nearest, then deadline, then weighted. The agent reconsiders the decision at the next trigger. Future actions can therefore differ from the forecast.

### Data and comparisons

[Generation code](../aislepilot/world.py) fixes 18 release times from T0 to T72. Pickup and drop cells are sampled uniformly from 24 pickup cells and three docks. Rush probability is 30%. The deadline adds unobstructed pickup-to-dock distance plus a uniformly sampled 13–27 ticks to the release time. This deliberately tests congestion. The shift ends at T125.

Each seed from 1000 through 1099 generates one order stream. Four conditions reuse that exact stream. Gate closures start at T12 and T54 and last 25 and 22 ticks. Pauses start at T23 and T64 and last 15 and 12 ticks. The affected gate and robot are sampled from their respective populations. The mixed condition combines both.

| Mean on-time points / shift | Clear | Closures | Outages | Mixed |
| --- | ---: | ---: | ---: | ---: |
| Nearest | 15.56 | 14.65 | 12.96 | 12.38 |
| Deadline | 6.72 | 6.06 | 5.31 | 4.82 |
| Weighted | 19.95 | 19.15 | 17.55 | 16.64 |
| Rollout | 20.48 | 19.30 | 17.81 | 16.76 |

A delivery earns its priority value (1 or 3) only if it arrives by the due tick. Late and unfinished deliveries both earn zero. The separate delivered count includes late arrivals. A score advantage is distinct from a throughput gain.

| Rollout relative to | Mean point difference | 95% paired bootstrap interval | Wins / ties / losses |
| --- | ---: | ---: | ---: |
| Nearest | +4.700 | [4.205, 5.210] | 367 / 19 / 14 |
| Deadline | +12.860 | [12.162, 13.543] | 400 / 0 / 0 |
| Weighted | +0.265 | [−0.022, 0.555] | 158 / 110 / 132 |

The bootstrap draws 5,000 samples of 100 seed means with replacement, preserving the four related conditions within each seed. Percentile endpoints use sorted indices 125 and 4,874. These intervals describe variability under this generator. They do not capture distribution shift, alternative warehouse layouts or parameter tuning uncertainty.

**A counterexample.** Run `python -m aislepilot compare --seed 1029`. Weighted scores 21 and rollout 15. Short forecasts cannot value unseen releases, and the agent may replace the policy used in a previous forecast. A larger compute budget offers no guarantee of improvement. In this benchmark weighted is roughly 15× faster by median wall time and close in points.

**Checks and timing.** The simulator validates proposed actions before execution. [Replay audit](../aislepilot/simulation.py) separately checks recorded poses, incident timers, ownership, deliveries, movement and priority scores. The 200,000 figure counts actual transitions across all four policies. Internal planning steps are excluded. Timing includes trace construction and excludes audit, UI, language routing, network and file I/O. The recorded Windows run used CPython 3.14.6. Cache warming and machine load can change timings.

## 2. Language routing

A fixed prompt asks [Qwen3-0.6B](https://huggingface.co/Qwen/Qwen3-0.6B) to choose among inspection, explanation, comparison, closure, pause and rejection. A forward pass scores six single-token labels. A deterministic parser then checks entity and duration for simulated incidents. The keyword baseline shares these checks. No training or external API is involved. [Prompt and validation](../aislepilot/language.py) · [Dataset](../bench/language.json) · [Predictions](../results/language.json)

| Exact call matches out of 6 | Inspect | Explain | Compare | Close | Pause | Reject |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Keywords | 3 | 4 | 2 | 3 | 2 | 6 |
| Qwen + parser | 6 | 5 | 6 | 6 | 5 | 5 |

The 36 authored examples divide evenly across English and Chinese. They include paraphrases and unsupported requests. The rubric checks the final tool and all required arguments, including expected refusals. The model missed a forecast question, rejected a valid Chinese robot outage, and mapped a coffee order to inspection. It is a small development suite with vocabulary overlap with the prompt. It cannot establish general language understanding, adversarial robustness or performance on real operator queries.

Recorded model run used CPU, six PyTorch threads, FP32, PyTorch 2.12.1 and Transformers 5.12.1. Median warm routing time was about 530 ms per request, excluding model loading. The local model stays outside the per-tick motion loop.

## 3. Post-shift recovery

[Case series](../results/recovery.json) selects the earliest missed deadline in each mixed shift, breaking ties by order ID. The agent tries shortening a single robot pause, in increasing order of reduction, testing only events beginning before that deadline. It accepts the first intervention that rescues the order and preserves or improves total points. Each evaluation checks that the prefix before intervention remains identical. A tie in reduction size is resolved by manifest order.

This procedure is exhaustive within its tested class up to a 32-trial default budget. It makes no monotonicity assumption. In seed 1000, reducing the pause by 1, 2 and 3 ticks yields 9, 13 and 10 points respectively. A binary search could miss valid outcomes. A separate budget-exhausted status prevents unsupported claims of impossibility.

A total of 1,055 alternative replays found 17 solutions in 100 cases. The other 83 had no qualifying single-outage reduction. No case hit the budget. This is sensitivity analysis using knowledge of the completed shift. A shorter downtime may be physically infeasible, and retaining total points can still hurt individual orders.

## Reproduction checklist

- `python -m bench.verify --replay` recomputes the table from raw rows, reruns all 1,600 episodes, compares every non-timing field and checks the language and recovery records for consistency.
- `python -m bench.fleet --out .local/repeat` produces fresh CSV and summary files without overwriting the recorded run.
- `python -m bench.recovery` and `python -m bench.language .models/qwen3-0.6b` regenerate their full result files. Install the model extra and run `python -m bench.download` for the latter.
- `python -m bench.browser --model .models/qwen3-0.6b` verifies the optional model integration. Omit the model argument for the no-weights path.
