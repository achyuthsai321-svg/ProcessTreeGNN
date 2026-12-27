"""Local read-only scoring of new Windows Sysmon records. Research use only."""

import argparse, socket, hashlib, json, sys, time
from pathlib import Path
from datetime import datetime, timezone
from xml.etree import ElementTree as ET
import torch
from model import tensors
from weights import restore
from silrad import EMPTY, window

CHANNEL = "Microsoft-Windows-Sysmon/Operational"
ROOT = Path(__file__).resolve().parent
WIDTH = 67


def parse(xml):
    root = ET.fromstring(xml)
    sysnode = root.find("{*}System")
    if sysnode is None or sysnode.findtext("{*}Channel") != CHANNEL:
        raise ValueError("Expected a Sysmon Operational record")
    code = int(sysnode.findtext("{*}EventID"))
    if not 0 <= code <= 255:
        raise ValueError("Event ID outside the supported range")
    fields = {
        item.get("Name", "").lower(): item.text
        for item in root.findall("./{*}EventData/{*}Data")
    }

    def first(*keys):
        return next(
            (fields[k] for k in keys if fields.get(k) not in (None, "", "-")), EMPTY
        )

    return {
        "event.code": code,
        "ProcessGuid": first("processguid", "sourceprocessguid"),
        "ParentProcessGuid": first("parentprocessguid"),
        "TargetProcessGUID": first("targetprocessguid"),
        "TargetImage": first("targetimage"),
        "TargetObject": first("targetobject"),
        "ImageLoaded": first("imageloaded", "targetfilename"),
    }


class Stream:
    def __init__(self):
        torch.set_num_threads(2)
        base = ROOT / "study/full42"
        self.net = restore(base / "weights.npz")
        self.stats = json.loads((base / "scale.json").read_text())
        self.cut = json.loads((base / "metrics.json").read_text())["results"][1][
            "threshold"
        ]
        self.pending = []
        self.count = 0

    def push(self, row):
        self.pending.append(row)
        if len(self.pending) == WIDTH:
            return self.flush()

    @torch.no_grad()
    def flush(self):
        if not self.pending:
            return None
        n = len(self.pending)
        start = time.perf_counter()
        graph = window(self.pending, raw_objects=True)
        self.pending.clear()
        score = self.net(tensors(graph, self.stats, "cpu")).sigmoid().item()
        self.count += 1
        return dict(
            window=self.count,
            events=n,
            processes=len(graph["p"]), artifacts=len(graph["a"]), edges=len(graph["e"]),
            score=score,
            above_study_cutoff=score >= self.cut,
            compute_ms=round((time.perf_counter() - start) * 1000, 3),
        )


def demo():
    for i in range(2 * WIDTH):
        yield parse(
            f'<Event xmlns="http://schemas.microsoft.com/win/2004/08/events/event"><System><Channel>{CHANNEL}</Channel><EventID>7</EventID></System><EventData><Data Name="ProcessGuid">mock-{i%3}</Data><Data Name="ImageLoaded">example-{i%7}</Data></EventData></Event>'
        )


def main():
    p = argparse.ArgumentParser()
    p.add_argument(
        "--demo", action="store_true", help="Use generated event format examples"
    )
    p.add_argument("--state", type=Path, default=ROOT / "private/sysmon.sqlite3")
    p.add_argument("--once", action="store_true", help="Read one batch then exit")
    args = p.parse_args()
    stream = Stream()
    mode = "SIMULATED" if args.demo else "LIVE EXPERIMENTAL"
    print(
        mode, "| Not a malware verdict. No automatic actions. Ctrl+C stops collection."
    )
    print("Study cutoff", stream.cut, "| raw object features differ from training.")
    if not args.demo:
        from durable import Recovery
        base = ROOT / "study/full42"
        identity = hashlib.sha256(b"sysmon-v1" + socket.gethostname().encode() +
            b"".join((base / name).read_bytes() for name in ("weights.npz", "scale.json", "metrics.json"))).hexdigest()
        reader = Recovery(args.state, stream, parse, EMPTY, identity)
        try:
            last = 0
            while True:
                for result in reader.poll():
                    print(json.dumps(result), flush=True)
                if time.monotonic() - last >= 10 or not last or args.once:
                    cursor, _, pending, windows = reader.state()
                    print(datetime.now(timezone.utc).isoformat(), "reader active", cursor,
                          "pending", len(json.loads(pending)), "windows", windows, flush=True)
                    last = time.monotonic()
                if args.once:
                    return
                time.sleep(1)
        finally:
            reader.db.close()
    for event in demo():
        result = stream.push(event)
        if result:
            print(
                json.dumps(
                    dict(
                        mode=mode, utc=datetime.now(timezone.utc).isoformat(), **result
                    )
                ),
                flush=True,
            )
        elif len(stream.pending) in (1, 20, 40, 60):
            print(len(stream.pending), "/ 67 events", flush=True)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("Stopped. Committed live events remain in the checkpoint.")
    except (RuntimeError, OSError, ValueError) as ex:
        sys.exit(
            f"Scoring stopped. {ex}. Check the local Sysmon channel and read permissions."
        )
