"""Build the portable review from checked-in measurements. No network or ML dependencies."""

from pathlib import Path
import argparse
import json
from counterlens.transfer import lab
from chart import chart

HERE = Path(__file__).resolve().parent
RESULTS = HERE.parent / "results"


def bundle(run):
    dirs = [run] if run else [RESULTS / "live/run01", RESULTS / "live/run02"]
    live = [json.loads((d / "summary.json").read_text()) for d in dirs]
    return dict(
        live=live,
        study=lab(RESULTS / "transfer/measurements.jsonl"),
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--run", type=Path)
    args = parser.parse_args()
    template = (HERE / "template.html").read_text()
    evidence = bundle(args.run)
    figure = chart(evidence["study"])
    if not args.run:
        (HERE / "effects.svg").write_text(figure)
    template = template.replace("__CHART__", figure.strip())
    data = json.dumps(evidence, allow_nan=False, separators=(",", ":")).replace(
        "<", "\\u003c"
    )
    ((args.run or HERE) / "CounterLens.html").write_text(
        template.replace("__EVIDENCE__", data).replace(
            "page(0);\n</script>",
            "page(1);\n</script>" if args.run else "page(0);\n</script>",
        )
    )
