"""Frozen-model transfer stress test. No fitting on RADAR."""

import csv, io, json, hashlib, sys, zipfile, gzip
from pathlib import Path
from urllib.request import urlopen
from itertools import islice
from silrad import window, EMPTY
from benchmark import batch, forward, ProcessTreeGNN
import numpy as np
import torch
from sklearn import metrics as m

URL = "https://zenodo.org/api/records/14564541/files/JamilIsp/RADAR-v0.0.1-beta.zip/content"
SHA = "12870e0a5026b95915ed66f18073b5d9d485de3cd72cb90213269e2824ed4a94"


def extract(folder, path=None):
    if path:
        raw = Path(path).read_bytes()
    else:
        with urlopen(URL, timeout=360) as f:
            raw = f.read(80000000)
    if hashlib.sha256(raw).hexdigest() != SHA:
        raise ValueError("RADAR release digest mismatch")
    z = zipfile.ZipFile(io.BytesIO(raw))
    nested = zipfile.ZipFile(
        io.BytesIO(
            z.read(next(i for i in z.namelist() if i.endswith("imbalanced-raw.zip")))
        )
    )
    folder.mkdir(parents=True, exist_ok=False)
    name = "Dataset-imbalanced-10.csv"
    with nested.open(name) as src, gzip.open(folder / "windows.gz", "wt") as dst:
        reader = csv.DictReader(io.TextIOWrapper(src, encoding="utf8"))
        count = n = pos = 0
        while True:
            rows = list(islice(reader, 67))
            if not rows:
                break
            n += len(rows)
            events = []
            for r in rows:

                def field(name):
                    return r[name] if r[name] not in ("", "-") else EMPTY

                events.append(
                    dict(
                        ProcessGuid=field("process.executable"),
                        ParentProcessGuid=field("process.parent.executable"),
                        TargetProcessGUID=field("winlog.event_data.TargetImage"),
                        TargetImage=field("winlog.event_data.TargetImage"),
                        TargetObject=field("registry.path"),
                        ImageLoaded=field("file.path"),
                        **{"event.code": r["event.code"]}
                    )
                )
            y = max(int(r["target-class"]) for r in rows)
            pos += y
            count += 1
            graph = window(events, raw_objects=True)
            dst.write(json.dumps([y, graph], separators=(",", ":")) + "\n")
    print(n, count, pos)
    (folder / "counts.json").write_text(
        json.dumps(dict(events=n, windows=count, positive=pos))
    )


@torch.no_grad()
def test(folder, run, report):
    torch.set_num_threads(2)
    net = ProcessTreeGNN()
    net.load_state_dict(
        torch.load(run / "model.pt", weights_only=True, map_location="cpu")
    )
    net.eval()
    stats = json.loads((run / "scale.json").read_text())
    cut = json.loads((report / "metrics.json").read_text())["results"][1]["threshold"]
    y = []
    p = []
    with gzip.open(folder / "windows.gz", "rt") as src:
        while True:
            part = list(map(json.loads, islice(src, 128)))
            if not part:
                break
            labels, graphs = zip(*part)
            y.extend(labels)
            p.extend(forward(net, batch(graphs, stats), "full").sigmoid().tolist())
    h = np.array(p) >= cut
    results = dict(
        json.loads((folder / "counts.json").read_text()),
        threshold=cut,
        AUROC=m.roc_auc_score(y, p),
        AP=m.average_precision_score(y, p),
        precision=m.precision_score(y, h, zero_division=0),
        recall=m.recall_score(y, h),
        F1=m.f1_score(y, h),
        accuracy=m.accuracy_score(y, h),
        confusion=m.confusion_matrix(y, h).tolist(),
    )
    print(results)
    (report / "transfer.json").write_text(json.dumps(results, indent=2))
    with (report / "transfer.csv").open("w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["window", "label", "score"])
        w.writerows(zip(range(len(y)), y, p))


if __name__ == "__main__":
    if sys.argv[1] == "extract":
        extract(Path(sys.argv[2]), *sys.argv[3:])
    else:
        test(*map(Path, sys.argv[2:]))
