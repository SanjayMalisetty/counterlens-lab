# Local PostgreSQL experiment

Frozen before the first measurement. Test a single runbook instruction, doubling a reporting API from one to two application workers. Each completed request fetches an account total and compresses a fixed payload. The reference version reads a precomputed balance. A second version recalculates the same balance from ledger entries under a transaction lock. This is a deliberately constructed contention scenario. A fresh repeat of the reference version is the negative control.

Run six closed-loop clients over 48 requests per condition after six warmups. Randomize worker order within each pair. Require all responses to return the correct total and intact payload. Count completed requests, mean database time, p95 latency and throughput. Abort on any error. An isolated disposable local cluster serves synthetic rows. No production connections. The independent variable is worker count, including one connection per worker.

A screening check compares three one-worker measurements for each version against the reference median DB span. Flag a change if the median exceeds twice the original by at least 1 ms. This heuristic is specific to this workload. Closed-loop throughput is an outcome, so the existing offered-rate threshold is inappropriate. Run two staging pairs per version. A runbook passes staging if both yield at least 15% more throughput without over 10% p95 regression. Verify separately with eight new pairs. Use paired throughput percentage changes with a two-sided 95% t interval across eight repeats. Require the lower bound above 15% and median p95 change at most 10% for support. An upper bound below 15% indicates insufficient return. Otherwise leave unresolved. These materiality thresholds are assumptions. Report every arm including failures. Distinct repeats on the same machine are not independent deployments.

## Results

Both runs used PostgreSQL 16.13, a fresh cluster, the same physical machine and the same fixed randomized schedule. The second run was requested after seeing the first inconclusive result. These are descriptive replications. No pooling or selection of the best run. Each run had 69 batches of 48 measured responses. Warmup traffic was excluded. Response checks verify the account total and decompressed payload. The cluster uses a private temporary Unix socket and is stopped after collection. The HTTP server binds to loopback. API and clients are in the same process, PostgreSQL is separate.

| Run | Condition | DB ms | Staging | Throughput change (95% interval) | Median p95 change | Held-out conclusion |
|---|---|---:|---|---|---:|---|
| 1 | Original | 0.078 | Pass | +75.4% [70.7, 80.1] | −36.2% | Supported |
| 1 | Unchanged | 0.102 | Pass | +78.7% [74.4, 83.0] | −38.8% | Supported |
| 1 | Recompute | 13.898 | Review | +10.8% [4.6, 17.0] | −5.7% | Unresolved |
| 2 | Original | 0.078 | Pass | +80.4% [74.0, 86.7] | −35.1% | Supported |
| 2 | Unchanged | 0.076 | Pass | +84.6% [78.7, 90.4] | −44.8% | Supported |
| 2 | Recompute | 12.907 | Review | +9.5% [4.4, 14.6] | −3.0% | Below target |

Both screens flagged only the changed query. Doubling workers still helped on average. The evidence concerns the size of the benefit. No harmful scaling event or dollar saving was established. All conditions were measured to permit verification, so no actual trials were skipped. The read pattern, lock and scan change together. Attribution to just one mechanism would require an ablation. Six clients, a fixed report size, a single contentious account and short bursts limit external validity. Consecutive timings can be correlated. The DB screen is a simple rule, not a demonstration of ML superiority.

[First measurements](../results/live/run01/measurements.jsonl) · [Repeat measurements](../results/live/run02/measurements.jsonl)

## Run again

Requires a non-root account, PostgreSQL 16 tools on PATH, the project virtual environment and permission to use loopback and local shared memory. No existing database is required. Do not point the test at production. Run from the project root.

```sh
.venv/bin/python -m pip install -r requirements-live.txt
sh demo/run_live.sh
```

Open the printed file after the server stops. Its PostgreSQL tab uses the fresh measurements. Other tabs retain historical data. For presentations keep the recorded HTML as a clearly labeled fallback. The demo file is a report, not a live server. A failed run must not be presented as completed. Preserve the log and investigate before rerunning.
