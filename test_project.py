import unittest, tempfile, json, torch
from pathlib import Path
from collections import Counter
from data import Graph, node, ecar, dot
from model import ProcessTreeGNN, tensors, sample
from train import features, scale
from evaluate import audit, evaluate
from monitor import summary, render
from fetch import unpack


def fixture():
    g = Graph()
    p = g.add("p", True, node("P", "app.exe"))
    q = g.add("q", True, node("P", "worker.exe"))
    a = g.add("a", False, node("File", "a.txt"))
    b = g.add("b", False, node("File", "b.txt"))
    for u, v in [(p, a), (b, p), (q, p), (a, b)]:
        g.link(u, v, "event", 1)
    return g.export()


class Checks(unittest.TestCase):
    def test_architecture(self):
        torch.set_num_threads(2)
        net = ProcessTreeGNN()
        self.assertEqual(sum(t.numel() for t in net.parameters()), 17652434)
        g = fixture()
        stats = scale([g], lambda x: x)
        data = tensors(g, stats, "cpu")
        self.assertEqual(len(data[-1]), 8)
        self.assertEqual(len(features(g, stats)), 981)
        out = net(data)
        self.assertTrue(torch.isfinite(out))
        out.backward()
        self.assertTrue(all(t.grad is not None for t in net.parameters()))

    def test_sampling(self):
        g = fixture()
        g["p"] *= 600
        g["a"] *= 3000
        g["e"] *= 13000
        a = sample(g)
        self.assertEqual(a, sample(g))
        self.assertLessEqual(len(a["p"]), 1024)
        self.assertLessEqual(len(a["a"]), 4096)
        self.assertLessEqual(len(a["e"]), 50000)

    def test_ecar(self):
        lines = [
            json.dumps(
                dict(
                    actorID="a",
                    objectID="b",
                    hostname="h",
                    timestamp_ms=t,
                    object="FILE",
                    action="WRITE",
                )
            )
            for t in (0, 3600000)
        ]
        a, b = ecar(lines, Counter())
        self.assertEqual(a[0], b[0])
        self.assertNotEqual(a[1], b[1])
        self.assertEqual(a[2]["e"][0][:3], [-1, 0, 1])

    def test_dot(self):
        g = dot(
            [
                '"a" [label="type:Process" shape="box"];',
                '"b" [label="type:Process" shape="box"];',
                '"a" -> "b" [label="type:WasTriggeredBy" color="blue" style="solid"];',
            ],
            Counter(),
        )
        self.assertEqual(g["e"][0][:3], [0, 1, 2])

    def test_group(self):
        with self.assertRaisesRegex(ValueError, "Group crosses"):
            audit(
                [
                    dict(id=str(i), group="same", source="test", label=i, split=s)
                    for i, s in enumerate(["test", "validation"])
                ]
            )

    def test_threshold(self):
        rows = [
            dict(
                id=str(i),
                group=str(i),
                source="simulation",
                split="test" if i >= 2 else "validation",
                label=i % 2,
                baseline=0.958599 if i % 2 else 0.041401,
                gnn=0.8 if i % 2 else 0.2,
            )
            for i in range(4)
        ]
        with tempfile.TemporaryDirectory() as out:
            a = evaluate(rows, out)
            self.assertEqual(a[3]["F1"], 1)
            self.assertEqual(a[5]["F1"], 0)
            rows[-1]["gnn"] = 0.3
            self.assertEqual(evaluate(rows, out)[1]["threshold"], 0.8)

    def test_reused_pid(self):
        row = summary({(3, 1): 1}, {(3, 2): 1, (1, 0): 0})
        self.assertEqual((row["started"], row["exited"], row["links"]), (2, 1, 1))
        self.assertIn("PID 1", render([row], 3))

    def test_archive(self):
        with self.assertRaises(ValueError):
            unpack(b"invalid", {})


if __name__ == "__main__":
    unittest.main()
