import json
import math
import os
from pathlib import Path
import platform
import subprocess
import sys
import tempfile
import time
import unittest
from xml.etree import ElementTree as ET

from durable import Recovery, query
from live import Stream, demo, parse, EMPTY, WIDTH, CHANNEL


class Restart(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path = Path(temp.name) / "test.sqlite3"
        self.events = [(i, str(i)) for i in range(1, 69)]
        self.start()
        self.reader.poll(lambda _: self.events[:1])

    def start(self):
        def mock(xml):
            return dict(next(demo()), ProcessGuid="private-guid-"+xml)
        self.reader = Recovery(self.path, Stream(), mock, EMPTY, "test")
        self.addCleanup(self.reader.db.close)

    def test_restart_and_repeat(self):
        self.reader.poll(lambda _: self.events[:20])
        self.assertNotIn("private-guid", self.reader.state()[2])
        self.reader.db.close()
        self.start()
        self.assertEqual(len(json.loads(self.reader.state()[2])), 19)
        result, = self.reader.poll(lambda cursor: self.events[cursor-1:])
        self.assertEqual(result["events"], WIDTH)
        self.assertEqual(self.reader.poll(lambda _: self.events[-1:]), [])
        self.assertEqual(self.reader.state()[3], 1)

    def test_failure_rolls_back(self):
        self.reader.poll(lambda _: self.events[:-1])
        before = self.reader.state()
        self.reader.stream.flush = lambda: 1/0
        with self.assertRaises(ZeroDivisionError):
            self.reader.poll(lambda _: self.events[-2:])
        self.assertEqual(self.reader.state(), before)

    def test_missing_anchor_or_gap(self):
        for rows in ([], [(1,"changed")], self.events[:1]+self.events[2:]):
            with self.assertRaises(RuntimeError):
                self.reader.poll(lambda _: rows)
            self.assertEqual(self.reader.state()[0], 1)


@unittest.skipUnless(sys.platform == "win32" and (__name__ == "__main__" or os.getenv("PTG_LIVE") == "1"),
                     "Opt in on Windows with a readable Sysmon channel")
class WindowsActivity(unittest.TestCase):
    def test_live_restart(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "windows.sqlite3"
            def open_reader():
                reader = Recovery(path, Stream(), parse, EMPTY, "integration")
                self.addCleanup(reader.db.close)
                return reader
            reader = open_reader()
            reader.poll()
            initial = reader.state()[0]
            known = {}
            def generate(n):
                for _ in range(n):
                    proc = subprocess.Popen([os.path.join(os.environ["SystemRoot"],"System32","whoami.exe")],
                                            stdout=subprocess.DEVNULL)
                    self.assertEqual(proc.wait(timeout=10), 0)
                    known[proc.pid] = True
            generate(12)
            deadline = time.monotonic()+60
            while reader.state()[0] == initial and time.monotonic()<deadline:
                reader.poll(lambda after: query(after, 7))
                time.sleep(.5)
            self.assertTrue(0 < len(json.loads(reader.state()[2])) < WIDTH)
            stop = reader.state()[0]
            reader.db.close()
            generate(140)
            reader = open_reader()
            self.assertEqual(reader.state()[0], stop)
            results, clean = [], {}
            deadline = time.monotonic()+90
            while time.monotonic()<deadline:
                def collect(after):
                    batch = query(after)
                    for rid, xml in batch:
                        if rid <= stop:
                            continue
                        root = ET.fromstring(xml)
                        if root.findtext("./{*}System/{*}EventID") != "1":
                            continue
                        fields = {v.get("Name"):v.text for v in root.findall("./{*}EventData/{*}Data")}
                        if (int(fields.get("ProcessId","0")) in known
                                and fields.get("Image","").lower().endswith("\\whoami.exe")
                                and int(fields.get("ParentProcessId","0")) == os.getpid()):
                            clean[rid] = parse(xml)
                    return batch
                results.extend(reader.poll(collect))
                if len(clean)>=2*WIDTH and results:
                    break
                time.sleep(.5)
            self.assertTrue(results)
            self.assertEqual(results[0]["last_record"], initial+WIDTH)
            self.assertTrue(all(r["edges"] and r["processes"] and math.isfinite(r["score"]) for r in results))
            self.assertGreaterEqual(len(clean), 2*WIDTH)
            model = Stream()
            benign = [r for event in clean.values() if (r:=model.push(event))]
            print(json.dumps(dict(os=platform.platform(), channel=CHANNEL,
                recovered=reader.state()[0]-stop, live_windows=len(results),
                first_graph=results[0], controlled_windows=len(benign),
                controlled_flags=sum(r["above_study_cutoff"] for r in benign),
                threshold=model.cut)), flush=True)


if __name__ == "__main__":
    suite = unittest.main(verbosity=2, exit=False)
    if suite.result.skipped or not suite.result.wasSuccessful():
        sys.exit(1)
