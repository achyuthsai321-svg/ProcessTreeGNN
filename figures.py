"""Render results using only the committed prediction records."""

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from sklearn import metrics as m
import csv, json, sys, numpy as np
from pathlib import Path


def draw(root):
    main = root / "full42"
    rows = [
        r
        for r in csv.DictReader((main / "predictions.csv").open())
        if r["split"] == "test"
    ]
    y = np.array([int(r["label"]) for r in rows])
    colors = ["#006E71", "#C15A2B"]
    ink = "#122C47"
    plt.rcParams.update(
        {
            "font.size": 10,
            "axes.spines.top": False,
            "axes.spines.right": False,
            "text.color": ink,
            "axes.labelcolor": ink,
            "axes.titleweight": "bold",
        }
    )
    fig, axes = plt.subplots(2, 2, figsize=(11, 8.8), layout="constrained")
    fig.suptitle(
        f"ProcessTreeGNN   /   SILRAD evaluation · {len(y)} held-out windows",
        fontsize=16,
        fontweight="bold",
    )
    roc, pr, mat, loss = axes.flat
    for k, col, label in zip(
        ["gnn", "baseline"], colors, ["GNN · seed 42", "Boosting"]
    ):
        p = np.array([float(r[k]) for r in rows])
        f, t, _ = m.roc_curve(y, p)
        prec, rec, _ = m.precision_recall_curve(y, p)
        roc.plot(f, t, color=col, lw=2, label=f"{label}   {m.roc_auc_score(y,p):.3f}")
        pr.step(
            rec,
            prec,
            color=col,
            where="post",
            lw=1.6,
            label=f"{label}   {m.average_precision_score(y,p):.3f}",
        )
    roc.plot([0, 1], [0, 1], ls="--", c="grey", lw=1)
    pr.axhline(y.mean(), ls="--", color="grey", lw=1)
    roc.set(
        xlabel="False positive rate",
        ylabel="True positive rate",
        title="ROC curve · area under curve",
    )
    pr.set(
        xlabel="Recall",
        ylabel="Precision",
        title="Precision–recall curve · average precision",
    )
    for ax in (roc, pr):
        ax.legend(frameon=False)
        ax.set_ylim(-0.02, 1.04)
    p = np.array([float(r["gnn"]) for r in rows])
    data = m.confusion_matrix(y, p >= 0.5)
    mat.imshow(np.log1p(data), cmap="Blues", vmin=0)
    for (i, j), x in np.ndenumerate(data):
        mat.text(
            j,
            i,
            str(x),
            ha="center",
            va="center",
            fontsize=17,
            color="white" if x >= 60 else ink,
        )
    mat.set_xticks([0, 1], ["Negative", "Positive"])
    mat.set_yticks([0, 1], ["Negative", "Positive"])
    mat.set(title="GNN at 0.5 · window counts", xlabel="Predicted", ylabel="Observed")
    run = json.loads((main / "run.json").read_text())
    epoch, train, ap, _ = np.array(run["history"]).T
    loss.plot(epoch, train, "o-", color=colors[1], label="Weighted train loss")
    loss.plot(epoch, ap, "o-", color=colors[0], label="Validation AP")
    loss.axvline(run["selected_epoch"], c=ink, ls=":", label="Selected epoch")
    loss.set(title="Model selection · seed 42", xlabel="Epoch", ylim=(0, 1))
    loss.legend(frameon=False)
    fig.savefig(root / "results.png", dpi=160)
    plt.close(fig)


if __name__ == "__main__":
    draw(Path(sys.argv[1]))
