"""Check pilot provenance and compare a node-count-only classifier."""

import csv, json, gzip, hashlib, sys
from pathlib import Path
from sklearn.tree import DecisionTreeClassifier
from evaluate import audit


def validate(folder, manifest):
    with manifest.open() as f:
        rows = list(csv.DictReader(f))
    sizes = []
    for r in rows:
        r["label"] = int(r["label"])
        with gzip.open(folder / (r["id"] + ".json.gz")) as f:
            g = json.load(f)
        if (
            hashlib.sha256(json.dumps(g, sort_keys=True).encode()).hexdigest()
            != r["sha256"]
        ):
            raise ValueError("Graph digest mismatch")
        sizes.append([len(g["p"]) + len(g["a"])])
    print("Single-class sources:", audit(rows, True))

    def part(split):
        return list(
            zip(*[(s, r["label"]) for r, s in zip(rows, sizes) if r["split"] == split])
        )

    model = DecisionTreeClassifier(max_depth=1, random_state=42).fit(*part("train"))
    print("Training node-count cutoff:", model.tree_.threshold[0])
    print("Test accuracy from node count alone:", model.score(*part("test")))


if __name__ == "__main__":
    validate(*map(Path, sys.argv[1:]))
