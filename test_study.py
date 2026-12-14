import csv, json, unittest
from pathlib import Path
from sklearn import metrics as m
import numpy as np
import torch
from silrad import window, EMPTY
from benchmark import batch, forward, scale
from model import tensors
from weights import restore

ROOT = Path(__file__).resolve().parent / "study"


def event(code):
    return dict(
        **{"event.code": str(code)},
        ProcessGuid="one",
        TargetObject=EMPTY,
        TargetImage=EMPTY,
        ImageLoaded=EMPTY,
        ParentProcessGuid="two",
        TargetProcessGUID="three"
    )


class Study(unittest.TestCase):
    def test_batch_and_compact(self):
        torch.set_num_threads(2)
        gs = [window([event(i) for i in [255, 10, 11, 7]]), window([event(1)])]
        stats = scale(gs, lambda x: x)
        net = restore(ROOT / "full42/weights.npz")
        with torch.no_grad():
            one = torch.stack([net(tensors(g, stats, "cpu")) for g in gs])
            many = forward(net, batch(gs, stats), "full")
        torch.testing.assert_close(one, many, atol=1e-5, rtol=1e-5)

    def test_label_not_a_feature(self):
        self.assertEqual(
            window([dict(event(7), **{"class": "0"})]),
            window([dict(event(7), **{"class": "1"})]),
        )

    def test_manifest(self):
        with (ROOT / "windows.csv").open() as f:
            rows = list(csv.DictReader(f))
        self.assertEqual(len(rows), 2925)
        self.assertEqual(sum(int(r["positives"]) for r in rows), 20710)
        self.assertEqual(int(rows[-1]["stop"]), 196840)
        self.assertEqual(int(rows[0]["start"]), 0)
        self.assertTrue(all(x["stop"] == y["start"] for x, y in zip(rows, rows[1:])))
        seen = set()
        for split, n in zip(["train", "validation", "test"], [1964, 479, 478]):
            retained = [
                r for r in rows if r["split"] == split and not r["earlier_split"]
            ]
            self.assertEqual(len(retained), n)
            hashes = {r["sha256"] for r in retained}
            self.assertFalse(seen & hashes)
            seen.update(hashes)

    def test_metrics(self):
        for name in ["full42", "full7", "full99", "no_attention", "no_messages"]:
            with (ROOT / name / "predictions.csv").open() as f:
                rows = [r for r in csv.DictReader(f) if r["split"] == "test"]
            self.assertEqual(len(rows), 478)
            y = np.array([int(r["label"]) for r in rows])
            for row in json.loads((ROOT / name / "metrics.json").read_text())[
                "results"
            ]:
                p = np.array([float(r[row["model"]]) for r in rows])
                self.assertAlmostEqual(row["F1"], m.f1_score(y, p >= row["threshold"]))
                self.assertAlmostEqual(row["AP"], m.average_precision_score(y, p))

    def test_transfer(self):
        with (ROOT / "full42/transfer.csv").open() as f:
            rows = list(csv.DictReader(f))
        stats = json.loads((ROOT / "full42/transfer.json").read_text())
        self.assertEqual(
            stats["threshold"],
            json.loads((ROOT / "full42/metrics.json").read_text())["results"][1][
                "threshold"
            ],
        )
        y = [int(r["label"]) for r in rows]
        p = [float(r["score"]) for r in rows]
        self.assertEqual(
            m.confusion_matrix(y, np.asarray(p) >= stats["threshold"]).tolist(),
            stats["confusion"],
        )
