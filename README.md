# CounterLens Lab

**Does doubling API workers still improve latency after a SQL change?** CounterLens runs a local HTTP service against PostgreSQL, replays matched workloads and measures how much a second worker helps. You can also review your own benchmark CSV with the standard-library Python CLI.

[Download the standalone report](https://raw.githubusercontent.com/SanjayMalisetty/counterlens-lab/main/demo/CounterLens.html) · [Experiment design](docs/transfer_protocol.md) · [Raw measurements](results/transfer/measurements.jsonl) · [Collector](experiments/live_postgres.py)

Save the report as HTML and open it locally. Switch SQL paths, inspect the ten paired measurements or download them as CSV. The second tab shows a separate throughput experiment.

![Interval plot of p95 reductions. Only scan alone clears the 15 percent threshold.](demo/effects.svg)

## What happened

With a scan alone, the second worker reduced p95 latency by **67.57%** on average. With a row lock around the scan, the estimate was **15.64%**. Its interval ran from **10.76% to 20.51%**, leaving the 15% target unresolved. The saved-balance query already returned every measured response within 100 ms.

A [fresh replay](docs/transfer_protocol.md#release-verification-replay) also supported scan alone and left lock plus scan unresolved. The saved-balance verdict changed, and lock-only results were highly variable.
The original hypothesis predicted a large loss of scaling benefit relative to the saved balance. The data did not support that prediction. The [full analysis](docs/transfer_protocol.md) retains the outlier and all four variants.

## Try it in a minute

From the repository root with Python 3.11 or later, run the following commands. Reviewing recorded data needs no database, credentials or package installation.

```sh
export PYTHONPATH=src
python3 -m counterlens.transfer results/transfer/example.csv
python3 -m counterlens.transfer --lab results/transfer/measurements.jsonl
```

For your own data, follow [the sample layout](results/transfer/example.csv). Supply ten distinct matched workload blocks with four p95 values in milliseconds per block and zero errors. The reviewer computes each reduction as 100 × (1 − two-worker latency / one-worker latency). It compares the resulting means and paired differences across releases.

Add `--gate` to return 0 when the entire new-release interval exceeds 15%, 1 when it is below 15%, or 2 for unresolved or invalid evidence. The example intentionally returns 2 in gate mode. Invalid inputs produce an error on stderr. Valid reports include a SHA-256 fingerprint.

## How the experiment works

1. [Build a schedule](experiments/trace_replay.py) from 4,032 historical AWS load balancer counts. Compress each day's demand into a short burst.
2. Start a temporary PostgreSQL cluster and a loopback HTTP service. Randomize the order of four SQL paths and two worker counts within each of 14 blocks. Check the returned report contents.
3. Separate four development blocks from ten validation blocks. [Verify the 112 batches](src/counterlens/transfer.py) against their request samples and compare identical schedules. The recorded replay contains 6,656 completed requests.

Only the demand shape came from AWS. All latencies were measured locally. The descriptive 95% t intervals use blocks as units. Adjacent blocks can be correlated. The CLI cannot verify that an external CSV came from a fair experiment. A positive verdict alone cannot establish an SLO or justify deployment.

## Reproduce and test

```sh
python3 -m venv .venv
.venv/bin/python -m pip install '.[test]'
.venv/bin/python -m pytest -q
.venv/bin/python demo/build.py
node demo/check.mjs
```

Node 22+ runs the report checks. To collect fresh measurements, follow the [PostgreSQL setup and throughput protocol](docs/live_protocol.md) or [scheduled replay instructions](docs/transfer_protocol.md). The two experiments use different endpoints and workloads. Fresh timings will vary.
