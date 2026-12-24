"""Dataset integrity and exact encoded-identifier purge; no raw IDs are persisted."""
import argparse, csv, hashlib, json, re, shutil
from collections import Counter, defaultdict
from pathlib import Path

SPLITS = ("train", "validation", "test")
FIELDS = ("ProcessGuid", "ParentProcessGuid", "TargetProcessGUID")

def records(path):
    with Path(path).open(newline="", encoding="utf-8-sig") as f:
        return list(csv.DictReader(f))

def checked_manifest(path, contiguous=False):
    rows = records(path)
    if not rows:
        raise ValueError("Empty manifest")
    seen = set()
    prev = 0
    for r in rows:
        key = r["id"]
        if not re.fullmatch(r"[a-zA-Z0-9_-]{1,128}", key) or key in seen:
            raise ValueError("Invalid or duplicate graph ID")
        seen.add(key)
        if r["split"] not in SPLITS or r["label"] not in ("0", "1"):
            raise ValueError("Invalid partition or label")
        if not re.fullmatch(r"[0-9a-f]{64}", r["sha256"]):
            raise ValueError("Invalid SHA-256")
        if contiguous:
            a,b,p = (int(r[k]) for k in ("start","stop","positives"))
            if a != prev or b <= a or not 0 <= p <= b-a or int(p>0)!=int(r["label"]):
                raise ValueError("Invalid window boundaries or label")
            prev=b
    return rows

def purge(rows, keys):
    """Remove all repeated digests (without using labels), then earlier-partition overlaps."""
    counts = Counter(r["sha256"] for r in rows)
    previous = set()
    kept, exclusions, split_keys = [], [], {}
    for split in SPLITS:
        current=set()
        for r, ids in zip(rows, keys, strict=True):
            if r["split"] != split:
                continue
            reason = "repeated_digest" if counts[r["sha256"]]>1 else (
                "earlier_encoded_guid_overlap" if ids & previous else "")
            if reason:
                exclusions.append(dict(id=r["id"], split=split, reason=reason))
                continue
            kept.append(dict(r, earlier_split=""))
            current.update(ids)
        split_keys[split]=current
        previous.update(current)
    for s in SPLITS:
        if {r["label"] for r in kept if r["split"]==s}!={"0","1"}:
            raise ValueError("Purging removed a class; obtain a better dataset")
    return kept, exclusions, split_keys

def pair_counts(d):
    return {f"{a}:{b}":len(d[a]&d[b]) for i,a in enumerate(SPLITS) for b in SPLITS[i+1:]}

def run(csv_path, graph_dir, dest, audit_path):
    from silrad import SHA, EMPTY, N, WINDOWS, window
    h=hashlib.sha256()
    with open(csv_path,"rb") as src:
        for chunk in iter(lambda:src.read(1<<20),b""): h.update(chunk)
    if h.hexdigest()!=SHA:
        raise ValueError("Source CSV checksum mismatch")
    rows=checked_manifest(graph_dir/"review.csv", contiguous=True)
    if len(rows)!=WINDOWS or int(rows[-1]["stop"])!=N:
        raise ValueError("Unexpected source window count")
    keys=[set() for _ in rows]
    original={s:set() for s in SPLITS}
    with open(csv_path,encoding="utf8",newline="") as f:
        reader=csv.DictReader(f)
        for i,r in enumerate(rows):
            if (r["id"] != f"w{i:04d}" or r["source"] != "SILRAD"
                or int(r["start"]) != i*N//WINDOWS or int(r["stop"]) != (i+1)*N//WINDOWS
                or r["split"] != ("train" if i<1964 else "validation" if i<2445 else "test")):
                raise ValueError("Source manifest differs from protocol")
            events=[]
            pos=0
            for _ in range(int(r["stop"])-int(r["start"])):
                event=next(reader)
                events.append(event)
                if event["class"] not in ("0","1"): raise ValueError("Nonbinary class")
                pos+=int(event["class"])
                keys[i].update(event[k] for k in FIELDS if event[k] not in ("",EMPTY))
            if pos!=int(r["positives"]): raise ValueError("Manifest label mismatch")
            raw=json.dumps(window(events),separators=(",",":")).encode()
            if hashlib.sha256(raw).hexdigest()!=r["sha256"]:
                raise ValueError("Graph differs from source events")
            original[r["split"]].update(keys[i])
        if next(reader,None) is not None: raise ValueError("Unexpected extra records")
    kept, exclusions, split_keys=purge(rows, keys)
    # Verify numeric graph bytes through the same validator used by training.
    from benchmark import load
    load(graph_dir)
    dest.mkdir(parents=True,exist_ok=False)
    with (dest/"review.csv").open("w",newline="") as f:
        w=csv.DictWriter(f,fieldnames=list(kept[0])); w.writeheader(); w.writerows(kept)
    for r in kept:
        shutil.copyfile(graph_dir/(r["id"]+".json.gz"),dest/(r["id"]+".json.gz"))
    by_hash=defaultdict(list)
    for r in rows: by_hash[r["sha256"]].append(r)
    count=lambda rs:{s:{"total":sum(x["split"]==s for x in rs),
        "positive":sum(x["split"]==s and x["label"]=="1" for x in rs)} for s in SPLITS}
    report=dict(source_sha256=SHA, original=count(rows), retained=count(kept),
      repeated_digest_groups=sum(len(v)>1 for v in by_hash.values()),
      conflicting_digest_groups=sum(len({r["label"] for r in v})>1 for v in by_hash.values()),
      original_encoded_guid_overlap=pair_counts(original),
      retained_encoded_guid_overlap=pair_counts(split_keys),
      exclusions=dict(Counter(x["reason"] for x in exclusions)),
      caveat="Encoded identifiers are proxies; zero exact equality overlap is not execution/host independence. Purging changes the test population.")
    audit_path.mkdir(parents=True,exist_ok=False)
    (audit_path/"integrity.json").write_text(json.dumps(report,indent=2)+"\n")
    with (audit_path/"exclusions.csv").open("w",newline="") as f:
        w=csv.DictWriter(f,fieldnames=["id","split","reason"]); w.writeheader();w.writerows(exclusions)
    shutil.copyfile(dest/"review.csv",audit_path/"retained_manifest.csv")
    print(json.dumps(report,indent=2))
if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    for k in ("csv_path","graph_dir","dest","audit_path"): p.add_argument(k,type=Path)
    run(**vars(p.parse_args()))
