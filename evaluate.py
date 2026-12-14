"""Evaluate probabilities without fitting anything on test examples."""

import csv, json, sys
from collections import defaultdict
from pathlib import Path
import numpy as np
from sklearn import metrics as m


def audit(rows, training=False):
    seen, groups, sources = set(), {}, defaultdict(set)
    splits = ["validation", "test"] + (["train"] if training else [])
    for r in rows:
        i, g, s, y, source = [r[k] for k in ("id", "group", "split", "label", "source")]
        if (
            not all(str(t).strip() for t in (i, g, source))
            or i in seen
            or s not in splits
            or y not in (0, 1)
        ):
            raise ValueError("Check duplicate IDs, empty fields, split or label")
        seen.add(i)
        if groups.setdefault(g, s) != s:
            raise ValueError("Group crosses split boundaries: " + g)
        sources[source].add(y)
    for s in splits:
        if {r["label"] for r in rows if r["split"] == s} != {0, 1}:
            raise ValueError("Need both classes in " + s)
    return [k for k, v in sources.items() if len(v) == 1]


def evaluate(rows, out):
    warning = audit(rows)
    result = []
    for name in ["gnn", "baseline"]:

        def data(split):
            part = [r for r in rows if r["split"] == split]
            y = np.array([r["label"] for r in part])
            p = np.array([float(r[name]) for r in part])
            if not np.all((p >= 0) & (p <= 1)):
                raise ValueError("Invalid probability")
            return y, p

        v, q = data("validation")
        precision, recall, t = m.precision_recall_curve(v, q)
        f = 2 * precision * recall / np.maximum(precision + recall, 1e-12)
        best = t[np.argmax(f[:-1])]
        y, p = data("test")
        for mode, cut in [
            ("Default", 0.5),
            ("Validation F1", best),
            ("Paper cutoff", 0.9961755276),
        ]:
            h = p >= cut
            tn, fp, fn, tp = map(int, m.confusion_matrix(y, h).ravel())
            result.append(
                dict(
                    model=name,
                    rule=mode,
                    threshold=float(cut),
                    accuracy=m.accuracy_score(y, h),
                    precision=m.precision_score(y, h, zero_division=0),
                    recall=m.recall_score(y, h),
                    F1=m.f1_score(y, h),
                    AUROC=m.roc_auc_score(y, p),
                    AP=m.average_precision_score(y, p),
                    Brier=m.brier_score_loss(y, p),
                    logloss=m.log_loss(y, p),
                    TN=tn,
                    FP=fp,
                    FN=fn,
                    TP=tp,
                )
            )
    out = Path(out)
    out.mkdir(exist_ok=True, parents=True)
    (out / "metrics.json").write_text(
        json.dumps(dict(single_class_sources=warning, results=result), indent=2)
    )
    keys = list(result[0])
    header = "".join(f"<th>{k}</th>" for k in keys)
    body = "".join(
        "<tr>"
        + "".join(
            "<td>" + (f"{x:.7g}" if isinstance(x, float) else str(x)) + "</td>"
            for x in row.values()
        )
        + "</tr>"
        for row in result
    )
    title = (
        "Synthetic demonstration"
        if any(r["source"] == "simulation" for r in rows)
        else (
            "Source classification only · no ransomware ground truth"
            if warning
            else (
                "SILRAD · labelled event windows"
                if all(r["source"] == "SILRAD" for r in rows)
                else "Reviewed dataset · verify labels independently"
            )
        )
    )
    note = (
        "Warning — some sources contain only one class. Source identity may explain performance."
        if warning
        else "The group overlap check passed. Label quality still requires review."
    )
    (out / "report.html").write_text(
        f"""<!doctype html><meta charset="utf-8"><title>ProcessTreeGNN</title>
    <style>body{{margin:5%;background:#f2f6fa;color:#153554;font:16px system-ui}}h1{{font-size:36px}}table{{background:white;border-collapse:collapse;width:100%;font:14px system-ui}}td,th{{padding:12px 8px;text-align:right;white-space:nowrap;border-bottom:1px solid #dce5ec}}th{{background:#173652;color:white}}tr:nth-child(3n+2){{background:#d7f4eb}}b{{color:#086452}}div{{overflow:auto}}</style>
    <b>PROCESS TREE GNN &nbsp; / &nbsp; OFFLINE EVALUATION</b><h1>{title}</h1>
    <p>{len(y)} held-out graphs · {sum(y)} positive · {sum(1-y)} negative</p>
    <p>{note}</p><div><table><thead><tr>{header}</tr></thead><tbody>{body}</tbody></table></div>
    <p>Green rows use each model's validation F1 threshold. Paper cutoff is a sensitivity check only. Undefined precision is displayed as zero.</p>
    <p>AP means average precision. Lower Brier score and log loss indicate smaller probability errors. Scores here do not establish real-world protection.</p>""",
        encoding="utf8",
    )
    print(title, out / "report.html")
    if warning:
        print("Single-class sources:", warning)
    return result


if __name__ == "__main__":
    with open(sys.argv[1], encoding="utf-8-sig") as f:
        rows = list(csv.DictReader(f))
    for r in rows:
        r["label"] = int(r["label"])
    evaluate(rows, sys.argv[2])
