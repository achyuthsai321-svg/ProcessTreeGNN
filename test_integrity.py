import json
import tempfile
import unittest
from pathlib import Path
from integrity import checked_manifest, records, purge, SPLITS, pair_counts
from evaluate import evaluate

ROOT = Path(__file__).resolve().parent / "audit"


class IntegrityTests(unittest.TestCase):
    def test_unsafe_path(self):
        with tempfile.TemporaryDirectory() as root:
            path = Path(root) / "review.csv"
            path.write_text("id\n../secret\n")
            with self.assertRaisesRegex(ValueError, "graph ID"):
                checked_manifest(path)

    def test_duplicate_and_overlap(self):
        rows = [dict(id=str(i), split=s, label=str(i%2), sha256=str(i))
                for i, s in enumerate(s for s in SPLITS for _ in range(2))]
        keys = [{r["id"]} for r in rows]
        rows.extend([dict(rows[0], sha256="a"), dict(rows[1], sha256="a"),
                     dict(rows[4], sha256="b")])
        kept, dropped, split_keys = purge(rows, keys + [set(), set(), {"1"}])
        self.assertEqual(len(kept), 6)
        self.assertEqual(len(dropped), 3)
        self.assertFalse(any(pair_counts(split_keys).values()))

    def test_missing_class(self):
        with self.assertRaisesRegex(ValueError, "class"):
            purge([], [])

    def test_partition_coverage(self):
        original = checked_manifest(ROOT / "retrained/windows.csv", contiguous=True)
        retained = checked_manifest(ROOT / "retained_manifest.csv")
        excluded = records(ROOT / "exclusions.csv")
        ids = [r["id"] for r in retained + excluded]
        self.assertCountEqual(ids, [r["id"] for r in original])
        self.assertEqual(len(set(r["sha256"] for r in retained)), len(retained))
        self.assertEqual([sum(r["split"] == s for r in retained) for s in SPLITS],
                         [1962, 201, 300])
        self.assertEqual(retained, records(ROOT / "strict/windows.csv"))

    def test_recalculate_all_metrics(self):
        for study in ("strict", "retrained"):
            folder = ROOT / study / "full42"
            pred = records(folder / "predictions.csv")
            expected = [r for r in records(folder.parent / "windows.csv")
                        if r["split"] != "train" and not r["earlier_split"]]
            for row, truth in zip(pred, expected, strict=True):
                for k in ("id", "source", "label", "split", "group"):
                    self.assertEqual(row[k], truth[k])
                row["label"] = int(row["label"])
            with tempfile.TemporaryDirectory() as tmp:
                calculated = evaluate(pred, tmp)
            saved = json.loads((folder / "metrics.json").read_text())["results"]
            for a,b in zip(calculated, saved, strict=True):
                for k,v in a.items():
                    if isinstance(v, str):
                        self.assertEqual(v, b[k])
                    else:
                        self.assertAlmostEqual(v, b[k], places=7)

    def test_replay_alignment(self):
        actual = records(ROOT / "strict/replay.csv")
        rows = records(ROOT / "strict/full42/predictions.csv")
        for a,b in zip(actual, [r for r in rows if r["split"]=="test"], strict=True):
            self.assertEqual(a["id"], b["id"])
            self.assertAlmostEqual(float(a["score"]), float(b["gnn"]), places=5)
