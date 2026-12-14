"""Local read-only scoring of new Windows Sysmon records. Research use only."""

import argparse, ctypes as ct, json, sys, time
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


def records():
    """Pull only future records from the local channel, closing all handles."""
    if sys.platform != "win32":
        raise RuntimeError(
            "Windows required for live mode. Use --demo on other platforms."
        )
    from ctypes import wintypes as w

    dll = ct.WinDLL("wevtapi.dll", use_last_error=True)
    kernel = ct.WinDLL("kernel32.dll", use_last_error=True)
    H, D, B, S = w.HANDLE, w.DWORD, w.BOOL, w.LPCWSTR

    def api(lib, name, result, *args):
        fn = getattr(lib, name)
        fn.restype = result
        fn.argtypes = args
        return fn

    create = api(kernel, "CreateEventW", H, H, B, B, S)
    wait = api(kernel, "WaitForSingleObject", D, H, D)
    close = api(kernel, "CloseHandle", B, H)
    subscribe = api(dll, "EvtSubscribe", H, H, H, S, S, H, H, H, D)
    get = api(dll, "EvtNext", B, H, D, ct.POINTER(H), D, D, ct.POINTER(D))
    render = api(dll, "EvtRender", B, H, H, D, D, H, ct.POINTER(D), ct.POINTER(D))
    release = api(dll, "EvtClose", B, H)
    signal = create(None, False, False, None)
    if not signal:
        raise ct.WinError(ct.get_last_error())
    sub = None
    try:
        sub = subscribe(None, signal, CHANNEL, "*", None, None, None, 1)
        if not sub:
            raise ct.WinError(ct.get_last_error())
        print(
            "Subscribed to new Sysmon events. Waiting for 67 records per window.",
            flush=True,
        )
        while True:
            status = wait(signal, 500)
            if status == 258:
                continue
            if status != 0:
                raise ct.WinError(ct.get_last_error())
            while True:
                h = H()
                n = D()
                if not get(sub, 1, ct.byref(h), 0, 0, ct.byref(n)):
                    error = ct.get_last_error()
                    if error in (259, 1460):
                        break
                    raise ct.WinError(error)
                try:
                    size, props = D(), D()
                    if (
                        not render(None, h, 1, 0, None, ct.byref(size), ct.byref(props))
                        and ct.get_last_error() != 122
                    ):
                        raise ct.WinError(ct.get_last_error())
                    buf = ct.create_unicode_buffer(
                        size.value // ct.sizeof(ct.c_wchar) + 1
                    )
                    if not render(
                        None, h, 1, ct.sizeof(buf), buf, ct.byref(size), ct.byref(props)
                    ):
                        raise ct.WinError(ct.get_last_error())
                    event = parse(buf.value)
                finally:
                    release(h)
                yield event
    finally:
        if sub:
            release(sub)
        close(signal)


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
    args = p.parse_args()
    stream = Stream()
    mode = "SIMULATED" if args.demo else "LIVE EXPERIMENTAL"
    print(
        mode, "| Not a malware verdict. No automatic actions. Ctrl+C stops collection."
    )
    print("Study cutoff", stream.cut, "| raw object features differ from training.")
    for event in (demo() if args.demo else records()):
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
        print("Stopped. Any partial window was discarded.")
    except (RuntimeError, OSError, ValueError) as ex:
        sys.exit(
            f"Scoring stopped. {ex}. Check the local Sysmon channel and read permissions."
        )
