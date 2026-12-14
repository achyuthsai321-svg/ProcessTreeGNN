"""Score completed graph windows, once or as they arrive."""

import argparse, time, gzip, json, hashlib, os
from pathlib import Path
import torch
from model import sample, tensors, ProcessTreeGNN


def watch(run, folder, out, interval):
    torch.set_num_threads(2)
    meta = json.loads((run / "run.json").read_text())
    stats = json.loads((run / "scale.json").read_text())
    model = ProcessTreeGNN()
    model.load_state_dict(
        torch.load(run / "model.pt", map_location="cpu", weights_only=True)
    )
    model.eval()
    out.mkdir(parents=True, exist_ok=False)
    seen = set()
    print("Task:", meta["task"], "| no automatic response")
    while True:
        for path in sorted(folder.glob("*.json.gz")):
            if path.name in seen:
                continue
            with gzip.open(path, "rt") as f:
                g = json.load(f)
            with torch.no_grad():
                p = (
                    model(tensors(sample(g, meta["seed"]), stats, "cpu"))
                    .sigmoid()
                    .item()
                )
            info = dict(
                task=meta["task"], id=path.name[:-8], score=p, seed=meta["seed"]
            )
            dest = out / (info["id"] + ".json")
            tmp = dest.with_suffix(".tmp")
            tmp.write_text(json.dumps(info))
            os.replace(tmp, dest)
            seen.add(path.name)
            print(info, flush=True)
        if interval == 0:
            break
        time.sleep(interval)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    for name in ["run", "folder", "out"]:
        parser.add_argument(name, type=Path)
    parser.add_argument("--interval", type=int, default=0)
    args = parser.parse_args()
    if args.interval < 0:
        parser.error("Use nonnegative seconds")
    try:
        watch(**vars(args))
    except KeyboardInterrupt:
        print("Stopped.")
