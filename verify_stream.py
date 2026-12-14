"""Replay a RADAR release through the window buffer with no OS subscription."""

from transfer import SHA
from live import Stream
from silrad import EMPTY
import io, zipfile, hashlib, sys, json, csv
from pathlib import Path
import numpy as np


def verify(archive):
    raw = archive.read_bytes()
    if hashlib.sha256(raw).hexdigest() != SHA:
        raise ValueError("Unexpected RADAR checksum")
    z = zipfile.ZipFile(io.BytesIO(raw))
    nested = zipfile.ZipFile(
        io.BytesIO(
            z.read(next(i for i in z.namelist() if i.endswith("imbalanced-raw.zip")))
        )
    )
    stream = Stream()
    outputs = []
    count = 0
    with nested.open("Dataset-imbalanced-10.csv") as src:
        for r in csv.DictReader(io.TextIOWrapper(src, encoding="utf8")):
            count += 1

            def field(k):
                return r[k] if r[k] not in ("", "-") else EMPTY

            result = stream.push(
                dict(
                    ProcessGuid=field("process.executable"),
                    ParentProcessGuid=field("process.parent.executable"),
                    TargetProcessGUID=field("winlog.event_data.TargetImage"),
                    TargetImage=field("winlog.event_data.TargetImage"),
                    TargetObject=field("registry.path"),
                    ImageLoaded=field("file.path"),
                    **{"event.code": r["event.code"]}
                )
            )
            if result:
                outputs.append(result)
    tail = stream.flush()
    if tail:
        outputs.append(tail)
    with (Path(__file__).resolve().parent / "study/full42/transfer.csv").open() as f:
        ref = np.array([float(r["score"]) for r in csv.DictReader(f)])
    scores = np.array([r["score"] for r in outputs])
    assert len(scores) == len(ref) == 5233 and count == 350604
    assert np.allclose(scores, ref, atol=1e-5, rtol=0)
    assert np.array_equal(scores >= stream.cut, ref >= stream.cut)
    print(
        json.dumps(
            dict(
                mode="RADAR CSV replay only",
                events=count,
                windows=len(scores),
                final_window=outputs[-1]["events"],
                max_absolute_error=float(np.max(np.abs(scores - ref))),
                cutoff_disagreements=0,
                median_graph_and_score_ms=float(
                    np.median([r["compute_ms"] for r in outputs])
                ),
            ),
            indent=2,
        )
    )


if __name__ == "__main__":
    verify(Path(sys.argv[1]))
