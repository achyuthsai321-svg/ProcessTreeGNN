"""Replay SILRAD test windows in order with a fixed pretrained model."""

import argparse, csv, json, gzip, time, sys
from pathlib import Path
import torch
from model import tensors
from weights import restore
from benchmark import load
from silrad import build


def replay(folder, out, delay, model_dir=None):
    torch.set_num_threads(2)
    model_dir = model_dir or Path(__file__).resolve().parent / "study/full42"
    net = restore(model_dir / "weights.npz")
    stats = json.loads((model_dir / "scale.json").read_text())
    cut = json.loads((model_dir / "metrics.json").read_text())["results"][1][
        "threshold"
    ]
    if not folder.exists():
        build(folder)
    rows, graphs, (_, _, test), y = load(folder)
    with (model_dir / "predictions.csv").open() as f:
        reference = {r["id"]: float(r["gnn"]) for r in csv.DictReader(f) if r["split"] == "test"}
    out.parent.mkdir(parents=True, exist_ok=True)
    errors = []
    with torch.no_grad(), out.open("w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["id", "score", "at_default", "at_validation", "label"])
        for i in test:
            score = net(tensors(graphs[i], stats, "cpu")).sigmoid().item()
            key = rows[i]["id"]
            errors.append(abs(reference[key] - score))
            w.writerow([key, score, int(score >= 0.5), int(score >= cut), y[i]])
            if delay:
                print(key, "window score", round(score, 4), "label", y[i], flush=True)
                time.sleep(delay)
    print(len(test), "held-out windows. Maximum score difference:", max(errors))
    if not test or {rows[i]["id"] for i in test} != set(reference) or max(errors) > 1e-4:
        raise ValueError("Reproduction failed")


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--folder", type=Path, default=Path("private/silrad"))
    p.add_argument("--out", type=Path, default=Path("private/replay.csv"))
    p.add_argument("--model-dir", type=Path)
    p.add_argument("--delay", type=float, default=0)
    replay(**vars(p.parse_args()))
