# When perfect replay gives opposite answers

**Identifying the sign of a fleet intervention under hidden routing preferences**

Technical report · controlled simulation · code and results in this repository · no peer review

[Interactive examples](simulation-lab.html) · [Evaluation plan](twins-protocol.md) · [Per-case logs](../results/twins) · [中文解释](twins.zh.md)

## Abstract

A replay can reproduce every recorded position and delivery while answering a what-if question incorrectly. We study this failure in a three-robot simulator whose local controllers have unknown preferences between equal-cost moves. We extract pairwise order constraints from **jointly feasible** alternatives, enumerate distinct intervention paths, and return extremal witnesses. On 1,000 weighted-dispatch histories, the sign of preventing one pause is ambiguous in 108 cases. In 36 of them compatible controllers predict both a gain and a loss. Two or fewer noiseless comparator tests settle 107 of the 108 sampled cases. An information-gain baseline settles 106. The difference is small. A follow-up experiment with a logged firmware update factors the joint controller space into path-dependent rectangles. In an independent 1,000-case simulation the method determines 796 signs correctly and abstains on 204. These statements are conditional on the specified deterministic model family.

## 1. Question and relation to prior work

An operator proposes prioritizing a particular outage for maintenance. Would preventing it have improved deadline-weighted delivery points? The analyst knows the dispatcher and warehouse rules, sees synchronous positions, assignments and events, and lacks the low-level rule for breaking ties. This is a deliberately narrow test of whether one observed history identifies one intervention effect.

| Established work | Relation to this implementation |
| --- | --- |
| [Robust Multi-agent Counterfactual Prediction](https://arxiv.org/abs/1904.02235) studies outcome bounds consistent with multi-agent behavior. | We condition on a deterministic execution trace and enumerate a finite family of local routing orders. |
| [Robust Counterfactual Inference in Markov Decision Processes](https://arxiv.org/abs/2502.13731) bounds counterfactual transitions across compatible causal models. | Our hidden variables are persistent permutations. Treating consecutive ties as independent choices would allow impossible paths. |
| [Why Not This MAPF Plan Instead?](https://openreview.net/references/pdf?id=oCQercv-v) studies changes to maps that explain alternative paths. | The map here stays fixed. The unresolved quantity is the consequence of one intervention under unknown controller preferences. |
| [Asking the Right Questions](https://arxiv.org/abs/1912.12613) learns interpretable models of agents via queries. [EC²](https://proceedings.neurips.cc/paper_files/paper/2010/hash/1e6e0a04d20f50967c64dac2d639a577-Abstract.html) studies active determination of decision classes. | Our classes are three possible signs. We can enumerate every two-test decision tree for this small problem. |

The engineering contribution is a trace-to-constraint implementation for this backtracking controller, its exact replay partition and an extension across a recorded version boundary. The scientific result is a set of falsifiable measurements of ambiguity and its persistence. We do not claim priority for partial identification, preference learning, decision trees, or active testing.

## 2. Setup and information boundary

The [base simulator](evaluation.md) has three robots and 18 released orders per shift. Shipping an ordinary or rush order on time earns 1 or 3 points. The horizon is 125 synchronous moves. Mixed incidents include a robot pause starting at T23 lasting 15 moves. We remove only that pause, preserving all other events and releases. We replan in both histories. We never feed the dispatcher future events.

The primary response is the score difference **through T60**. Stopping the log at T60 does not truncate the online dispatcher's planning horizon. A separate T125 endpoint measures the final shift. The passive-information comparator conditions on more factual evidence through T125 while keeping the score query at T60.

Let θ specify one fixed order of E, S, W, N for each of three robots. There are (4!)³ = 13,824 profiles. An order only resolves ties after shortest-path distance and the wait preference. The priority of robots and feasibility rules are known. In rollout experiments the high-level forecaster always uses its nominal local controller. The actual execution uses θ. These two roles are separated in [simulation.py](../aislepilot/simulation.py).

Let L be the observed log, F the original scenario and F′ the scenario without the first pause. Write Y for cumulative points at the endpoint and H for the full recorded history.

```text
V(L)  = { θ | H(F,θ) = L }
Δ(θ)  = Y(F′,θ) − Y(F,θ)
S(L)  = { sign Δ(θ) | θ in V(L) }
```

If V is empty, reject the model or log. If S has one element, return that sign. Otherwise return the disagreement and two profiles attaining the smallest and largest change. Equality with zero is its own category. Opposite strict signs require min Δ < 0 < max Δ. A determined sign need not identify the exact magnitude.

The hidden profile is drawn separately from order generation. The auditor receives the log. The benchmark alone uses the sampled profile to compute the true paired outcome and to answer simulated comparator tests. A seed reconstructs our public test fixture. It is never converted into a firmware guess by the inference procedure.

## 3. Method

### Proposition 1 · Extracting an exact consistency set

The joint planner searches robots in a known order. For robot i, hold the logged actions of higher-priority robots fixed. Call an alternative feasible if some legal completion exists for the remaining robots.

1. Reject illegal observed joint moves, or an observed action dominated by a feasible alternative of strictly better primary rank.
2. For every feasible alternative of equal primary rank, require the observed direction to precede that alternative in robot i's permutation.
3. Intersect these constraints across robots and time. Also reproduce the dispatch state and audit the trace.

**Proof.** A feasible alternative that ranks earlier would have caused depth-first search to return before reaching the logged action. This proves necessity. Conversely, assume the conditions hold. At the first robot, no earlier action has a completion and the logged suffix supplies a completion for the recorded action. Apply the same argument inductively after fixing each robot. This yields the full joint move. Given the same initial state and exogenous events, the deterministic state transition and dispatcher yield the same next state. Induction over time yields the recorded history. The procedure uses no unknown preference when checking existence of a completion. Search order may change which completion is found, but cannot change existence. ∎

Ignoring feasibility would falsely infer preferences for directions that were forced by collisions. Considering ties independently at each tick would admit controllers whose priorities change during execution. The [implementation](../aislepilot/twins.py) uses bit sets for all 18 possible pair comparisons and their complements.

### Proposition 2 · One replay per distinct path

Start with the remaining set R = V(L). Pick a representative in R and simulate F′. Applying Proposition 1 to the resulting path gives its entire class C. Record the change for R ∩ C and remove that intersection. Repeat until R is empty.

**Proof.** The representative belongs to the intersection, giving progress. Every member generates the same alternative log and score. Classes of distinct deterministic logs are disjoint. Therefore the loop visits each distinct alternative path exactly once. The minimum and maximum are attained by executable representatives. ∎

If M feasible profiles yield K paths, intervention replay count falls from M to K. The benefit depends on K being small. Constraint extraction adds work per transition and the bit set still grows exponentially with fleet size. The fixed three-robot joint search has at most 125 action combinations per step.

### Active evidence under a test budget

A simulated comparator answers which of two equally ranked directions one robot prefers. It is a noiseless test of a stored permutation. One call costs one unit. With a uniform profile prior, the best possible number of profiles that reach a unanimous leaf satisfies

```text
C(V, b) = |V|                                      if V is unanimous
        = 0                                        if b = 0 and V is mixed
        = max_q [ C(V_yes, b−1) + C(V_no, b−1) ]  otherwise
```

Only nontrivial splits are considered. The child sets partition V. Conditioning on the first test and optimizing each child independently proves the recurrence by induction. [The implementation](../aislepilot/probes.py) evaluates it for budgets zero through two. Ties prefer immediate resolution, then lower expected remaining cross-class edge count, then fixed query order. The objective rewards a determined sign even when many profiles remain.

All policies stop at unanimity. Balanced splits try to halve the remaining profile mass. Information gain minimizes expected sign entropy. The EC² implementation minimizes the expected count of surviving different-sign pairs under uniform weights. Myopic maximizes immediate certified mass and breaks ties with EC². Optimality is specific to the finite test menu, noiseless answers, budget and prior.

## 4. Results

The [experiment plan](twins-protocol.md) was committed locally as `83be952` before the full benchmark. Development and smoke tests preceded it. This is not third-party preregistration. The later two-version method was developed after inspecting the stress failures.

| Fixed controller, T60 | Logs | Sign unclear | Strict reversal | Wrong modal sign | Resolved by waiting | Resolved by ≤2 tests |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Weighted | 1,000 | 108 | 36 | 39 | 69 / 108 | 107 / 108 |
| Nearest | 300 | 40 | 7 | 10 | 28 / 40 | 40 / 40 |
| Rollout | 100 | 9 | 1 | 5 | 4 / 9 | 9 / 9 |

The modal sign guesses the largest compatible class, preferring flat, gain and then loss on ties. The passive comparator and active tests consume different resources. Waiting incurs 65 extra factual transitions, while two tests require access to a diagnostic interface. We make no cost-equivalence claim.

At T125, weighted dispatch still has **97 ambiguous histories including 44 strict reversals**. These counts answer the full-shift question. An earlier effect can vanish or reverse as later orders arrive. [All three policies and both horizons](../results/twins/report.json)

### Four baselines on the 108 ambiguous weighted histories

| Strategy | Resolved on sampled profiles | Mean exact coverage | Gap to depth two, percentage points [95% interval] |
| --- | ---: | ---: | ---: |
| Balanced | 43 | 37.85% | 58.19 [50.97, 65.42] |
| EC² | 100 | 90.73% | 5.32 [2.12, 9.17] |
| Myopic | 104 | 94.71% | 1.33 [0.00, 3.06] |
| Sign information gain | 106 | 95.55% | 0.49 [0.00, 1.30] |
| Depth two | 107 | 96.04% | — |

**Two denominators matter.** One hidden profile was realized in each log, giving 107/108 observed resolutions. Exact coverage averages the certified fraction of all compatible profiles within each ambiguous log, giving 96.04%. The optimal tree resolves **all** compatible profiles on 93 of the 108 logs. One test alone resolves 83 sampled profiles. Seed 20672 remains unresolved after two tests. All issued in-family signs were checked against separate direct simulations.

Intervals use 5,000 paired bootstrap resamples of ambiguous seeds with replacement, statistic equal to the mean within-log difference in exact coverage. They condition on this workload generator. Gaps cannot be negative under this optimization objective, so the interval is descriptive. The results give little reason to prefer the two-step rule over sign information gain on average. The main result is identifying where one replay could be misleading.

### Computational check

- Weighted T60 histories contained 96,321 compatible profiles in total and 5,137 distinct intervention paths. The method avoided 94.67% of counterfactual replays relative to running every surviving profile. This is a count comparison.
- The first 24 primary logs gave identical per-profile score changes for 3,127 direct replays and 145 grouped paths. The recorded run took 4.87 s for those direct counterfactuals versus 0.43 s for grouping including factual identification. These cumulative timings are machine-dependent and exclude active test selection.
- An independent Cartesian joint-move implementation tested all 13,824 profiles on development seed 8. It found the same 60 survivors and changes. It shares the grid, primary option ranks, dispatcher and simulator. [Exhaustive results](../results/twins/exhaustive.json)

## 5. Why controller updates matter

The fixed-profile assumption is falsifiable. At T30, independently redraw the local orders in both paired worlds. On the primary stress cohort, a fixed-order analysis rejects 740 logs as inconsistent, leaves 34 ambiguous, returns 221 correct signs and **five incorrect unanimous signs**.

**Example 20845.** All four compatible fixed profiles predict −2. The switched simulator gives +1. An analyst who knows that a switch happened at T30 obtains 25,920 compatible old/new pairs and two intervention paths with changes −2 and +1. The correct response is to abstain.

### Proposition 3 · Factorization at a known update

Conditioned on the full factual path, all states at the boundary are fixed and neither epoch has private memory beyond the logged deterministic state. The old and new permutations vary independently. Therefore the factual feasible set is V_old × V_new. In the counterfactual the boundary state can change. Partition V_old by intervention prefix and then partition V_new **separately for each prefix**, starting from its induced state. Proposition 2 applies within each stage. The resulting rectangles are disjoint and cover the whole feasible product. Pairing one universal suffix with every prefix would generally be wrong. [Implementation](../aislepilot/epochs.py)

| T30 switch, T60 target | Compatible pairs summed over logs | Paths | Correct determined / logs | Still unclear if current profile fully known |
| --- | ---: | ---: | ---: | ---: |
| Stress, seeds 20000–20999 | 355,167,476 | 22,059 | 793 / 1,000 | 73 |
| Replication, seeds 30000–30999 | 324,677,658 | 23,008 | 796 / 1,000 | 55 |

The two-version model abstains on all seven cases where the fixed model issued a wrong sign across these cohorts. It also relinquishes some correct answers. In replication, 19 of the 221 correct fixed-model decisions become ambiguous. No universal error bound follows from this synthetic experiment. The last column holds the actual new permutation fixed while allowing every compatible old one. More tests of today's controller alone cannot resolve those cases. Retaining versioned configuration history can matter more than asking further questions. [Raw replication rows](../results/twins/replication.csv)

## 6. What would invalidate these conclusions?

Unknown switch times, noisy or missing telemetry, nonstationary preferences, latent controller memory and continuous dynamics can invalidate the certificates. A known simulator where the actual preference order is recorded needs only one replay. A system with no comparator access must report unresolved cases. The experiments use one layout, three robots, one synthetic task generator and a single intervention family. No physical deployment or benchmark against real vendor controllers is claimed. Stronger external evidence would require a second controller implementation with redacted configurations, independent maps and an evaluation of the actual cost and fidelity of probes.

## Reproduction

From the repository root using Python 3.11+ the following writes new results to a separate directory. Use an unused filename with the log export option.

```bash
python -m aislepilot.evidence --seed 8
python -m aislepilot.evidence --seed 20672
python -m aislepilot.evidence --seed 20845 --simulate-switch 30
python -m aislepilot.evidence --seed 20845 --simulate-switch 30 --update 30
python -m bench.check_twins
python -m bench.exhaustive
python -m bench.twins --workers 4 --out .local/repeat
python -m bench.epochs --workers 4 --out .local/repeat
```

`python -m aislepilot.evidence --log trace.json` accepts a raw simulator export for a shift containing a pause. The twin viewer downloads a compact evidence summary, distinct from the original full shift log. Rebuild the offline viewer with `python -m bench.demo`. The [CSV files](../results/twins) include simulated ground truth solely for evaluation. Inference reads the factual log and known structural assumptions.
