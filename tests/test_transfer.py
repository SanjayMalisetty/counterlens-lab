import json
from pathlib import Path
import pytest
from counterlens.transfer import compare, lab, load_lab, choose

ROOT = Path("results/transfer")


def test_artifact_matches_and_future_hidden():
    raw = ROOT / "measurements.jsonl"
    report = lab(raw)
    assert report == json.loads((ROOT / "summary.json").read_text())
    cells = load_lab(raw)
    early = {k: v for k, v in cells.items() if k[0] < 4}
    for key, plan in report["policies"].items():
        assert choose(early)[key]["decisions"] == plan["decisions"]
    assert sum(r["completed"] for r in cells.values()) == 6656


def test_reject_mismatched_schedule(tmp_path):
    rows = list(map(json.loads, (ROOT / "measurements.jsonl").read_text().splitlines()))
    rows[0]["offsets"][0] += 0.001
    path = tmp_path / "bad.jsonl"
    path.write_text("\n".join(map(json.dumps, rows)))
    with pytest.raises(ValueError, match="Unpaired"):
        load_lab(path)


def records():
    return [
        dict(block=str(i), errors=0, old_one=100, old_two=40, new_one=200, new_two=150)
        for i in range(10)
    ]


def test_material_loss_can_coexist_with_useful_change():
    r = compare(records())
    assert r["material_erosion"] and r["decision"] == "supported"
    assert r["erosion"]["average"] == 35
    assert (
        compare([dict(x, new_two=200) for x in records()])["decision"] == "below target"
    )
    noisy = records()
    noisy[0]["new_two"] = 350
    assert compare(noisy)["decision"] == "unresolved"


@pytest.mark.parametrize(
    "bad",
    [dict(block="1"), dict(errors=1), dict(old_two=float("nan")), dict(old_one=0)],
)
def test_unsafe_inputs(bad):
    rows = records()
    rows[0].update(bad)
    with pytest.raises(ValueError):
        compare(rows)
    with pytest.raises(ValueError):
        compare(rows[:-1])


def test_duplicate_with_padding():
    rows = records()
    rows[1]["block"] = " 0 "
    with pytest.raises(ValueError, match="duplicate"):
        compare(rows)


@pytest.mark.parametrize("latency,code", [(85, 2), (84, 0), (86, 1)])
def test_gate(tmp_path, monkeypatch, capsys, latency, code):
    import sys
    from counterlens.transfer import main

    path = tmp_path / "paired.csv"
    path.write_text(
        "block,errors,old_one,old_two,new_one,new_two\n"
        + "".join(f"{i},0,100,50,100,{latency}\n" for i in range(10)),
        encoding="utf-8-sig",
    )
    monkeypatch.setattr(sys, "argv", ["counterlens", "--gate", str(path)])
    with pytest.raises(SystemExit) as exit_status:
        main()
    assert exit_status.value.code == code
    result = json.loads(capsys.readouterr().out)
    assert result["decision"] == ["supported", "below target", "unresolved"][code]


def test_example_reproduces_lab():
    import csv

    with (ROOT / "example.csv").open() as pairs:
        actual = compare(csv.DictReader(pairs))
    expected = lab(ROOT / "measurements.jsonl")["effects"]["recompute"]
    assert all(expected[key] == value for key, value in actual.items())


def test_replication():
    root = Path("results/replication")
    assert lab(root / "measurements.jsonl") == json.loads(
        (root / "summary.json").read_text()
    )
