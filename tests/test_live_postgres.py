from pathlib import Path
import json
from statistics import mean, median, stdev

import pytest


@pytest.mark.parametrize("run", ["run01", "run02"])
def test_local_results_from_requests(run):
    path = Path("results/live") / run
    summary = json.loads((path / "summary.json").read_text())["results"]
    data = {}
    for line in (path / "measurements.jsonl").read_text().splitlines():
        row = json.loads(line)
        key = (row["version"], row["phase"], row["block"], row["workers"])
        assert key not in data
        data[key] = row
        samples = row["samples"]
        assert len(samples) == row["completed"] == 48
        assert all(0 < db <= latency for latency, db in samples)
        assert mean(db for _, db in samples) == row["db_ms"]
        assert sorted(x for x, _ in samples)[45] == row["p95_ms"]
        assert row["rps"] * row["seconds"] == pytest.approx(48)
    assert len(data) == 69
    for name in ("reference", "repeat", "recompute"):
        result = summary[name]
        db = median(data[name, "screen", b, 1]["db_ms"] for b in range(3))
        assert result["db_ms"] == db
        base = summary["reference"]["db_ms"]
        assert result["flag"] == (db > 2 * base and db - base >= 1)

        def deltas(field):
            changes = []
            for b in range(10):
                phase = "staging" if b < 2 else "validation"
                one, two = [data[name, phase, b, w][field] for w in (1, 2)]
                changes.append(100 * (two / one - 1))
            return changes

        gains, lat = deltas("rps"), deltas("p95_ms")
        assert result["stage_gain"] == gains[:2]
        assert result["stage_latency"] == lat[:2]
        assert result["stage_pass"] == (min(gains[:2]) >= 15 and max(lat[:2]) <= 10)
        avg = mean(gains[2:])
        width = 2.365 * stdev(gains[2:]) / 8**0.5
        assert result["gain"] == avg
        assert result["lower"] == avg - width and result["upper"] == avg + width
        assert result["p95_change"] == median(lat[2:])
        expected = "Unresolved"
        if avg + width < 15:
            expected = "Below target"
        elif avg - width > 15 and median(lat[2:]) <= 10:
            expected = "Supported"
        assert result["verdict"] == expected
