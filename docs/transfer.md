# Does a proximity verdict survive a change of tracker?

An exploratory replication on two software trackers observing the same robot soccer matches. This study evaluates reproducibility of an inference. Neither tracker supplies collision labels.

## A case worth inspecting

In game 3, the five-second interval starting at 25.5 s put Y3 and Y4 on opposite sides of an illustrative 0.30 m threshold. The minimum for ER-FORCE was 0.301493 m near 27.04629 s. TIGERs reported 0.296858 m at 25.525 s, the first instant in our common analysis interval. Both streams individually changed verdict under the allowed relative shifts. The two minima also occurred at different times.

A follow-up check trimmed 50 ms from both ends of the window. The minima became 0.301493 and 0.302351 m. The discrepancy disappeared. Changing a window changes the estimand. This observation identifies a reason to inspect the edge frames before attributing a discrepancy to a tracker. It cannot establish which tracker is correct or whether the robots touched.

![Two-source replay and window sensitivity](dual.png)

## Reproduce

Use Python 3.11+ and Node.js 20+ from the repository root.

```bash
python -m pip install -e ".[transfer]"
python -m bench.robocup --download
node bench/transfer.cjs
python -m bench.verify_transfer
```

The first run downloads exactly 16 MiB from the start of each of three gzip files and verifies the compressed prefixes against pinned SHA-256 digests. Omit `--download` for cached data. The prefixes, CSVs and optional browser example are under the ignored `.local/` directory. The game data come from the [league's published mirrors](https://ssl.robocup.org/collected-data/) via [TIGERs Public](https://seafile.tigers-mannheim.de/d/e85851d9bc9944bf95bb/). See [the three filenames and calibration statistics](../results/transfer/ingest.json).

Open [the offline page](twin-lab.html), choose **双源复核 → 复现 RoboCup 第三场** and select the first item. For manual replication set ER-FORCE as the primary CSV and TIGERs as the secondary CSV, enter 10.5 as the start, keep 0.30 m and choose 100%. The UI uses complete windows available from the supplied start. The benchmark fixes 36 windows per match. The [MCP interface](mcp.md) also accepts small paired CSV excerpts.

## Data and decisions

1. Take the first three chronological group-phase files listed under 2024 Division B. These are excerpts of matches involving ITAndroids, Delft Mercurians, A-Team, Ri-one and RoboFEI. This sample is restricted to one tournament and includes returning teams. It provides a second domain alongside the [UTIAS indoor study](field.zh.md). No UTIAS trajectories participate in this comparison.
2. Read version 1 [SSL logs](https://ssl.robocup.org/game-logs/) and message type 5 using a minimal Protobuf descriptor consistent with the pinned [wrapper](https://github.com/RoboCup-SSL/ssl-vision/blob/5321d7bd995e7cc584d1b1937818e3f5ea2c9fae/src/shared/proto/messages_robocup_ssl_wrapper_tracked.proto) and [tracked-frame schema](https://github.com/RoboCup-SSL/ssl-vision/blob/5321d7bd995e7cc584d1b1937818e3f5ea2c9fae/src/shared/proto/messages_robocup_ssl_detection_tracked.proto). Use team color and numeric robot ID. Keep the first publication per source timestamp rounded to a microsecond. Later revisions are discarded. Both trackers may share observations and errors.
3. Fit a constant time translation per stream using the median of receiver time minus native frame time over the first 10 seconds. One stream differs from the receiver clock by approximately 536 seconds. This translation absorbs processing latency as well as clock error. Post-calibration p95 residuals reach about 13 ms. They are diagnostics, not worst-case bounds. The algorithm does not correct variable latency, drift or identity swaps.
4. Analyze non-overlapping 5 s windows beginning at 10.5 s and ending at 190.5 s. Require both tracks to cover the complete window with no gap over 0.2 s. Exclude invalid primary windows. If the secondary stream fails coverage, mark that request missing. Interpolate positions linearly, keep a 25 ms guard at each edge and test symmetric relative clock offsets up to ±50 ms within each source, with zero assumed position error and at most nine probes per pair per source. This stress range is distinct from the calibration translation between sources.
5. Freeze a priority queue using only the primary stream. Rank by absolute difference between its zero-offset minimum and the distance threshold. The operational tool compares only the top fraction, rounded up per match. Both files are read and parsed. The budget counts requested pair-windows, not bytes, compute time or network requests. The benchmark runs all requests separately to score each prefix. A missing result consumes a request.
6. Count zero-offset label disagreements. Separately count cases where both sources give opposing stable decisions over all allowed offsets. A label disagreement triggers three additional nominal checks inside the same requested window, trimming 50, 100 and 250 ms from each edge. This exploratory diagnostic was added after inspecting the first discrepancy. It is not a pre-registered hypothesis.

## Results

| Match excerpt | ER-FORCE / TIGERs rows | Eligible / excluded primary pair-windows | Zero-offset disagreements at 0.30 m | Opposing stable decisions | Unresolved in at least one stream |
| --- | ---: | ---: | ---: | ---: | ---: |
| 1 | 137,584 / 96,413 | 821 / 187 | 0 | 0 | 2 |
| 2 | 217,041 / 121,004 | 2,365 / 11 | 0 | 0 | 1 |
| 3 | 199,100 / 112,167 | 1,980 / 0 | 1 | 0 | 2 |
| Total | 883,309 combined | 5,166 / 198 | 1 | 0 | 5 |

At a nominal 1% review fraction, rounding requests up per game yields 9 + 24 + 20 = 53 reviews. A pure distance-to-threshold ranking and an uncertainty-first ranking with that tie-break both found the one disagreement. Ranking by smallest distance or by time missed it. Uniform random sampling would find an expected 20/1,980 of one disagreement. With only one positive example the policy comparison cannot support a general superiority claim.

The threshold changes the picture. At 0.20 m the two sources disagree twice. At 0.50 m both discrepancies in game 1 escape the 1% boundary ranking. A review queue that focuses only on borderline cases can miss large tracker differences. When the direction is reversed, game 1 has 173 requested windows missing usable ER-FORCE evidence. We retain that asymmetry. See [all thresholds, both directions, both budgets and follow-up checks](../results/transfer/summary.json) and [the primary per-window results](../results/transfer/cases.csv).

### Independent numerical check

[NumPy verification](../bench/verify_transfer.py) reconstructs coverage and interpolates on merged breakpoints, then uses triangle altitudes and endpoint distances. The browser implementation projects the origin onto a relative segment. On 10,332 nominal minima, the largest absolute discrepancy was below 2 × 10⁻¹⁴ m. Across 51,660 checks at five offsets including zero, all values fell within the reported envelopes to tolerance 10⁻⁸ m. Both implementations start from the same converted CSVs and modeling assumptions. This check cannot detect a shared timestamp or input error. CI recounts the published aggregates without fetching recordings. The full verifier is an explicit local replication step.

As a post-hoc threshold sensitivity check, integrate disagreement over threshold R from 0.20 to 0.50 m. For nominal minima a and b this is the length of the intersection of [min(a,b), max(a,b)) with that range. 194 windows have positive width. Using the gap between disjoint conservative distance envelopes yields a lower bound on the width for which opposite verdicts persist under all modeled offsets. That bound was zero for every window. Overlapping bounds do not rule out stronger findings with a tighter solver. [Numerical checks and widths](../results/transfer/verification.json)

## Research boundary

[Momtaz et al., ICCPS 2023](https://doi.org/10.1145/3576841.3585937) already study monitoring continuous signals under partial synchrony. [Andreychuk et al., Artificial Intelligence 2022](https://surynek.net/publications/files/Yakovlev-Andreychuk-Surynek-Atzmon-Stern_MAPF-Continuous-Time_AIJ-2022.pdf) discuss continuous-time conflicts and unsafe intervals. The contribution here is a reproducible audit workflow and a small empirical failure analysis. We make no priority claim for clock bounds or continuous proximity detection.

A stronger study would specify the review budget and loss before data collection, hold out whole tournaments or sites, adjudicate contested episodes using independent synchronized video or motion capture, and compare the current policy with random, boundary, temporal-diversity and uncertainty-based selection. Report missing coverage, error among accepted verdicts and review cost per independently confirmed error. Analyze variation by match or site, since consecutive windows share robots. A useful falsifier is failure to improve confirmed error discovery over simple threshold ranking at equal review cost.
