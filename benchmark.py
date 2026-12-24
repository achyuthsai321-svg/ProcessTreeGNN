"""Mini-batched SILRAD experiment, distinct from the source pilot."""

import os

os.environ.setdefault("OMP_NUM_THREADS", "2")
import torch, json, csv, hashlib, gzip, sys, time, random
import numpy as np
from pathlib import Path
from model import ProcessTreeGNN, tensors
from train import scale, features
from evaluate import audit, evaluate
from integrity import checked_manifest
from sklearn.metrics import average_precision_score
from sklearn.ensemble import HistGradientBoostingClassifier


def load(folder):
    rows = checked_manifest(folder / "review.csv")
    graphs = []
    seen = {}
    for r in rows:
        r["label"] = int(r["label"])
        with gzip.open(folder / (r["id"] + ".json.gz")) as f:
            b = f.read(16 * 1024 * 1024 + 1)
        if len(b) > 16 * 1024 * 1024:
            raise ValueError("Oversized graph")
        fp = hashlib.sha256(b).hexdigest()
        if fp != r["sha256"]:
            raise ValueError("Graph digest mismatch")
        earlier = seen.setdefault(fp, r["split"])
        r["earlier_split"] = earlier if earlier != r["split"] else ""
        graphs.append(json.loads(b))
    audit(rows, True)
    parts = [
        [i for i, r in enumerate(rows) if r["split"] == s and not r["earlier_split"]]
        for s in ["train", "validation", "test"]
    ]
    audit([rows[i] for part in parts for i in part], True)
    return rows, graphs, parts, np.array([r["label"] for r in rows])


def batch(gs, stats):
    g = dict(p=[], a=[], e=[])
    ids = []
    for i, x in enumerate(gs):
        p, a = len(g["p"]), len(g["a"])

        def shift(k):
            return k + p if k >= 0 else k - a

        g["e"].extend([shift(u), shift(v), *rest] for u, v, *rest in x["e"])
        g["p"].extend(x["p"])
        g["a"].extend(x["a"])
        ids.extend([i] * len(x["p"]))
    return tensors(g, stats, "cpu"), torch.tensor(ids), len(gs)


def forward(net, pack, variant):
    (p, a, c, z, links), ids, n = pack
    x = net.p(p)
    if a is not None:
        x = torch.cat([x, net.a(a)])
    if variant != "no_messages":
        e = net.edge(torch.cat([net.event(c), net.time(z).relu()], 1)).relu()
        for layer in net.layers:
            x = layer(x, e, links)
    x = x[: len(ids)]

    def reduce(t):
        return t.new_zeros((n, t.shape[1])).index_add(0, ids, t)

    mean = reduce(x) / torch.bincount(ids)[:, None]
    mx = x.new_full((n, 128), -torch.inf).scatter_reduce(
        0, ids[:, None].expand_as(x), x, "amax"
    )
    if variant == "no_attention":
        att = mean
    else:
        w = net.attn(x).clamp(-40, 40).exp()
        att = reduce(x * w) / reduce(w)
    return net.head(torch.cat([mean, mx, att], 1)).flatten()


def run(folder, out, seed, variant):
    torch.set_num_threads(2)
    torch.manual_seed(seed)
    random.seed(seed)
    rows, graphs, (train, val, test), y = load(folder)
    stats = scale(train, graphs.__getitem__)
    out.mkdir(parents=True, exist_ok=False)
    (out / "scale.json").write_text(json.dumps(stats))
    net = ProcessTreeGNN()
    opt = torch.optim.AdamW(
        net.parameters(), lr=0.0003, weight_decay=0.0001, fused=True
    )
    weights = len(train) / (2 * np.bincount(y[train]))

    def chunks(idx):
        for i in range(0, len(idx), 128):
            sub = idx[i : i + 128]
            yield sub, batch([graphs[j] for j in sub], stats)

    validation = list(chunks(val))

    @torch.no_grad()
    def predict(packs):
        net.eval()
        return torch.cat([forward(net, b, variant).sigmoid() for _, b in packs]).numpy()

    best = -1
    history = []
    for ep in range(1, 21):
        start = time.perf_counter()
        net.train()
        total = 0.0
        for sub, b in chunks(random.sample(train, len(train))):
            opt.zero_grad(set_to_none=True)
            scores = forward(net, b, variant)
            loss = torch.nn.functional.binary_cross_entropy_with_logits(
                scores,
                torch.tensor(y[sub]).float(),
                weight=torch.tensor(weights[y[sub]]).float(),
            )
            loss.backward()
            torch.nn.utils.clip_grad_norm_(
                net.parameters(), 1.0, error_if_nonfinite=True
            )
            opt.step()
            total += loss.item() * len(sub)
        ap = average_precision_score(y[val], predict(validation))
        history.append([ep, total / len(train), float(ap), time.perf_counter() - start])
        print(history[-1], flush=True)
        if ap > best:
            best = ap
            selected = ep
            torch.save(net.state_dict(), out / "model.pt")
        if ep - selected >= 4:
            break
    net.load_state_dict(
        torch.load(out / "model.pt", weights_only=True, map_location="cpu")
    )
    idx = val + test
    scores = predict(chunks(idx))
    np.save(out / "scores.npy", scores)
    (out / "run.json").write_text(
        json.dumps(
            dict(
                task="SILRAD window",
                seed=seed,
                variant=variant,
                selected_epoch=selected,
                history=history,
                counts=[len(x) for x in (train, val, test)],
            ),
            indent=2,
        )
    )


def base(folder, out):
    rows, graphs, (train, val, test), y = load(folder)
    stats = scale(train, graphs.__getitem__)
    x = np.array([features(g, stats) for g in graphs])
    np.save(out / "matrix.npy", x)
    weights = len(train) / (2 * np.bincount(y[train]))
    model = HistGradientBoostingClassifier(
        max_iter=50,
        learning_rate=0.05,
        max_leaf_nodes=15,
        min_samples_leaf=15,
        l2_regularization=1,
        early_stopping=False,
        random_state=42,
        warm_start=True,
    )
    best = -1
    for it in range(50, 301, 50):
        model.set_params(max_iter=it)
        model.fit(x[train], y[train], sample_weight=weights[y[train]])
        ap = average_precision_score(y[val], model.predict_proba(x[val])[:, 1])
        print(it, ap, flush=True)
        if ap > best:
            best = ap
            pred = model.predict_proba(x[val + test])[:, 1]
            selected = it
    np.save(out / "baseline.npy", pred)
    (out / "baseline.json").write_text(
        json.dumps(dict(iterations=selected, validation_AP=best))
    )


if __name__ == "__main__":
    folder, out = map(Path, sys.argv[1:3])
    out.mkdir(parents=True, exist_ok=True)
    if sys.argv[3] == "base":
        base(folder, out)
    else:
        run(folder, out / sys.argv[3], int(sys.argv[4]), sys.argv[5])
