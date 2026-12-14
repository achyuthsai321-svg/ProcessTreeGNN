"""Read-only local process activity dashboard. No network listener."""

from pathlib import Path
from datetime import datetime
import time, webbrowser, argparse, json, os
from collections import deque, Counter
import psutil


def snapshot():
    result = {}
    for proc in psutil.process_iter():
        try:
            with proc.oneshot():
                key = (proc.pid, proc.create_time())
                result[key] = proc.ppid()
        except (psutil.Error, OSError):
            continue
    return result


def summary(old, new):
    pids = {k[0] for k in new}
    links = [
        (pid, ppid)
        for (pid, _), ppid in new.items()
        if ppid in pids and pid != ppid and ppid > 0
    ]
    return dict(
        time=datetime.now().astimezone().isoformat(timespec="seconds"),
        processes=len(new),
        links=len(links),
        started=len(new.keys() - old.keys()) if old is not None else 0,
        exited=len(old.keys() - new.keys()) if old is not None else 0,
        parents=Counter(p for _, p in links).most_common(8),
    )


def render(history, interval):
    last = history[-1]
    cards = "".join(
        f"<article>{k.title()}<strong>{last[k]}</strong></article>"
        for k in ("processes", "links", "started", "exited")
    )
    ranks = "".join(
        f"<p>PID {pid} &nbsp; · &nbsp; {n} children</p>" for pid, n in last["parents"]
    )
    rows = "".join(
        f"<tr><td>{x['time']}</td><td>{x['processes']}</td><td>{x['started']}</td><td>{x['exited']}</td></tr>"
        for x in reversed(history)
    )
    return f"""<!doctype html><meta charset="utf-8"><meta http-equiv="refresh" content="{interval}">
    <title>ProcessTreeGNN | Activity</title><style>
    body{{margin:5% auto;padding:0 5%;max-width:1050px;background:#0c1826;color:#ecf4fb;font:16px system-ui}}b,strong{{color:#70dfc7}}strong{{display:block;font-size:36px}}section{{display:grid;grid-template-columns:repeat(auto-fit,minmax(140px,1fr));gap:12px}}article{{background:#192f45;border-radius:12px;padding:22px}}td,th{{text-align:left;padding:9px;border-bottom:1px solid #304458}}table{{width:100%}}small{{color:#bad0e7}}</style>
    <b>PROCESS TREE GNN &nbsp; / &nbsp; LOCAL TELEMETRY</b><h1>Process activity</h1>
    <p>Last sample &nbsp; {last['time']} · {interval}s polling · Check the timestamp for stale data.</p>
    <section>{cards}</section><p>Started and exited count changes since the previous snapshot. No threat verdict is issued.</p>
    <h2>Parents with the most visible children</h2>{ranks or 'No linked processes in this sample.'}
    <h2>Recent samples</h2><table><tr><th>Local time</th><th>Processes</th><th>Started</th><th>Exited</th></tr>{rows}</table>
    <small>Read-only · No command lines, paths or file contents collected. Short-lived processes may be missed.</small>"""


def run(interval=3, count=0, browser=False, folder=Path("private/live")):
    folder.mkdir(parents=True, exist_ok=True)
    page = folder / "index.html"
    history = deque(maxlen=60)
    old = None
    print(page.resolve())
    while True:
        new = snapshot()
        s = summary(old, new)
        old = new
        history.append(s)
        for path, body in [
            (page, render(history, interval)),
            (folder / "activity.json", json.dumps(list(history), indent=2)),
        ]:
            tmp = path.with_suffix(".tmp")
            tmp.write_text(body, encoding="utf8")
            os.replace(tmp, path)
        print(s["time"], s["processes"], "processes", s["links"], "links", flush=True)
        if browser:
            webbrowser.open(page.resolve().as_uri())
            browser = False
        if count == 1:
            break
        if count:
            count -= 1
        time.sleep(interval)


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--interval", type=int, default=3)
    p.add_argument("--count", type=int, default=0)
    p.add_argument("--browser", action="store_true")
    args = p.parse_args()
    if args.interval < 1 or args.count < 0:
        p.error("Use positive seconds and nonnegative count")
    try:
        run(**vars(args))
    except KeyboardInterrupt:
        print("Stopped.")
