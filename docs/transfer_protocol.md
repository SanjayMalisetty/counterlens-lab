# Does an old scaling result transfer across a release?

## Design fixed before the first trace-driven run

Data source [Numenta NAB AWS CloudWatch ELB count](https://github.com/numenta/NAB/blob/master/data/realAWSCloudwatch/elb_request_count_8c0756.csv), [data description](https://github.com/numenta/NAB/blob/master/data/README.md). SHA-256 74c26574a01ca9fb89dddb5021e2e13c3a93eb25dc640438a9acb1ceb00f1021. Keep the original outside version control. Use every row in recorded order. Split into 14 blocks of 288 observations. Preserve timestamp gaps. Divide counts by 300, round total to nearest whole request, use cumulative count quantiles to distribute those requests through each block, assume uniform arrival within each five-minute bin. Compress time to 0.30 seconds per block. This is a local stress workload using historical demand shapes, not original arrival rates, original code, or customer scaling outcomes.

Randomize the four SQL paths (saved balance, row lock + saved balance, sum, row lock + sum) and worker order per block with seed 821. Same report output, DB size and payload. Compare one vs two workers, one local PostgreSQL session per worker. Six HTTP clients, including client queue delay in schedule-to-response latency. Outcome = percent reduction in p95 latency when doubling workers. Require at least 15% reduction and no incorrect responses. Report throughput, 100 ms attainment and DB time separately. Development uses the first four blocks. Final scoring uses the remaining ten. No choosing examples, budgets or thresholds from the final blocks.

Primary endpoint is erosion of the original scaling benefit, measured as the paired difference in p95 reductions between original and locked sum at the same load. Report two-sided 95% paired t intervals across the ten later blocks, interpreted descriptively due to temporal dependence. Flag material erosion if lower endpoint >15 percentage points. Separately support scaling only if lower bound on reduction exceeds 15%, mark below target if upper bound <15%, otherwise unresolved. Report all variants.

Test whether selective checking earns its complexity. On development blocks compare every variant against the reference. Always reuse, always retest, flag any query change, flag DB time if median exceeds twice reference with at least 1 ms increase, and flag both scan and lock together (pre-existing engineering knowledge). When flagged run both worker counts on four blocks and use mean effect >15%, otherwise reuse original development decision. Score wrong advice on individual held-out blocks, missed beneficial actions, unnecessary scaling and average regret in percentage points relative to 15%. Report number of non-reference paired tests. A useful selector must reduce extra pairs by at least 30% vs full testing without more errors or higher regret and beat the simplest equally cheap alternative. All outcomes are collected for audit. No actual saved spend. No training on these cases.

## What happened

[Raw batches](../results/transfer/measurements.jsonl) · [Complete report](../results/transfer/summary.json) · [CSV of paired p95 measurements](../results/transfer/example.csv)

The 4,032 observations spanned April 10–24, 2014 with eight ten-minute gaps between consecutive records. The replay uses elapsed timestamps within blocks and starts a new clock per block. There were 112 randomized batches and 6,656 validated HTTP responses excluding warmups. Timing includes client queueing from scheduled arrival. Throughput uses wall time including drain. The source has aggregate counts only. No evidence here identifies the original application, code, release changes or interventions. The time and volume compression, uniform intra-bin arrivals and closed client pool are experimental choices. Only the demand shape comes from AWS. Raw series stays local. See the [NAB project](https://github.com/numenta/NAB) before reuse or distribution.

| SQL path | Mean p95 reduction and 95% interval | Mean block share within 100 ms, 1 → 2 workers | Decision |
|---|---|---|---|
| Saved balance | 2.64% [−8.45, 13.74] | 100% → 100% | Below target |
| Row lock only | −10.14% [−67.73, 47.45] | 100% → 100% | Unresolved |
| Scan only | 67.57% [61.35, 73.78] | 15.69% → 57.70% | Supported |
| Lock and scan | 15.64% [10.76, 20.51] | 17.20% → 23.92% | Unresolved |

The primary hypothesis of a material loss versus the saved balance failed. Estimated loss was −12.99 points [−24.36, −1.63]. The original query already met the absolute latency goal in every recorded request. At this load it had little to gain. Earlier closed-loop throughput improvements do not predict scheduled p95 effects. Block 8 in the lock-only variant showed about −228% reduction. It is retained. A ratio of small latencies can be volatile. The estimate averages per-block ratios rather than dividing pooled mean latencies.

An exploratory observation is that single-worker mean DB times were similar for scanning with and without a lock (12.78 and 13.22 ms), yet the scaling benefits differed by about 52 points. The API has one transaction per request and a single hot account. This is a reason to test synchronization and workload explicitly. It does not establish a general lock detector. The large relative improvement for scan alone still left many requests slower than 100 ms.

| Selection rule | Extra development pairs | Wrong decisions / 30 | Mean regret, points |
|---|---:|---:|---:|
| Reuse | 0 | 18 | 21.25 |
| Full retest | 12 | 8 | 3.73 |
| Any SQL change | 12 | 8 | 3.73 |
| DB time | 8 | 8 | 3.73 |
| Lock plus scan only | 4 | 18 | 21.25 |

The DB time heuristic matched full testing on this run. It is itself an ordinary engineering rule. There is no demonstrated proprietary advantage. The four two-worker runs omitted for lock-only are a potential reduction of four of twelve extra pairs. Where the one-worker screening runs are already available, those are four actual incremental batches, not eight. All variants ran. Common measurements, test setup and review labor are excluded. No cost reduction was measured. Decisions use early blocks only. The later interval-based audit has different semantics from the point-based development decision. A missed gain in one later block does not imply a statistically supported release-wide gain.

## Use on independent measurements

The CLI is a read-only reviewer. Use one CSV per release pair with exactly ten matched blocks and a header like the example. Within each block use the same workload, response definition, time window and hardware across four cells. Record p95 in ms at one and two workers on the old and new revisions, plus total errors across the four runs. Randomize order and verify equivalent response contents. Do not feed in ten percentiles from one request batch. The tool checks structure, uniqueness and values but cannot prove correct collection. The input hash identifies the supplied file, without authenticating it.

```sh
export PYTHONPATH=src
.venv/bin/python -m counterlens.transfer results/transfer/example.csv
.venv/bin/python -m counterlens.transfer --lab results/transfer/measurements.jsonl
```

With --gate the exit status is 0 for supported, 1 for below target and 2 for invalid or unresolved evidence. The example returns 2. A positive result only addresses relative latency under the tested conditions. It does not establish an absolute SLO, cost efficiency or release safety. Keep manual approval.

For a new laboratory run install the [local requirements](live_protocol.md), then use a new path. The collector checks the input digest and refuses to overwrite results.

```sh
mkdir -p private/trace
curl -fsSL https://raw.githubusercontent.com/numenta/NAB/master/data/realAWSCloudwatch/elb_request_count_8c0756.csv -o private/trace/elb.csv
.venv/bin/python experiments/trace_replay.py private/replay.jsonl
PYTHONPATH=src .venv/bin/python -m counterlens.transfer --lab private/replay.jsonl
```

## Release verification replay

A separate run on December 17, 2026 completed the same 112 batches and 6,656 scheduled requests. [Raw replay](../results/replication/measurements.jsonl) · [Recomputed summary](../results/replication/summary.json)

| SQL path | Mean reduction | Descriptive 95% interval | Decision |
|---|---:|---:|---|
| Saved balance | −11.90% | −39.95 to 16.14% | Unresolved |
| Lock only | −260.07% | −845.61 to 325.47% | Unresolved |
| Scan only | 61.73% | 53.24 to 70.21% | Supported |
| Lock and scan | 10.89% | 0.42 to 21.37% | Unresolved |

The lock-only estimate is extremely unstable. Retaining the complete replay shows why a single ratio on a short workload is a poor basis for a deployment decision. The saved-balance decision also changed. The report keeps the original run separate and does not pool the two runs.
