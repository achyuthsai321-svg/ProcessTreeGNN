"""Produce auditable reports from saved splits and probabilities."""

from pathlib import Path
import csv, json, sys, shutil, time
import numpy as np
from evaluate import evaluate
from benchmark import ProcessTreeGNN, tensors, torch, load
from sklearn import metrics as m


def report(folder, root, dest, variant):
    run = root / variant
    rows, graphs, (_, val, test), y = load(folder)
    gnn = np.load(run / "scores.npy")
    baseline = np.load(root / "baseline.npy")
    scores = [
        dict(
            **{k: rows[i][k] for k in ["id", "source", "split", "label", "group"]},
            gnn=float(a),
            baseline=float(b)
        )
        for i, a, b in zip(val + test, gnn, baseline, strict=True)
    ]
    out = dest / variant
    out.mkdir(parents=True, exist_ok=True)
    with (out / "predictions.csv").open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(scores[0]))
        w.writeheader()
        w.writerows(scores)
    stats = evaluate(scores, out)
    for name in ["run.json", "scale.json"]:
        shutil.copy(run / name, out / name)
    shutil.copy(root / "baseline.json", dest / "baseline.json")
    shutil.copy(folder / "review.csv", dest / "windows.csv")
    print(variant, stats[1], stats[4])
    if variant == "full42":
        latency(run, out, test, graphs, gnn[len(val) :])
        uncertainty(out, test, y[test], gnn[len(val) :], stats[1]["threshold"])


@torch.no_grad()
def latency(run, out, test, graphs, pred):
    torch.set_num_threads(2)
    net = ProcessTreeGNN()
    net.load_state_dict(
        torch.load(run / "model.pt", weights_only=True, map_location="cpu")
    )
    net.eval()
    stats = json.loads((run / "scale.json").read_text())
    times = []
    scores = []
    for i in test[:10] + test:
        start = time.perf_counter()
        scores.append(net(tensors(graphs[i], stats, "cpu")).sigmoid().item())
        times.append((time.perf_counter() - start) * 1000)
    err = float(np.max(np.abs(pred - np.array(scores[10:]))))
    if err > 1e-4:
        raise ValueError("Batch equivalence failed")
    (out / "latency.json").write_text(
        json.dumps(
            dict(
                n=len(test),
                median_ms=np.median(times[10:]),
                p95_ms=np.percentile(times[10:], 95),
                max_score_error=err,
            ),
            indent=2,
        )
    )


def uncertainty(out, test, y, scores, threshold):
    rng = np.random.default_rng(42)
    data = {}
    for size in (16, 32, 64):
        blocks = [
            np.arange(i, min(i + size, len(test))) for i in range(0, len(test), size)
        ]
        vals = []
        for _ in range(2000):
            idx = np.concatenate(
                [blocks[i] for i in rng.integers(0, len(blocks), len(blocks))]
            )
            t = y[idx]
            p = scores[idx] >= threshold
            if t.sum():
                vals.append(2 * (t * p).sum() / (t.sum() + p.sum()))
        data[size] = dict(
            valid=len(vals),
            f1_percentiles=np.percentile(vals, [2.5, 50, 97.5]).tolist(),
        )
    (out / "sensitivity.json").write_text(json.dumps(data, indent=2))


if __name__ == "__main__":
    for name in sys.argv[4:]:
        report(*map(Path, sys.argv[1:4]), name)
