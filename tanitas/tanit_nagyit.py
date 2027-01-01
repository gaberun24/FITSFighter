"""A nagyító-élesítő háló tanítása. python tanit_nagyit.py éles_képek kimenet.pt percek
A bemenet menet közben készül az éles felmérési képből: elmosás a Seestar csillagalakjával, ritkább rács, zaj, visszanagyítás, nyújtás.
A minta ugyanaz a részlet feleakkora csillagmérettel, zaj nélkül. Egyetlen csatorna: a háló csak a fényességet látja, színt nem találhat ki.
A MOD környezeti változó szerint:
  kozos   élesítés és nagyítás egyben, kétszeres rácson (a régi út)
  eredeti élesítés az eredeti rácson: ugyanaz negyedannyi képponton
  nagyit  csak nagyítás: a bemenet már élesített, kis zajú kép
Az éles képek lehetnek a csillagleszedőhöz készült csillagtalan, színes hátterek is (csillag_adat.py)."""
import glob
import os
import sys
import time

import cv2
import numpy as np
import torch
import torch.nn.functional as F

from halo import Net

src, out, minutes = sys.argv[1], sys.argv[2], float(sys.argv[3])
dev = "cuda" if torch.cuda.is_available() else "mps" if torch.backends.mps.is_available() else "cpu"
LR, B, P, EDGE = float(os.environ.get("LR", 8e-4)), int(os.environ.get("B", 24)), 160, 24
MOD = os.environ.get("MOD", "kozos")
if MOD == "eredeti":  # a kivágás kétszer ekkora, mert a végén feleződik
    P, EDGE = 320, 48
WIDTH = tuple(int(q) for q in os.environ.get("C", "40,80,128,160").split(","))
SHARP = dict(g=1.1, k=.9)  # az SDSS és az IPHAS csillagmérete a kivágások képpontjaiban (1,19 ívmásodperc)
GOAL = dict(kozos=3.0, eredeti=3.2, nagyit=2.7)[MOD]  # ekkora csillagméret a cél; a Seestaré ugyanitt kb. 6,5
rng = np.random.default_rng(3)


def prepare(path):
    """Kivágás nulla háttérrel, a saját zajának egységében."""
    x = np.load(path).astype(np.float32)
    if x.ndim == 3:  # színes, csillagtalan háttér: ködnél a hidrogén-alfa, galaxisnál a fényesség
        x = x[:, :, 0] if os.path.basename(path)[0] == "k" else x @ np.float32([.3, .5, .2])
    b = np.median(x[: x.shape[0] // 40 * 40, : x.shape[1] // 40 * 40].reshape(x.shape[0] // 40, 40, -1, 40).swapaxes(1, 2).reshape(-1, 1600), 1)
    d = (x[1:, 1:] - x[:-1, 1:] - x[1:, :-1] + x[:-1, :-1])[::3, ::3]
    return (x - np.percentile(b, 8)) / (1.4826 * np.median(np.abs(d - np.median(d))) / 2 + 1e-9)


def leftover(x):
    """A csillagtalan háttéren ottmaradt csillagok helye: ezek a hibába nem számítanak bele."""
    d = cv2.GaussianBlur(x, (0, 0), .8) - cv2.GaussianBlur(x, (0, 0), 3)
    s = 1.4826 * np.median(np.abs(d[::3, ::3])) + 1e-6
    rough = np.sqrt(cv2.GaussianBlur(np.clip(d, -40 * s, 40 * s) ** 2, (0, 0), 10))
    hit = ((d > 6 * s) & (d > 3.5 * rough) & (d >= cv2.dilate(d, np.ones((5, 5)))) & (cv2.GaussianBlur(x, (0, 0), 12) < 2.5)).astype(np.uint8)
    return cv2.dilate(hit, np.ones((9, 9), np.uint8))


def places(x):
    """Hol lehet kivágni: a felmérés illesztési csíkjai, sávjai és üres foltjai nélkül. Az égen nincs hosszú, tengelyirányú egyenes."""
    bad = cv2.dilate((cv2.blur(x, (5, 5)) == cv2.erode(x, np.ones((5, 5)))).astype(np.uint8), np.ones((9, 9)))
    s = cv2.GaussianBlur(x, (0, 0), 1)
    for flip in (False, True):
        q = s.T if flip else s
        d = np.ascontiguousarray(q[2:] - q[:-2])
        d -= cv2.blur(d, (1, 21))  # a köd lassú átmenete nem számít, csak ami pár képponton belül ugrik
        n = 1.4826 * np.median(np.abs(d)) + 1e-6
        # az illesztés mentén szinte minden képpont ugyanabba az irányba ugrik; csillag vagy köd pereme ilyet 101 képponton át nem csinál
        same = np.abs(cv2.blur(np.sign(d) * (np.abs(d) > .6 * n), (101, 1)))
        m = cv2.dilate((same > .72).astype(np.uint8), np.ones((9, 101), np.uint8))
        m = np.pad(m, ((1, 1), (0, 0)))
        bad |= m.T if flip else m
    C = P + 2 * EDGE
    full = cv2.integral(bad)
    i, j = np.meshgrid(np.arange(0, x.shape[0] - C, 8), np.arange(0, x.shape[1] - C, 8), indexing="ij")
    k = full[i + C, j + C] - full[i, j + C] - full[i + C, j] + full[i, j]
    return np.argwhere(k <= .3 * C * C) * 8, bad  # a csíkos képpontok a hibába nem számítanak bele


files = sorted(glob.glob(src + "/*.npy"))
STARLESS = np.load(files[0], mmap_mode="r").ndim == 3
hold = [f for i, f in enumerate(files) if i % 17 == 5]
def load(names):
    out = []
    for f in names:
        x = prepare(f)
        where, bad = places(x)
        if STARLESS:
            bad = bad | leftover(x)
        if len(where) <= 20:
            continue
        # minden lehetséges kivágás fényessége előre kiszámolva: a fényes, tagolt részek gyakrabban kerülnek sorra
        s8 = cv2.resize(x, None, fx=1 / 8, fy=1 / 8, interpolation=cv2.INTER_AREA)
        n = (P + 2 * EDGE) // 8
        win = np.lib.stride_tricks.sliding_window_view(s8, (n, n))
        win = win[np.minimum(where[:, 0] // 8, win.shape[0] - 1), np.minimum(where[:, 1] // 8, win.shape[1] - 1)].reshape(len(where), -1)
        mid, high = np.percentile(win, (70, 96), axis=1)
        p = np.where(mid > 1.5, 1.0, .2)
        out.append((os.path.basename(f)[0], torch.from_numpy(x).to(dev), where, torch.from_numpy(bad.astype(np.float32)).to(dev), np.cumsum(p) / p.sum(), high))
    return out


pics, test = load(f for f in files if f not in hold), load(hold)
kinds = [np.array([i for i, q in enumerate(pics) if q[0] == k]) for k in "gk"]
print(len(pics), "tanító (köd:", len(kinds[1]), "),", len(test), "próbakép,", dev, flush=True)
R = 20
yy, xx = torch.meshgrid(torch.arange(-R, R + 1.), torch.arange(-R, R + 1.), indexing="ij")


def moffat(fwhm, beta, ell, ang):
    c, s = np.cos(ang), np.sin(ang)
    u, v = (c * xx + s * yy) * (1 + ell), (-s * xx + c * yy) / (1 + ell)
    a = fwhm / (2 * np.sqrt(2 ** (1 / beta) - 1))
    k = (1 + (u * u + v * v) / a ** 2) ** -beta
    return k / k.sum()


def gauss(fwhm):
    s = max(fwhm, .3) / 2.3548
    k = torch.exp(-(xx ** 2 + yy ** 2) / (2 * s * s))
    return k / k.sum()


def stretch(x, top):
    """Ugyanaz a nyújtás, mint a szerkesztőben, zajegységben."""
    lo = -2.8
    m = .8 * (z := 2.8 / (top + 2.8)) / (.2 + z - .4 * z)  # ettől lesz a háttér 0,2
    x = ((x - lo) / (top - lo)).clamp(0, 1)
    return ((m - 1) * x / ((2 * m - 1) * x - m)).clamp(0, 1)


def pairs(items, g, n):
    C, a, sharp, soft, tops, noise, fine, skip = P + 2 * EDGE, [], [], [], [], [], [], []
    for _ in range(n):
        kind, img, where, bad, share, high = items(g)
        k = min(int(np.searchsorted(share, g.random())), len(where) - 1)
        i, j = (int(q) for q in where[k])
        turn, flip = int(g.integers(4)), bool(g.random() < .5)
        own = lambda q: (lambda c: c.flip(0) if flip else c)(torch.rot90(q[i:i + C, j:j + C], turn))
        want = np.exp(g.uniform(np.log(4), np.log(150))) / max(float(high[k]), .5)
        a.append(own(img) * min(want, .5))  # a felmérés saját zaja így bőven a mienk alatt marad
        skip.append(own(bad))
        sharp.append(gauss(np.sqrt(GOAL ** 2 - SHARP[kind] ** 2)))
        wide = g.uniform(2.9, 4.0) if MOD == "nagyit" else g.uniform(5.4, 7.6)
        soft.append(moffat(np.sqrt(wide ** 2 - SHARP[kind] ** 2), g.uniform(2.6, 6), g.uniform(-.06, .06), g.uniform(0, 3.14)))
        tops.append(g.uniform(1500, 5500))
        noise.append(g.choice([.02, .05, .1, .2] if MOD == "nagyit" else [.08, .2, .4, .7, 1.0]) * g.uniform(.7, 1.2))
        fine.append(MOD == "kozos" and g.random() < .4)
    x = torch.stack(a)[None]
    conv = lambda k: F.conv2d(x, torch.stack(k)[:, None].float().to(dev), padding=R, groups=n)[0]
    T, I = conv(sharp), conv(soft)
    top, s = (torch.tensor(q, dtype=torch.float32).to(dev)[:, None, None] for q in (tops, noise))
    low = F.avg_pool2d(I[:, None], 2)
    w = torch.randn(low.shape, device=dev)
    w = .82 * w + .18 * F.avg_pool2d(w, 3, 1, 1) * 3
    if MOD == "eredeti":
        # a kamera színszűrőinek kitöltése, az illesztés és az átméretezés összefüggővé teszi a zajt: enélkül a háló a foltjait részletnek nézné
        for i in range(n):
            if g.random() < .65:
                q = gauss(2.3548 * g.uniform(.35, 1.15))[R - 6:R + 7, R - 6:R + 7].to(dev)
                v = F.conv2d(F.pad(torch.randn((1, 1, *low.shape[2:]), device=dev), (6,) * 4, mode="reflect"), (q / q.sum())[None, None].float())[0]
                w[i] = v / v.std() * float(g.uniform(.5, 1))
        e, good = slice(EDGE // 2, (EDGE + P) // 2), 1 - F.max_pool2d(F.max_pool2d(torch.stack(skip)[:, None], 9, 1, 4), 2)
        return stretch((low + s[:, None] * w)[:, 0], top)[:, e, e][:, None], stretch(F.avg_pool2d(T[:, None], 2)[:, 0], top)[:, e, e][:, None], good[:, :, e, e]
    coarse = F.interpolate(low + s[:, None] * w, scale_factor=2, mode="bicubic", align_corners=False)[:, 0]
    w = torch.randn(I[:, None].shape, device=dev)
    dense = I + s * .8 * (F.avg_pool2d(w, 3, 1, 1) * 3)[:, 0]
    I = torch.where(torch.tensor(fine, device=dev)[:, None, None], dense, coarse)
    e = slice(EDGE, EDGE + P)
    good = 1 - F.max_pool2d(torch.stack(skip)[:, None], 9, 1, 4)  # az elmosás a csíkot szét is keni
    return stretch(I, top)[:, e, e][:, None], stretch(T, top)[:, e, e][:, None], good[:, :, e, e]


def draw(g):
    k = kinds[int(g.random() < .35 and len(kinds[1]) > 0)]
    return pics[int(g.choice(k))]


def loss_of(p, y, good):
    """Átlagos eltérés több léptékben, hogy a finom szerkezet is számítson."""
    total, e = 0, (p - y) * good
    for w in (1, 1, .7):
        total = total + w * (torch.sqrt(e * e + 1e-6).mean() + 1.5 * (torch.sqrt((e[..., 1:] - e[..., :-1]) ** 2 + 1e-6).mean() + torch.sqrt((e[..., 1:, :] - e[..., :-1, :]) ** 2 + 1e-6).mean()))
        e = F.avg_pool2d(e, 2)
    return total


def check(net):
    g = np.random.default_rng(9)
    turn = iter([test[i % len(test)] for i in range(200)])
    band = lambda a: a - F.avg_pool2d(a, 5, 1, 2)
    r = []
    with torch.no_grad():
        for _ in range(5):
            x, y, ok = pairs(lambda _: next(turn), g, B)
            p = net(x) * ok
            x, y = x * ok, y * ok
            c = lambda a: float((band(a) * band(y)).sum() / torch.sqrt((band(a) ** 2).sum() * (band(y) ** 2).sum()))
            r.append((float(((p - y) ** 2).mean() / ((x - y) ** 2).mean()), c(x), c(p)))
    return "hiba %.3f, finom részletek egyezése %.3f -> %.3f" % tuple(np.mean(r, 0))


net = Net(WIDTH, 1).to(dev)
opt = torch.optim.AdamW(net.parameters(), LR, weight_decay=1e-5)
ema = {k: v.detach().clone() for k, v in net.state_dict().items()}
fast = dict(device_type=dev, dtype=torch.bfloat16, enabled=dev == "cuda")
print(round(sum(p.numel() for p in net.parameters()) / 1e6, 2), "millió paraméter", flush=True)


def averaged():
    a = Net(WIDTH, 1).to(dev)
    a.load_state_dict(ema)
    return a.eval()


if os.name == "nt":  # amíg ez a program fut, a gép ne aludjon el; kilépéskor magától megszűnik
    import ctypes
    ctypes.windll.kernel32.SetThreadExecutionState(0x80000001)
t0, step, shown = time.time(), 0, 0
while (used := time.time() - t0) < minutes * 60:
    for q in opt.param_groups:
        q["lr"] = LR * min(1, (step + 1) / 500) * (.5 + .5 * np.cos(np.pi * used / (minutes * 60))) + 1e-6
    x, y, ok = pairs(draw, rng, B)
    with torch.autocast(**fast):
        p = net(x)
    loss = loss_of(p.float(), y, ok)
    opt.zero_grad(set_to_none=True)
    loss.backward()
    torch.nn.utils.clip_grad_norm_(net.parameters(), 1.0)
    opt.step()
    step += 1
    if step % 10 == 0:
        with torch.no_grad():
            for k, v in net.state_dict().items():
                ema[k].lerp_(v, .01)
    if used - shown > 120 or step == 300:
        shown = used
        print(f"{used / 60:.0f} perc, {step} lépés, {check(averaged() if step > 3000 else net)}", flush=True)
        torch.save(dict(c=WIDTH, net=ema), out)  # közben is mentve, ha a kapcsolat megszakadna
print("végső:", step, "lépés,", check(averaged()), flush=True)
torch.save(dict(c=WIDTH, net=ema), out)
