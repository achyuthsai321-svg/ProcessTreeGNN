"""Parse inert trace files. Export numeric graphs only."""

import json, csv, math, hashlib, re, zlib, gzip, sys, zipfile, io
from datetime import datetime
from pathlib import Path
from collections import Counter, defaultdict
from model import P, A, VOCAB, EVENT


def sha(x):
    return hashlib.sha256(x.encode()).hexdigest()


def bucket(x, size):
    return zlib.crc32(str(x).lower().encode()) % size


def node(kind, path="", cmd="", sub="", local="", remote="", port=0):
    process = kind == "P"
    path = str(path or "").lower().replace("\\", "/")
    parts = path.split("/")
    ext = parts[-1].rsplit(".", 1)[1] if "." in parts[-1] else ""
    category = next(
        (
            x
            for x in ["windows", "users", "program files", "temp", "device", "system32"]
            if x in parts
        ),
        "other",
    )
    if process:
        cat = [category, ext]
        sizes = P
        nums = [len(path), len(cmd), len(parts) - 1, len(parts[-1])]
    else:
        cat = [kind, sub, category, ext, parts[0] if parts[0].startswith("hk") else ""]
        sizes = A
        nums = [
            len(path),
            len(parts) - 1,
            int(port) if str(port).isdigit() else 0,
            len(local),
            len(remote),
        ]
    cats = [bucket(x, s) for x, s in zip(cat, sizes)] + (
        [int(bool(cmd))] if process else [int(bool(local)), int(bool(remote))]
    )
    bag = []
    for field, value in [("path", path), ("cmd", cmd), ("type", kind), ("sub", sub)]:
        for word in re.findall("[a-z0-9_]+", str(value).lower()):
            word = re.sub(r"[0-9a-f]{12,}|\d+", "N", word)
            bag.append(bucket(field + "=" + word, VOCAB))
    return [cats, [math.log1p(max(0, n)) for n in nums], bag[: 96 if process else 32]]


class Graph:
    def __init__(self):
        self.ids = {}
        self.p = []
        self.a = []
        self.edges = {}

    def add(self, key, proc, features):
        if (proc, key) not in self.ids:
            self.ids[proc, key] = len(self.p) if proc else -1 - len(self.a)
            (self.p if proc else self.a).append(features)
        return self.ids[proc, key]

    def link(self, u, v, action, time):
        r = {(True, False): 0, (False, True): 1, (True, True): 2, (False, False): 3}[
            u >= 0, v >= 0
        ]
        key = u, v, r, bucket(action, EVENT)
        s = self.edges.setdefault(key, [0, time, time, 0.0])
        s[0] += 1
        s[1] = min(time, s[1])
        s[2] = max(time, s[2])
        s[3] += time

    def export(self):
        if not self.p or not self.edges:
            raise ValueError("No usable process graph")
        start = min(v[1] for v in self.edges.values())
        span = max(max(v[2] for v in self.edges.values()) - start, 1e-9)
        return dict(
            p=self.p,
            a=self.a,
            e=[
                [
                    *key,
                    math.log1p(n),
                    *((x - start) / span for x in (lo, hi, total / n)),
                ]
                for key, (n, lo, hi, total) in self.edges.items()
            ],
        )


def dot(lines, skips):
    graph = Graph()
    ids = {}
    for line in lines:
        m = re.match(
            r'\s*"([^"]+)"(?:\s*->\s*"([^"]+)")?\s*\[.*?label="(.*?)"\s+(?:color|shape|style)=',
            line,
        )
        if not m:
            if "->" in line:
                skips["unparsed"] += 1
            continue
        a, b, raw = m.groups()
        d = dict(item.split(":", 1) for item in raw.split("\\n") if ":" in item)
        typ = d.get("type")
        if not b:
            if typ in ("Process", "Artifact"):
                proc = typ == "Process"
                ids[a] = graph.add(
                    a,
                    proc,
                    node(
                        "P" if proc else d.get("class", "artifact"),
                        d.get("imagepath", d.get("path", "")),
                        d.get("commandline", ""),
                        d.get("subtype", ""),
                        d.get("local host", ""),
                        d.get("remote host", ""),
                        d.get("remote port", 0),
                    ),
                )
            continue
        if (
            a not in ids
            or b not in ids
            or typ not in ("Used", "WasGeneratedBy", "WasTriggeredBy", "WasDerivedFrom")
        ):
            skips[str(typ)] += 1
            continue
        try:
            t = (
                datetime.strptime(d["datetime"], "%m/%d/%Y %I:%M:%S %p")
                - datetime(1970, 1, 1)
            ).total_seconds()
        except (ValueError, KeyError):
            t = 0
            skips["timestamp_fallback"] += 1
        graph.link(ids[a], ids[b], d.get("operation", typ), t)
    return graph.export()


def ecar(lines, skips):
    windows = defaultdict(Graph)
    for line in lines:
        if not line.strip():
            continue
        d = json.loads(line)
        a, b, host = d.get("actorID"), d.get("objectID"), d.get("hostname")
        if not (a and b and host):
            skips["missing"] += 1
            continue
        stamp = d.get("timestamp_ms", d.get("timestamp"))
        if isinstance(stamp, str) and not stamp.isdigit():
            dt = datetime.fromisoformat(stamp)
            if not dt.tzinfo:
                raise ValueError("Missing timezone")
            t = dt.timestamp()
        else:
            t = int(stamp) / 1000
        kind, action = d["object"].upper(), d["action"].upper()
        child = kind == "PROCESS" and action in ("CREATE", "START")
        if not child and (
            kind not in ("FILE", "REGISTRY", "REGISTRYKEY", "KEY", "MODULE", "FLOW")
            or action
            not in (
                "WRITE",
                "CREATE",
                "MODIFY",
                "EDIT",
                "RENAME",
                "READ",
                "OPEN",
                "LOAD",
                "START",
                "MESSAGE",
                "QUERY",
            )
        ):
            skips[kind + "/" + action] += 1
            continue
        g = windows[sha(host.lower()), int(t // 3600)]
        props = d.get("properties") or {}
        p = g.add(
            a,
            True,
            node("P", props.get("image_path", ""), props.get("command_line") or ""),
        )
        if child:
            q = g.add(b, True, node("P", props.get("child_image_path", "")))
        else:
            q = g.add(
                b,
                False,
                node(
                    kind,
                    props.get("file_path")
                    or props.get("key")
                    or props.get("module_path", ""),
                    "",
                    props.get("l4protocol", ""),
                    props.get("src_ip") or "",
                    props.get("dest_ip") or "",
                    props.get("dest_port", 0),
                ),
            )
        u, v = (
            (q, p)
            if child or action in ("WRITE", "CREATE", "MODIFY", "EDIT", "RENAME")
            else (p, q)
        )
        g.link(u, v, action, t)
    for (group, hour), g in windows.items():
        yield group, str(hour), g.export()


def build(folder, out):
    out.mkdir(parents=True, exist_ok=False)
    skips = Counter()
    seen = set()
    with (out / "review.csv").open("w", newline="") as f:
        w = csv.writer(f)
        w.writerow("id group source label split evidence".split())

        def save(key, group, source, g):
            if key in seen:
                raise ValueError("Duplicate sample or split host-hour: " + key)
            seen.add(key)
            with gzip.open(out / (key + ".json.gz"), "wt") as fp:
                json.dump(g, fp, separators=(",", ":"))
            w.writerow([key, group, source, "", "", ""])

        def ingest(name, lines):
            key = Path(name).stem.lower()
            if not re.fullmatch("[0-9a-f]{64}", key):
                raise ValueError("Use sample SHA256 filenames")
            try:
                graph = dot(lines, skips)
            except ValueError as ex:
                skips[key + " " + str(ex)] += 1
                return
            save(key, key, "REPROD", graph)

        for path in sorted(folder.rglob("*")):
            if not path.is_file():
                continue
            if path.name == "dots.zip":
                with zipfile.ZipFile(path) as z:
                    for name in sorted(z.namelist()):
                        if name.endswith(".dot"):
                            with z.open(name) as raw:
                                ingest(
                                    name,
                                    io.TextIOWrapper(
                                        raw, errors="replace", encoding="utf8"
                                    ),
                                )
            elif path.name.endswith(
                (".dot", ".jsonl", ".json", ".json.gz", ".jsonl.gz")
            ):
                with (gzip.open if path.suffix == ".gz" else open)(
                    path, "rt", encoding="utf8", errors="replace"
                ) as lines:
                    if path.suffix == ".dot":
                        ingest(path.name, lines)
                    else:
                        for group, hour, g in ecar(lines, skips):
                            save(group + "-" + hour, group, "OpTC", g)
    (out / "skipped.json").write_text(json.dumps(skips, indent=2))
    print(len(seen), "graphs", skips)
    if not seen:
        raise ValueError("Empty input")


if __name__ == "__main__":
    build(Path(sys.argv[1]), Path(sys.argv[2]))
