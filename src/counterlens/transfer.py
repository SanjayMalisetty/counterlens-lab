"""Audit how much a scaling intervention's measured value changes across releases."""

import argparse
import csv
from hashlib import sha256
import json
from math import isfinite, sqrt
from pathlib import Path
from statistics import mean, stdev, median
import sys

PATHS = ("reference", "lock", "scan", "recompute")
TARGET = 15.0


def interval(values):
    if len(values) != 10 or not all(map(isfinite, values)):
        raise ValueError("Expected ten finite paired validation effects")
    avg = mean(values)
    margin = 2.262157 * stdev(values) / sqrt(10)
    bounds = (avg - margin, avg + margin)
    if not all(map(isfinite, bounds)):
        raise ValueError("Non-finite interval")
    return dict(average=avg, lower=bounds[0], upper=bounds[1])


def compare(rows):
    """Require complete paired blocks. Never impute a failed trial."""
    blocks = {}
    for r in rows:
        key = r["block"].strip() if isinstance(r["block"], str) else ""
        if key in blocks or not key or None in r:
            raise ValueError("Missing or duplicate block")
        values = [float(r[k]) for k in ("old_one", "old_two", "new_one", "new_two")]
        if any(not isfinite(v) or v <= 0 for v in values):
            raise ValueError("Latency must be positive and finite")
        if str(r["errors"]) != "0":
            raise ValueError("Failed responses require manual review")
        a, b, c, d = values
        blocks[key] = (100 * (1 - b / a), 100 * (1 - d / c))
    before = interval([a for a, b in blocks.values()])
    after = interval([b for a, b in blocks.values()])
    erosion = interval([a - b for a, b in blocks.values()])
    decision = "unresolved"
    # Ratios such as 100 * (1 - 85 / 100) round slightly above 15.
    tolerance = 1e-10
    if after["lower"] > TARGET + tolerance:
        decision = "supported"
    elif after["upper"] < TARGET - tolerance:
        decision = "below target"
    return dict(
        before=before,
        after=after,
        erosion=erosion,
        material_erosion=erosion["lower"] > TARGET + tolerance,
        decision=decision,
    )


def load_lab(path):
    cells = {}
    schedules = {}
    for r in map(json.loads, path.read_text().splitlines()):
        b = r["block"]
        key = (b, r["path"], r["workers"])
        if key in cells or schedules.setdefault(b, r["offsets"]) != r["offsets"]:
            raise ValueError("Unpaired or duplicate batch")
        offsets = r["offsets"]
        if (
            not isinstance(offsets, list)
            or any(not isfinite(t) or t < 0 for t in offsets)
            or offsets != sorted(offsets)
        ):
            raise ValueError("Invalid request schedule")
        if not isfinite(r["seconds"]) or r["seconds"] <= 0:
            raise ValueError("Invalid batch duration")
        samples = r["samples"]
        n = len(samples)
        if not n or n != r["completed"] or n != len(r["offsets"]):
            raise ValueError("Incomplete requests")
        if not all(0 < db <= t and isfinite(t) for t, db in samples):
            raise ValueError("Invalid timing")
        latency = sorted(t for t, _ in samples)
        if (
            r["p95_ms"] != latency[(95 * n - 1) // 100]
            or r["db_ms"] != mean(db for _, db in samples)
            or r["within_100ms"] != mean(t <= 100 for t in latency)
            or r["rps"] != n / r["seconds"]
        ):
            raise ValueError("Inconsistent metrics")
        cells[key] = r
    if set(cells) != {(b, p, w) for b in range(14) for p in PATHS for w in (1, 2)}:
        raise ValueError("Incomplete matrix")
    return cells


def effect(cells, b, p):
    return 100 * (1 - cells[b, p, 2]["p95_ms"] / cells[b, p, 1]["p95_ms"])


def choose(dev):
    # Only the first four blocks. Selectors get one-worker observations for free.
    def relevant(p):
        db = median(dev[b, p, 1]["db_ms"] for b in range(4))
        return db > 2 * base and db - base >= 1

    base = median(dev[b, "reference", 1]["db_ms"] for b in range(4))
    plans = {}
    for name, flag in [
        ("reuse", lambda p: False),
        ("all", lambda p: True),
        ("query_diff", lambda p: p != "reference"),
        ("db_time", relevant),
        ("lock_and_scan", lambda p: p == "recompute"),
    ]:
        check = [p for p in PATHS[1:] if flag(p)]
        decisions = {}
        for p in PATHS[1:]:
            selected = p if p in check else "reference"
            decisions[p] = mean(effect(dev, b, selected) for b in range(4)) > TARGET
        plans[name] = dict(check=check, pairs=4 * len(check), decisions=decisions)
    return plans


def lab(path):
    cells = load_lab(path)
    plans = choose({k: r for k, r in cells.items() if k[0] < 4})
    results = {}
    for p in PATHS:
        rows = []
        for b in range(4, 14):
            rows.append(
                dict(
                    block=str(b),
                    errors=0,
                    old_one=cells[b, "reference", 1]["p95_ms"],
                    old_two=cells[b, "reference", 2]["p95_ms"],
                    new_one=cells[b, p, 1]["p95_ms"],
                    new_two=cells[b, p, 2]["p95_ms"],
                )
            )
        stats = compare(rows)
        stats["pairs"] = rows
        stats["metrics"] = [
            {
                k: mean(cells[b, p, w][k] for b in range(4, 14))
                for k in ("p95_ms", "within_100ms", "rps", "db_ms")
            }
            for w in (1, 2)
        ]
        results[p] = stats
    for plan in plans.values():
        outcomes = [
            (decision, effect(cells, b, p) - TARGET)
            for p, decision in plan["decisions"].items()
            for b in range(4, 14)
        ]
        missed = sum(not d and g > 0 for d, g in outcomes)
        wasted = sum(d and g <= 0 for d, g in outcomes)
        plan.update(
            missed=missed,
            wasted=wasted,
            errors=missed + wasted,
            regret=mean(abs(g) if d != (g > 0) else 0 for d, g in outcomes),
        )
    return dict(
        sha256=sha256(path.read_bytes()).hexdigest(),
        requests=sum(r["completed"] for r in cells.values()),
        effects=results,
        policies=plans,
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path)
    parser.add_argument(
        "--lab", action="store_true", help="Read full CounterLens trace replay JSONL"
    )
    parser.add_argument(
        "--gate",
        action="store_true",
        help="Exit 1 for below target, 2 for unresolved or invalid CSV evidence",
    )
    args = parser.parse_args()
    if args.gate and args.lab:
        parser.error("Gate requires a single release pair CSV")
    try:
        if args.lab:
            result = lab(args.input)
        else:
            data = args.input.read_bytes()
            reader = csv.DictReader(
                data.decode("utf-8-sig").splitlines(keepends=True), strict=True
            )
            columns = {"block", "errors", "old_one", "old_two", "new_one", "new_two"}
            if (
                not reader.fieldnames
                or len(reader.fieldnames) != 6
                or set(reader.fieldnames) != columns
            ):
                raise ValueError(
                    "Expected exactly block, errors, old_one, old_two, new_one, new_two"
                )
            result = compare(reader)
            result["sha256"] = sha256(data).hexdigest()
        print(json.dumps(result, indent=2, allow_nan=False))
    except (csv.Error, KeyError, TypeError, ValueError, OSError, ArithmeticError) as e:
        parser.error(f"Evidence rejected: {e}")
    if args.gate:
        sys.exit(
            {"supported": 0, "below target": 1, "unresolved": 2}[result["decision"]]
        )


if __name__ == "__main__":
    main()
