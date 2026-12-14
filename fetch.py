"""Download twelve verified DOT text entries and an eCAR JSON sample."""

from pathlib import Path
from urllib.request import Request, urlopen
import struct, zlib, json, hashlib, re, time


def unpack(raw, entry):
    if raw[:4] != b"PK\x03\x04" or entry["method"] != 8:
        raise ValueError("Unexpected archive")
    n, m = struct.unpack_from("<HH", raw, 26)
    start = 30 + n + m
    if raw[30 : 30 + n] != ("dots/" + entry["file"]).encode():
        raise ValueError("Wrong entry")
    return zlib.decompressobj(-15).decompress(
        raw[start : start + entry["length"]], 2000000
    )


def download(url, target, expected, entry=None):
    if target.exists() and hashlib.sha256(target.read_bytes()).hexdigest() == expected:
        return
    headers = {}
    if entry:
        a = entry["offset"]
        headers["Range"] = f"bytes={a}-{a+entry['length']+300}"
    for attempt in range(3):
        try:
            with urlopen(Request(url, headers=headers), timeout=75) as resp:
                if entry and resp.status != 206:
                    raise ValueError("Server did not honor byte range")
                content = resp.read(2000000 if entry else 6000000)
            if entry:
                content = unpack(content, entry)
            if hashlib.sha256(content).hexdigest() != expected:
                raise ValueError("Unexpected checksum. Check source version.")
            target.write_bytes(content)
            print(target)
            return
        except OSError:
            if attempt == 2:
                raise
            time.sleep(15 * (attempt + 1))


if __name__ == "__main__":
    dest = Path("private/raw")
    dest.mkdir(parents=True, exist_ok=True)
    download(
        "https://raw.githubusercontent.com/brbickel/ecar-challenge/main/data.json",
        dest / "ecar.jsonl",
        "768db2e94dd4649c69504faa861eae40b2f793aa45935d22501b5a92995f650a",
    )
    for row in json.loads(Path(__file__).with_name("sources.json").read_text()):
        if not re.fullmatch("[a-f0-9]{64}[.]dot", row["file"]):
            raise ValueError("Unexpected name")
        download(
            "https://zenodo.org/records/8123115/files/dots.zip",
            dest / row["file"],
            row["sha256"],
            row,
        )
