"""Tanítás. python tanit.py adatmappa kimenet.pt percek kihagyott_projekt [jelenetek mappája]
A jelenetek zajmentes, színes ködök: a zajszűrőnél a bemenetre és a mintára is rákerülnek, hogy a háló a valódi színt ne nézze zajnak."""
import glob
import os
import sys
import time

import numpy as np
import torch

from halo import Net, export

src, out, minutes, skip = sys.argv[1], sys.argv[2], float(sys.argv[3]), sys.argv[4]
scenes = [np.load(f, mmap_mode="r") for f in sorted(glob.glob(sys.argv[5] + "/*.npy"))] if len(sys.argv) > 5 else []
dev = "mps" if torch.backends.mps.is_available() else "cpu"
files = [f for f in sorted(glob.glob(src + "/*.npy")) if skip not in f]
test = [f for f in sorted(glob.glob(src + "/*.npy")) if skip in f]
data = [np.load(f, mmap_mode="r") for f in files]
print(len(files), "tanító,", len(test), "próbakép", flush=True)
g = np.random.default_rng(1)
P, B = 112, 16
# a világosabb, szerkezetes részekből többet mutat, mint az üres háttérből
spots = []
for d in data:
    y = np.asarray(d[1, ::16, ::16, 1]).astype(np.float32) / 65535
    spots.append(np.argwhere(y > max(.27, np.percentile(y, 85))) * 16)


def scene():
    """Véletlen részlet egy valódi, színes ködből vagy galaxisból, 0..1, a háttere 0."""
    s = scenes[int(g.integers(len(scenes)))]
    k = int(g.integers(1, 4))
    a, b = int(g.integers(0, s.shape[0] - P * k)), int(g.integers(0, s.shape[1] - P * k))
    c = np.asarray(s[a:a + P * k:k, b:b + P * k:k]).astype(np.float32) / 65535
    c = np.rot90(c, int(g.integers(4)))[:, :, g.permutation(3)]
    return c * g.uniform(.3, 1.1)


def tint(c):
    """Lassan változó színezés: ugyanaz a bemeneten és a mintán."""
    u = np.linspace(-1, 1, P, dtype=np.float32)
    f = 1 + g.uniform(-.3, .3, 3) + u[None, :, None] * g.uniform(-.2, .2, 3) + u[:, None, None] * g.uniform(-.2, .2, 3)
    return np.clip(c * f.astype(np.float32), 0, 1)


def batch():
    xs, ys = [], []
    for _ in range(B):
        k = int(g.integers(len(data)))
        d = data[k]
        h, w = d.shape[1:3]
        if g.random() < .6 and len(spots[k]):
            a, b = spots[k][g.integers(len(spots[k]))] + g.integers(-P, 1, 2)
        else:
            a, b = g.integers(0, h - P), g.integers(0, w - P)
        a, b = int(np.clip(a, 0, h - P)), int(np.clip(b, 0, w - P))
        c = np.asarray(d[:, a:a + P, b:b + P]).astype(np.float32) / 65535
        r = int(g.integers(4))
        c = np.rot90(c, r, (1, 2))
        if g.random() < .5:
            c = c[:, ::-1]
        c = c[:, :, :, g.permutation(3)]
        if scenes:
            if g.random() < .6:
                s = scene()
                c = 1 - (1 - c) * (1 - np.clip(s, 0, 1))
            if g.random() < .5:
                c = tint(c)
            c = c.astype(np.float32)
        xs.append(c[0].transpose(2, 0, 1))
        ys.append(c[1].transpose(2, 0, 1))
    return (torch.from_numpy(np.ascontiguousarray(np.stack(v))).to(dev) for v in (xs, ys))


def check(net):
    with torch.no_grad():
        e = []
        for f in test[:3]:
            d = np.load(f, mmap_mode="r")
            h, w = d.shape[1:3]
            m, n = min(640, h // 8 * 8), min(640, w // 8 * 8)
            d = np.asarray(d[:, (h - m) // 2:(h - m) // 2 + m, (w - n) // 2:(w - n) // 2 + n]).astype(np.float32) / 65535
            x, y = (torch.from_numpy(v.transpose(2, 0, 1)[None].copy()).to(dev) for v in d)
            e.append(float(((net(x) - y) ** 2).mean() / ((x - y) ** 2).mean()))
        return float(np.mean(e)) if e else float("nan")


net = Net().to(dev)
LR = float(os.environ.get("LR", 1.5e-3))  # a csillagleszedőnél 1,5e-3 mellett a háló elhalt, ott 5e-4 kell
opt = torch.optim.AdamW(net.parameters(), LR, weight_decay=1e-5)
ema = {k: v.detach().clone() for k, v in net.state_dict().items()}
t0, step, run, shown = time.time(), 0, 0.0, 0
while (used := time.time() - t0) < minutes * 60:
    for q in opt.param_groups:
        q["lr"] = LR * min(1, step / 300) * (0.5 + 0.5 * np.cos(np.pi * used / (minutes * 60))) + 1e-6
    x, y = batch()
    p = net(x)
    e = p - y
    # átlagos négyzetes hiba, plusz a szomszédos pixelek különbségének hibája, hogy a finom szerkezet is számítson
    loss = (e ** 2).mean() + .5 * ((e[:, :, 1:] - e[:, :, :-1]) ** 2).mean() + .5 * ((e[:, :, :, 1:] - e[:, :, :, :-1]) ** 2).mean()
    opt.zero_grad()
    loss.backward()
    torch.nn.utils.clip_grad_norm_(net.parameters(), 1.0)
    opt.step()
    step += 1
    if step % 10 == 0:
        with torch.no_grad():
            for k, v in net.state_dict().items():
                ema[k].lerp_(v, .02)
        run += float(loss) if step % 100 == 0 else 0
    if used - shown > 60:
        shown = used
        print(f"{used / 60:.0f} perc, {step} lépés, ismeretlen képen maradó hiba {check(net):.4f}", flush=True)
net.load_state_dict(ema)
print("végső, átlagolt háló:", round(check(net), 4), step, "lépés")
torch.save(net.state_dict(), out)
export(net, out.replace(".pt", ".onnx"))
