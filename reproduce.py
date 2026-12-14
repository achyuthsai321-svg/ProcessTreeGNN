"""Run the labelled study into a fresh directory without touching bundled evidence."""

from pathlib import Path
import argparse, subprocess, sys


def execute(*args):
    print("Running", *args, flush=True)
    subprocess.run([sys.executable, *map(str, args)], check=True)


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("destination", type=Path)
    p.add_argument("--csv", type=Path, help="Local fasttext-all-nofamily.csv")
    p.add_argument("--radar", type=Path, help="Local RADAR Zenodo release ZIP")
    p.add_argument("--skip-transfer", action="store_true")
    args = p.parse_args()
    root = args.destination.resolve()
    root.mkdir(exist_ok=False, parents=True)
    graphs = root / "graphs"
    runs = root / "runs"
    reports = root / "results"
    execute("silrad.py", graphs, *([args.csv] if args.csv else []))
    execute("benchmark.py", graphs, runs, "base")
    for name, seed, variant in [
        ("full42", 42, "full"),
        ("full7", 7, "full"),
        ("full99", 99, "full"),
        ("no_attention", 42, "no_attention"),
        ("no_messages", 42, "no_messages"),
    ]:
        execute("benchmark.py", graphs, runs, name, seed, variant)
        execute("report.py", graphs, runs, reports, name)
    execute("figures.py", reports)
    execute("weights.py", runs / "full42", reports / "full42/weights.npz")
    if not args.skip_transfer:
        execute(
            "transfer.py",
            "extract",
            root / "radar",
            *([args.radar] if args.radar else [])
        )
        execute(
            "transfer.py", "test", root / "radar", runs / "full42", reports / "full42"
        )
    print("Reports saved to", reports)
