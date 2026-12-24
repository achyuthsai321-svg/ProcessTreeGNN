"""Construct an alternative, labelled event-window benchmark from SILRAD v1."""

import csv, hashlib, gzip, json, io, zipfile, sys, math
from pathlib import Path
from urllib.request import urlopen
from data import Graph
from collections import Counter

URL = "https://zenodo.org/api/records/17104902/files/JamilIsp/SILRAD-dataset-SILRAD-1.0.zip/content"
SHA = "fc1cde7902ad62116f1ed8915ef9b762bc83abfbc6ac40f5bae5b001a08a6e6b"
EMPTY = "-0.025142908"
N = 196840
WINDOWS = 2925


def read(path=None):
    if path is None:
        try:
            with urlopen(URL, timeout=150) as f:
                archive = f.read(5000001)
            if len(archive)>5000000: raise ValueError("Archive too large")
            with zipfile.ZipFile(io.BytesIO(archive)) as z:
                name=next(n for n in z.namelist() if n.endswith("/SILRAD-dataset.zip"))
                if z.getinfo(name).file_size>5000000: raise ValueError("Inner archive too large")
                inner=z.read(name)
        except OSError:
            # Publisher's public mirror; the exact CSV digest below is mandatory.
            with urlopen("https://raw.githubusercontent.com/JamilIsp/SILRAD-dataset/main/SILRAD-dataset.zip", timeout=150) as f:
                inner=f.read(5000001)
            if len(inner)>5000000: raise ValueError("Archive too large")
        with zipfile.ZipFile(io.BytesIO(inner)) as z:
            if z.getinfo("fasttext-all-nofamily.csv").file_size>100000000: raise ValueError("CSV too large")
            raw = z.read("fasttext-all-nofamily.csv")
    else:
        raw = Path(path).read_bytes()
    if hashlib.sha256(raw).hexdigest() != SHA:
        raise ValueError("SILRAD CSV checksum mismatch")
    return csv.DictReader(io.TextIOWrapper(io.BytesIO(raw), encoding="utf8"))


def window(events, raw_objects=False):
    g = Graph()

    def proc(key):
        return g.add(key, True, [[0, 0, 0], [0.0, 0.0, 0.0, 0.0], [1]])

    for i, d in enumerate(events):
        code = int(d["event.code"])
        guid = d["ProcessGuid"]
        p = proc(guid if guid != EMPTY else ("unknown", i))
        if code == 1 and d["ParentProcessGuid"] != EMPTY:
            g.link(p, proc(d["ParentProcessGuid"]), code, i)
        elif code in (8, 10) and d["TargetProcessGUID"] != EMPTY:
            g.link(p, proc(d["TargetProcessGUID"]), code, i)
        else:
            field = next(
                (
                    k
                    for k in ("TargetObject", "ImageLoaded", "TargetImage")
                    if d[k] != EMPTY
                ),
                None,
            )
            val = float(d[field]) if field and not raw_objects else 0.0
            typ = {None: 0, "TargetObject": 1, "ImageLoaded": 2, "TargetImage": 3}[
                field
            ]
            a = g.add(
                (code, field, d[field] if field else None),
                False,
                [
                    [min(code, 127), typ, 0, 0, 0, 0, 0],
                    [val, 0.0, 0.0, 0.0, 0.0],
                    [code + 2],
                ],
            )
            if code in (11, 12, 13, 15, 17, 23):
                g.link(a, p, code, i)
            else:
                g.link(p, a, code, i)
    result = g.export()
    for key, rows in [("p", g.p), ("a", g.a)]:
        for j, (_, nums, tok) in enumerate(rows):
            idx = j if key == "p" else -1 - j
            inc = [edge for edge in result["e"] if edge[1] == idx]
            out = [edge for edge in result["e"] if edge[0] == idx]
            nums[-4:] = [
                len(inc),
                len(out),
                sum(e[4] for e in inc),
                sum(e[4] for e in out),
            ]
    return result


def build(folder, path=None):
    rows = iter(read(path))
    folder.mkdir(parents=True, exist_ok=False)
    seen = {}
    counts = Counter()
    dups = Counter()
    with (folder / "review.csv").open("w", newline="") as f:
        w = csv.writer(f)
        w.writerow(
            "id group source label split start stop positives sha256 earlier_split".split()
        )
        for i in range(WINDOWS):
            a, b = i * N // WINDOWS, (i + 1) * N // WINDOWS
            events = [next(rows) for _ in range(b - a)]
            positives = sum(int(r["class"]) for r in events)
            key = f"w{i:04d}"
            split = "train" if i < 1964 else "validation" if i < 2445 else "test"
            g = window(events)
            raw = json.dumps(g, separators=(",", ":")).encode()
            fp = hashlib.sha256(raw).hexdigest()
            earlier = seen.setdefault(fp, split)
            if earlier != split:
                dups[split] += 1
            counts[split, int(positives > 0)] += 1
            w.writerow(
                [
                    key,
                    split + "-" + str(i // 32),
                    "SILRAD",
                    int(positives > 0),
                    split,
                    a,
                    b,
                    positives,
                    fp,
                    earlier if earlier != split else "",
                ]
            )
            with gzip.open(folder / (key + ".json.gz"), "wb") as h:
                h.write(raw)
    assert next(rows, None) is None
    print(counts, dups, len(seen))


if __name__ == "__main__":
    build(Path(sys.argv[1]), *sys.argv[2:])
