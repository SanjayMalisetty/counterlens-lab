"""Deterministic resampling of a public demand series for the local HTTP lab."""

import csv
from datetime import datetime
from hashlib import sha256
import json
from pathlib import Path
import random
from statistics import mean

DIGEST = "74c26574a01ca9fb89dddb5021e2e13c3a93eb25dc640438a9acb1ceb00f1021"
PATHS = ("reference", "lock", "scan", "recompute")


def schedule(rows):
    times = [datetime.fromisoformat(r["timestamp"]) for r in rows]
    offsets = [(t - times[0]).total_seconds() for t in times]
    counts = [int(float(r["value"])) for r in rows]
    total = sum(counts)
    size = round(total / 300)
    arrivals = []
    seen = 0
    for offset, count in zip(offsets, counts, strict=True):
        while len(arrivals) < size:
            target = (len(arrivals) + 0.5) * total / size
            if target >= seen + count:
                break
            arrivals.append(
                0.3 * (offset + 300 * (target - seen) / count) / (offsets[-1] + 300)
            )
        seen += count
    return arrivals


def main():
    from live_postgres import cluster, measure
    import argparse

    parser = argparse.ArgumentParser()
    parser.add_argument("output", type=Path)
    out = parser.parse_args().output
    path = Path("private/trace/elb.csv")
    if sha256(path.read_bytes()).hexdigest() != DIGEST:
        raise ValueError("Unexpected input checksum")
    rows = list(csv.DictReader(path.read_text().splitlines()))
    if len(rows) != 4032:
        raise ValueError("Incomplete trace")
    rng = random.Random(821)
    with cluster() as (params, version), out.open("x") as log:
        for b in range(14):
            times = schedule(rows[288 * b : 288 * (b + 1)])
            for path in rng.sample(PATHS, 4):
                for w in rng.sample([1, 2], 2):
                    row = measure(params, path, w, times)
                    print(
                        json.dumps(
                            dict(
                                block=b,
                                path=path,
                                postgres=version,
                                offsets=times,
                                within_100ms=mean(t <= 100 for t, _ in row["samples"]),
                                **row,
                            )
                        ),
                        file=log,
                        flush=True,
                    )
            print("Completed block", b, flush=True)


if __name__ == "__main__":
    main()
