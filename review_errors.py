"""Summarize held-out errors using numeric graph structure only."""
import csv
import json
from pathlib import Path
import sys
import numpy as np
from benchmark import load
from integrity import records


def analyze(folder, results):
    rows, graphs, (_, _, test), _ = load(folder)
    model = results / "full42"
    scores = {r["id"]: r for r in records(model / "predictions.csv") if r["split"] == "test"}
    if set(scores) != {rows[i]["id"] for i in test}:
        raise ValueError("Prediction IDs differ from test set")
    summary = []
    details = []
    for metric in json.loads((model / "metrics.json").read_text())["results"]:
        if metric["rule"] == "Paper cutoff":
            continue
        groups = {k: [] for k in ("TN", "FP", "FN", "TP")}
        for i in test:
            r, g = rows[i], graphs[i]
            prediction = scores[r["id"]]
            if int(prediction["label"]) != r["label"]:
                raise ValueError("Label mismatch")
            score = float(prediction[metric["model"]])
            category = ("TN", "FP", "FN", "TP")[2*r["label"] + int(score >= metric["threshold"])]
            sizes = [len(g[k]) for k in ("p", "a", "e")]
            groups[category].append(sizes)
            if category.startswith("F"):
                details.append([r["id"], metric["model"], metric["rule"], category, score, *sizes])
        for category, values in groups.items():
            if len(values) != metric[category]:
                raise ValueError("Confusion matrix mismatch")
            summary.append(dict(model=metric["model"], rule=metric["rule"], outcome=category,
                                count=len(values), median_process_artifact_edge=np.median(values, axis=0).tolist() if values else None))
    with (results / "errors.csv").open("w", newline="") as f:
        w = csv.writer(f)
        w.writerow("id model rule outcome score processes artifacts edges".split())
        w.writerows(details)
    (results / "error_summary.json").write_text(json.dumps(summary, indent=2))


if __name__ == "__main__":
    analyze(*map(Path, sys.argv[1:]))
