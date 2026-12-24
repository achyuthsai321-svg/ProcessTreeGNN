"""Regenerate the strict study from a verified SILRAD file in a fresh folder."""
import argparse
from pathlib import Path
from reproduce import execute
from silrad import build
from integrity import run


def finish(graphs, runs, results):
    execute("report.py", graphs, runs, results, "full42")
    execute("figures.py", results)
    execute("weights.py", runs / "full42", results / "full42/weights.npz")
    execute("review_errors.py", graphs, results)
    execute("replay.py", "--folder", graphs, "--model-dir", results / "full42",
            "--out", results / "replay.csv")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("csv", type=Path)
    p.add_argument("destination", type=Path)
    args = p.parse_args()
    root = args.destination
    root.mkdir(parents=True, exist_ok=False)
    graphs, runs = root / "strict_graphs", root / "runs"
    build(root / "original", args.csv)
    run(args.csv, root / "original", graphs, root / "audit")
    execute("benchmark.py", graphs, runs, "base")
    execute("benchmark.py", graphs, runs, "full42", 42, "full")
    finish(graphs, runs, root / "audit/strict")
