import os

os.environ.setdefault("OMP_NUM_THREADS", "2")
import argparse, csv, json, random, gzip, math, re, hashlib
from collections import Counter
from pathlib import Path
import torch, numpy as np
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.metrics import average_precision_score
from model import ProcessTreeGNN, sample, tensors
from evaluate import audit, evaluate


def scale(rows, load):
    stats = {}
    for k, w in [("p", 4), ("a", 5)]:
        total = np.zeros(w)
        sq = np.zeros(w)
        n = 0
        for r in rows:
            x = np.array([v[1] for v in load(r)[k]]).reshape(-1, w)
            n += len(x)
            total += x.sum(0)
            sq += (x * x).sum(0)
        mean = total / max(1, n)
        stats[k] = [
            mean.tolist(),
            np.sqrt(np.maximum(sq / max(1, n) - mean**2, 1e-6)).tolist(),
        ]
    return stats


def features(g, stats):
    def hist(x, n):
        return np.bincount(np.asarray(x, dtype=int) % n, minlength=n) / max(1, len(x))

    def dist(x):
        if not len(x):
            return [0.0] * 7
        return [np.mean(x), np.std(x), *np.percentile(x, [0, 25, 50, 75, 100])]

    p, a = len(g["p"]), len(g["a"])
    f = [p, a, np.log1p(p), np.log1p(a), a / p]
    for k, w, c in [("p", 4, 3), ("a", 5, 7)]:
        rows = g[k]
        mean, std = stats[k]
        vals = (np.array([v[1] for v in rows]).reshape(-1, w) - mean) / std
        for col in vals.T:
            f.extend(dist(col))
        for i in range(c):
            x = [v[0][i] for v in rows]
            prob = hist(x, 32)
            f.extend(prob)
            f.extend([len(set(x)), -sum(t * np.log2(t) for t in prob if t) / 5])
        toks = [t for v in rows for t in v[2]]
        sizes = [len(v[2]) for v in rows] or [0]
        f.extend(hist(toks, 128))
        f.extend([len(toks), len(set(toks)), np.mean(sizes), max(sizes)])
    f.append(len(g["e"]))
    for r in range(4):
        edges = [e for e in g["e"] if e[2] == r]
        n = len(edges)
        f.extend([n, np.log1p(n), n / max(1, len(g["e"]))])
        f.extend(hist([e[3] for e in edges], 32))
        for i in range(4, 8):
            f.extend(dist([e[i] for e in edges]))
        for i in [0, 1]:
            f.extend(dist(list(Counter(e[i] for e in edges).values())))
    assert len(f) == 981
    return f


def main(folder, out, epochs, seed, pilot):
    random.seed(seed)
    torch.manual_seed(seed)
    torch.set_num_threads(2)
    device = "cuda" if torch.cuda.is_available() else "cpu"
    amp = device == "cuda" and torch.cuda.is_bf16_supported()
    with (folder / "review.csv").open(encoding="utf-8-sig") as f:
        rows = list(csv.DictReader(f))
    if pilot:
        for source in sorted(set(r["source"] for r in rows)):
            subset = sorted(
                [r for r in rows if r["source"] == source], key=lambda r: r["id"]
            )
            for i, r in enumerate(subset):
                r.update(
                    label=int(source == "REPROD"),
                    split="test" if i < 2 else "validation" if i < 4 else "train",
                    evidence="Source only",
                )
    else:
        rows = [r for r in rows if r["split"] != "exclude"]
        for r in rows:
            if not r["evidence"].strip():
                raise ValueError("Missing label evidence")
            r["label"] = int(r["label"])
    warning = audit(rows, True)
    if warning and not pilot:
        raise ValueError(
            "Single-class sources. Use verified mixed-label data or run the separate source pilot."
        )
    out.mkdir(parents=True, exist_ok=False)

    def load(r):
        if not re.fullmatch("[a-zA-Z0-9_-]+", r["id"]):
            raise ValueError("Bad ID")
        with gzip.open(folder / (r["id"] + ".json.gz"), "rt") as f:
            return json.load(f)

    train, val, test = [
        [r for r in rows if r["split"] == s] for s in ["train", "validation", "test"]
    ]
    hashes = {}
    for r in rows:
        fp = hashlib.sha256(json.dumps(load(r), sort_keys=True).encode()).hexdigest()
        if hashes.setdefault(fp, r["split"]) != r["split"]:
            raise ValueError("Duplicate graph across splits")
        r["sha256"] = fp
    with (out / "manifest.csv").open("w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    stats = scale(train, load)
    (out / "scale.json").write_text(json.dumps(stats))
    counts = Counter((r["label"], r["group"]) for r in train)
    groups = Counter(k[0] for k in counts)

    def weight(r):
        return len(train) / (2 * groups[r["label"]] * counts[r["label"], r["group"]])

    def labels(part):
        return [r["label"] for r in part]

    model = ProcessTreeGNN().to(device)
    optimizer = torch.optim.AdamW(model.parameters(), lr=0.0003, weight_decay=0.0001)
    steps = math.ceil(len(train) / 4) * epochs
    warm = max(1, int(0.05 * steps))
    scheduler = torch.optim.lr_scheduler.LambdaLR(
        optimizer,
        lambda t: (
            (t + 1) / warm
            if t < warm
            else 0.5 * (1 + math.cos(math.pi * (t - warm) / max(1, steps - warm)))
        ),
    )

    @torch.no_grad()
    def predict(part):
        model.eval()
        return [
            model(tensors(sample(load(r), seed), stats, device)).sigmoid().item()
            for r in part
        ]

    history = []
    best = -1
    for epoch in range(1, epochs + 1):
        model.train()
        order = random.sample(train, len(train))
        total = 0
        for i in range(0, len(order), 4):
            batch = order[i : i + 4]
            optimizer.zero_grad(set_to_none=True)
            for r in batch:
                data = tensors(sample(load(r), seed + epoch), stats, device)
                with torch.autocast(device, dtype=torch.bfloat16, enabled=amp):
                    loss = torch.nn.functional.binary_cross_entropy_with_logits(
                        model(data), torch.tensor(float(r["label"]), device=device)
                    ) * weight(r)
                (loss / len(batch)).backward()
                total += loss.item()
            torch.nn.utils.clip_grad_norm_(
                model.parameters(), 1.0, error_if_nonfinite=True
            )
            optimizer.step()
            scheduler.step()
        ap = average_precision_score(labels(val), predict(val))
        history.append([epoch, total / len(train), ap])
        print(history[-1], flush=True)
        if ap > best:
            selected = epoch
            best = ap
            torch.save(model.state_dict(), out / "model.pt")
        if epoch - selected >= 10:
            break
    model.load_state_dict(
        torch.load(out / "model.pt", weights_only=True, map_location=device)
    )

    def matrix(part):
        return np.array([features(sample(load(r), seed), stats) for r in part])

    x, v = matrix(train), matrix(val)
    best = -1
    for it in [50, 100, 150, 200, 250, 300]:
        clf = HistGradientBoostingClassifier(
            max_iter=it,
            learning_rate=0.05,
            max_leaf_nodes=15,
            min_samples_leaf=2 if pilot else 15,
            l2_regularization=1,
            early_stopping=False,
            random_state=seed,
        )
        clf.fit(x, labels(train), sample_weight=[weight(r) for r in train])
        ap = average_precision_score(labels(val), clf.predict_proba(v)[:, 1])
        if ap > best:
            best = ap
            baseline = clf
    scores = [
        dict(
            **{k: r[k] for k in ["id", "group", "source", "label", "split"]},
            gnn=p,
            baseline=b
        )
        for r, p, b in zip(
            val + test,
            predict(val + test),
            baseline.predict_proba(matrix(val + test))[:, 1],
        )
    ]
    with (out / "predictions.csv").open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(scores[0]))
        w.writeheader()
        w.writerows(scores)
    evaluate(scores, out)
    (out / "run.json").write_text(
        json.dumps(
            dict(
                task="source only" if pilot else "reviewed labels",
                device=device,
                bf16=amp,
                parameters=sum(t.numel() for t in model.parameters()),
                seed=seed,
                features=x.shape[1],
                best_epoch=selected,
                baseline_iterations=baseline.max_iter,
                history=history,
            ),
            indent=2,
        )
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("folder", type=Path)
    p.add_argument("out", type=Path)
    p.add_argument("--epochs", type=int, default=60, choices=range(1, 61))
    p.add_argument("--seed", type=int, default=42)
    p.add_argument(
        "--pilot",
        action="store_true",
        help="Predict data origin exclusively. Ignores reviewed labels.",
    )
    main(**vars(p.parse_args()))
