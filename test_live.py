import unittest
from live import parse, Stream, demo, CHANNEL, WIDTH
from silrad import EMPTY


class LiveTests(unittest.TestCase):
    def test_namespace_and_source(self):
        record = parse(
            f'<Event xmlns="urn:test"><System><Channel>{CHANNEL}</Channel><EventID>10</EventID></System><EventData><Data Name="SourceProcessGUID">x</Data><Data Name="TargetProcessGuid">y</Data></EventData></Event>'
        )
        self.assertEqual(record["ProcessGuid"], "x")
        self.assertEqual(record["TargetProcessGUID"], "y")
        self.assertEqual(record["TargetObject"], EMPTY)

    def test_wrong_channel(self):
        with self.assertRaises(ValueError):
            parse("<Event><System><Channel>System</Channel></System></Event>")

    def test_windows(self):
        model = Stream()
        records = list(demo())
        results = [model.push(event) for event in records]
        self.assertEqual([i for i, r in enumerate(results, 1) if r], [WIDTH, WIDTH * 2])
        self.assertFalse(model.pending)
        self.assertIsNone(model.flush())
        self.assertNotIn("ProcessGuid", results[-1])
        self.assertTrue(0 <= results[-1]["score"] <= 1)

    def test_partial(self):
        model = Stream()
        self.assertIsNone(model.push(next(demo())))
        self.assertEqual(model.flush()["events"], 1)
