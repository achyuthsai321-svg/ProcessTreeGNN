"""Compact numeric weights for the SILRAD schema. No Python objects in the download."""

from pathlib import Path
import torch, numpy as np, sys, hashlib, json
from model import ProcessTreeGNN
from data import bucket, EVENT


def pack(run, out):
    state = torch.load(run / "model.pt", weights_only=True, map_location="cpu")
    arrays = {}
    for k, v in state.items():
        if k.endswith("bag.weight") or ".cat." in k or k == "event.weight":
            # All Sysmon codes 0..255 are supported by this adapter.
            ids = (
                sorted({bucket(i, EVENT) for i in range(256)})
                if k == "event.weight"
                else list(range(min(258, len(v))))
            )
            arrays[k + ".index"] = np.asarray(ids)
            arrays[k] = v[ids].numpy()
        else:
            arrays[k] = v.numpy()
    np.savez_compressed(out, **arrays)
    print(hashlib.sha256(out.read_bytes()).hexdigest())


def restore(path):
    net = ProcessTreeGNN()
    with np.load(path, allow_pickle=False) as f:
        state = net.state_dict()
        for k, v in state.items():
            values = torch.from_numpy(f[k])
            if k + ".index" in f:
                v.zero_()
                v[torch.from_numpy(f[k + ".index"])] = values
            else:
                v.copy_(values)
    return net.eval()


if __name__ == "__main__":
    pack(Path(sys.argv[1]), Path(sys.argv[2]))
