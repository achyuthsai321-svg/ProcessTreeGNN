"""Typed provenance graph encoder. Each graph is processed separately."""

import random
import torch
from torch import nn
import numpy as np

P = [4096, 16384, 2]
A = [128, 256, 4096, 16384, 16, 2, 2]
EVENT = 46235 - sum(P + A)
VOCAB = 262144


def sample(g, seed=42):
    if len(g["p"]) <= 1024 and len(g["a"]) <= 4096 and len(g["e"]) <= 50000:
        return g
    rng = random.Random(seed)
    adj = {}
    for u, v, *_ in g["e"]:
        adj.setdefault(u, set()).add(v)
        adj.setdefault(v, set()).add(u)

    def pick(values, n):
        values = sorted(values)
        return rng.sample(values, min(n, len(values)))

    chosen = set(pick(range(len(g["p"])), 256))
    for u in sorted(chosen):
        near = adj.get(u, ())
        chosen.update(pick([i for i in near if i < 0], 10))
        chosen.update(pick([i for i in near if i >= 0], 5))
    for u in sorted(i for i in chosen if i < 0):
        chosen.update(pick([i for i in adj[u] if i >= 0], 5))
    p = pick([i for i in chosen if i >= 0], 1024)
    a = pick([i for i in chosen if i < 0], 4096)
    ids = {u: i for i, u in enumerate(p)}
    ids.update({u: -i - 1 for i, u in enumerate(a)})
    edges = [[ids[u], ids[v], *rest] for u, v, *rest in g["e"] if u in ids and v in ids]
    if len(edges) > 50000:
        edges = rng.sample(edges, 50000)
    return dict(p=[g["p"][i] for i in p], a=[g["a"][-i - 1] for i in a], e=edges)


def tensors(g, stats, device):
    def t(x, dtype=torch.long):
        return torch.as_tensor(x, dtype=dtype, device=device)

    def nodes(k):
        if not g[k]:
            return None
        cats, nums, bags = zip(*g[k])
        mean, std = stats[k]
        return (
            t(cats),
            t((np.asarray(nums) - mean) / std, torch.float32),
            t([i for bag in bags for i in bag]),
            t(np.cumsum([0] + [len(bag) for bag in bags[:-1]])),
        )

    n = len(g["p"])

    def index(i):
        return i if i >= 0 else n - i - 1

    e = g["e"]
    src = t([index(x[0]) for x in e])
    dst = t([index(x[1]) for x in e])
    rel = t([x[2] for x in e])
    links = []
    for k in range(4):
        ix = torch.where(rel == k)[0]
        if ix.numel():
            links.extend([(k, src[ix], dst[ix], ix), (k + 4, dst[ix], src[ix], ix)])
    return (
        nodes("p"),
        nodes("a"),
        t([x[3] for x in e]),
        t([x[4:] for x in e], torch.float32).reshape(-1, 4),
        links,
    )


class Encoder(nn.Module):
    def __init__(self, sizes, width):
        super().__init__()
        self.cat = nn.ModuleList(nn.Embedding(c, 8) for c in sizes)
        self.num = nn.Linear(width, 32)
        self.bag = nn.EmbeddingBag(VOCAB, 32, mode="mean")
        self.proj = nn.Sequential(
            nn.Linear(64 + 8 * len(sizes), 128),
            nn.LayerNorm(128),
            nn.ReLU(),
            nn.Dropout(0.25),
        )

    def forward(self, data):
        c, n, t, o = data
        return self.proj(
            torch.cat(
                [emb(c[:, i]) for i, emb in enumerate(self.cat)]
                + [self.num(n).relu(), self.bag(t, o)],
                1,
            )
        )


class Layer(nn.Module):
    def __init__(self):
        super().__init__()
        self.channels = nn.ModuleList(nn.Linear(160, 128, bias=False) for _ in range(8))
        self.own = nn.Linear(128, 128)
        self.drop = nn.Dropout(0.25)
        self.norm = nn.LayerNorm(128)

    def forward(self, x, e, links):
        h = self.own(x)
        for k, i, j, ix in links:
            m = self.channels[k](torch.cat([x[i], e[ix]], 1))
            counts = torch.bincount(j, minlength=len(x))[j, None]
            h = h.index_add(0, j, (m / counts).to(h.dtype))
        return self.norm(x + self.drop(h.relu()))


class ProcessTreeGNN(nn.Module):
    def __init__(self):
        super().__init__()
        self.p = Encoder(P, 4)
        self.a = Encoder(A, 5)
        self.event = nn.Embedding(EVENT, 8)
        self.time = nn.Linear(4, 24)
        self.edge = nn.Linear(32, 32)
        self.layers = nn.ModuleList([Layer(), Layer()])
        self.attn = nn.Linear(128, 1)
        self.head = nn.Sequential(
            nn.Linear(384, 256),
            nn.ReLU(),
            nn.Dropout(0.25),
            nn.Linear(256, 64),
            nn.ReLU(),
            nn.Dropout(0.25),
            nn.Linear(64, 1),
        )

    def forward(self, data):
        p, a, c, z, links = data
        x = self.p(p)
        n = len(x)
        if a is not None:
            x = torch.cat([x, self.a(a)])
        e = self.edge(torch.cat([self.event(c), self.time(z).relu()], 1)).relu()
        for layer in self.layers:
            x = layer(x, e, links)
        x = x[:n]
        pooled = torch.cat([x.mean(0), x.amax(0), (self.attn(x).softmax(0) * x).sum(0)])
        return self.head(pooled).squeeze()
