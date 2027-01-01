"""A csillagleszedő háló tanítása. python tanit_csillag.py hátterek kimenet.pt percek
A minta egy csillagmentes, színes égrészlet (csillag_adat.py), a bemenet ugyanez mesterséges csillagokkal: változó méretű, elnyúlt, kómás,
kiégett, tüskés és udvaros csillagok, a magányostól a zsúfolt csillaghalmazig. Mindkettőre ugyanaz a zaj kerül, hogy a háló csak a csillagot
vegye ki. Minden menet közben, a videokártyán készül. Ahol a háttéren valódi csillag maradt, az a hibába nem számít bele."""
import glob
import os
import sys
import time

import numpy as np
import torch
import torch.nn.functional as F

from halo import Deep

src, out, minutes = sys.argv[1], sys.argv[2], float(sys.argv[3])
dev = "cuda" if torch.cuda.is_available() else "mps" if torch.backends.mps.is_available() else "cpu"
LR, B, P, EDGE = float(os.environ.get("LR", 6e-4)), int(os.environ.get("B", 12)), 224, 32
WIDTH = tuple(int(q) for q in os.environ.get("C", "32,56,96,128,128").split(","))
C, S = P + 2 * EDGE, P + 2 * EDGE + 64  # a kivágás, és a csillagmező vászna: a szélen kívüli csillagok udvara is belóg
W = torch.tensor([.3, .5, .2], device=dev)
g = np.random.default_rng(int(os.environ.get("SEED", 5)))
torch.manual_seed(5)
L = lambda a, b: float(np.exp(g.uniform(np.log(a), np.log(b))))


def smooth(x, s):
    """Gauss-simítás; x: (n, c, h, w)."""
    r = int(np.ceil(3 * s))
    k = torch.exp(-torch.arange(-r, r + 1, device=x.device, dtype=torch.float32) ** 2 / (2 * s * s))
    k /= k.sum()
    n = x.shape[1]
    x = F.conv2d(F.pad(x, (r, r, 0, 0), mode="reflect"), k[None, None, None].expand(n, 1, 1, -1), groups=n)
    return F.conv2d(F.pad(x, (0, 0, r, r), mode="reflect"), k[None, None, :, None].expand(n, 1, -1, 1), groups=n)


def load(files):
    """[(fajta, kép (3, h, w) félpontos, súly (h, w), fényes helyek)]"""
    res = []
    for f in files:
        x = torch.from_numpy(np.load(f).astype(np.float32)).permute(2, 0, 1).to(dev)
        nebula = os.path.basename(f)[0] == "k"
        y = (x[:1] if nebula else (x * W[:, None, None]).sum(0, keepdim=True))[None]
        d = smooth(y, .8) - smooth(y, 3)
        s = 1.4826 * d[..., ::3, ::3].abs().median() + 1e-6
        rough = torch.sqrt(smooth(d.clamp(-40 * s, 40 * s) ** 2, 10))
        hit = (d > 5 * s) & (d > 3 * rough) & (d >= F.max_pool2d(d, 5, 1, 2))
        if not nebula:  # a galaxison belüli csomó valódi, azt meg kell tanulnia meghagyni
            hit &= smooth(y, 12) < 2.5
        big = hit & (d > 60 * s)
        bad = F.max_pool2d(hit.float(), 9, 1, 4) + F.max_pool2d(big.float(), 31, 1, 15)
        bright = F.avg_pool2d(y, 16)[0, 0]
        res.append((nebula, x.half(), (bad[0, 0] == 0).half(), bright.clamp(0).cpu().numpy()))
    return res


files = sorted(glob.glob(src + "/*.npy"))
hold = [f for i, f in enumerate(files) if i % 15 == 7]
pics, test = load([f for f in files if f not in hold]), load(hold)
kinds = [[i for i, q in enumerate(pics) if q[0] == k] for k in (False, True)]
print(len(kinds[0]), "galaxis,", len(kinds[1]), "köd,", len(test), "próbakép, kihagyott csillaghely:", round(1 - float(np.mean([float(q[2].float().mean()) for q in pics])), 3), dev, flush=True)
yy, xx = torch.meshgrid(torch.arange(S, device=dev) - S // 2, torch.arange(S, device=dev) - S // 2, indexing="ij")
yy, xx = yy.float(), xx.float()


def moffat(fwhm, beta, ell=0.0, ang=0.0):
    c, s = np.cos(ang), np.sin(ang)
    u, v = (c * xx + s * yy) * (1 + ell), (-s * xx + c * yy) / (1 + ell)
    a = fwhm / (2 * np.sqrt(2 ** (1 / beta) - 1))
    k = (1 + (u * u + v * v) / a ** 2) ** -beta
    return k / k.sum()


def crop(item, scale):
    """Véletlen, forgatott kivágás C méretben; scale: hányad részére kicsinyítve (0,5: nagyítva)."""
    _, x, w, bright = item
    n = int(C * scale)
    h, wd = x.shape[1:]
    if g.random() < .65:  # a fényes, tagolt részek gyakrabban kerülnek sorra
        p = np.minimum(bright, np.percentile(bright, 97)).ravel() + 1e-6
        k = int(g.choice(len(p), p=p / p.sum()))
        i, j = divmod(k, bright.shape[1])
        i, j = i * 16 - n // 2 + int(g.integers(-n // 3, n // 3)), j * 16 - n // 2 + int(g.integers(-n // 3, n // 3))
    else:
        i, j = int(g.integers(0, h - n + 1)), int(g.integers(0, wd - n + 1))
    i, j = min(max(i, 0), h - n), min(max(j, 0), wd - n)
    a, b = x[:, i:i + n, j:j + n].float(), w[i:i + n, j:j + n].float()
    if scale > 1:
        a, b = F.avg_pool2d(a[None], int(scale))[0], -F.max_pool2d(-b[None, None], int(scale))[0, 0]
    elif scale < 1:
        a = F.interpolate(a[None], size=(C, C), mode="bicubic", align_corners=False)[0]
        b = F.interpolate(b[None, None], size=(C, C))[0, 0]
    r = int(g.integers(4))
    a, b = torch.rot90(a, r, (1, 2)), torch.rot90(b, r)
    return (a.flip(2), b.flip(1)) if g.random() < .5 else (a, b)


def scene(items):
    """Háttér zajegységben (3, C, C), a súlya, és mennyire volt éles eredetileg (képpont)."""
    gal, neb = items
    scale = float(g.choice([2, 1, 1, .5]))
    t = g.random()
    if t < .5 or not neb:
        a, w = crop(gal[int(g.integers(len(gal)))], scale)
        y = (a * W[:, None, None]).sum(0)
        a = y + (a - y) * g.uniform(.3, 1.6)
        a = a * torch.tensor(g.uniform(.75, 1.25, 3), dtype=torch.float32, device=dev)[:, None, None]
    else:
        a, w = crop(neb[int(g.integers(len(neb)))], scale)
        c = g.uniform((.8, .15, .15), (1.2, .5, .6)) if g.random() < .65 else g.uniform(.1, 1.1, 3)
        a = a[:1] * torch.tensor(c, dtype=torch.float32, device=dev)[:, None, None]
        if g.random() < .6:  # egy másik ködrészlet más színnel: oxigén, visszavert csillagfény
            b, w2 = crop(neb[int(g.integers(len(neb)))], scale)
            a = a + g.uniform(.2, 1.0) * b[:1] * torch.tensor(g.uniform((.1, .5, .6), (.5, 1, 1.2)), dtype=torch.float32, device=dev)[:, None, None] * a[:1].std() / (b[:1].std() + 1e-3)
            w = w * w2
    y = (a * W[:, None, None]).sum(0)[::4, ::4]
    low, high = torch.quantile(y, torch.tensor([.03, .97], device=dev)).tolist()
    want = 0.0 if t > .9 else L(2, 500) / max(high - low, 1)
    return (a - low * torch.ones(3, device=dev)[:, None, None]) * min(want, .6), w, 1.1 / scale


def stars(f):
    """Csillagmező (3, S, S) zajegységben: fényerő, szín, elhelyezkedés, és egyetlen közös csillagalak."""
    n = int(L(6, 1100))
    pos = g.uniform(0, S, (n, 2))
    if g.random() < .15:  # halmaz
        m = int(n * g.uniform(.4, .95))
        pos[:m] = g.normal(g.uniform(.3, .7, 2) * S, L(8, 70), (m, 2))
    flux = 10 ** (.25 + g.exponential(1 / g.uniform(1.5, 2.6), n))
    if g.random() < .5:
        flux[:int(g.integers(1, 4))] = 10 ** g.uniform(2.5, 4.6)
    warm = g.normal(0, .35, n)
    color = np.stack([np.exp(.7 * warm), np.ones(n), np.exp(-.9 * warm)], 1)
    color /= (color @ np.array([.3, .5, .2]))[:, None]
    amp = torch.tensor(flux[:, None] * color, dtype=torch.float32, device=dev)
    xy = torch.tensor(pos, dtype=torch.float32, device=dev)
    i, t = xy.floor().long(), xy - xy.floor()
    dots = torch.zeros(3, S * S, device=dev)
    for dy in (0, 1):
        for dx in (0, 1):
            w = (t[:, 0] if dy else 1 - t[:, 0]) * (t[:, 1] if dx else 1 - t[:, 1])
            dots.index_add_(1, ((i[:, 0] + dy) % S) * S + (i[:, 1] + dx) % S, (amp * w[:, None]).T)
    dots = dots.view(3, S, S)
    beta, ell, ang = g.uniform(2.3, 6), abs(g.normal(0, .06)), g.uniform(0, np.pi)
    trail, coma, turn = (L(.5, 2.6) * f if g.random() < .22 else 0), (g.uniform(.3, 1) if g.random() < .15 else 0), g.uniform(0, 2 * np.pi)
    tint = (g.uniform(.9, 1.15), 1.0, g.uniform(.9, 1.3))
    glow = [(10 ** g.uniform(-3.6, -2), L(4, 24), g.uniform(1.5, 2.8), g.uniform(.5, 1.6, 3)) for _ in range(int(g.integers(0, 3)))]
    spike = (10 ** g.uniform(-3, -1.8), g.uniform(0, np.pi / 2), L(8, 60)) if g.random() < .12 else None
    ker = []
    for c in range(3):
        k = moffat(f * tint[c], beta, ell, ang)
        peak = float(k.max())
        if coma:
            for q in (.5, 1.0, 1.6):
                sh = (int(round(np.sin(turn) * q * f * .7)), int(round(np.cos(turn) * q * f * .7)))
                k = k + coma * .35 * torch.roll(moffat(f * (1 + .7 * q), beta), sh, (0, 1)) * (1 + .7 * q) ** -.5
        if trail:
            m = max(2, int(np.ceil(trail)))
            k = sum(torch.roll(k, (int(round(np.sin(turn) * (q / (m - 1) - .5) * trail)), int(round(np.cos(turn) * (q / (m - 1) - .5) * trail))), (0, 1)) for q in range(m)) / m
        k = k / peak
        for share, r, p, col in glow:
            # az egész képet elárasztó fényt nem lehet megkülönböztetni a háttértől, ezért az udvar véges
            k = k + share * float(col[c]) * (1 + (xx * xx + yy * yy) / (r * r)) ** -p * torch.exp(-(xx * xx + yy * yy) / 4000)
        if spike:
            share, a, length = spike
            for q in (0, np.pi / 2):
                u, v = xx * np.cos(a + q) + yy * np.sin(a + q), -xx * np.sin(a + q) + yy * np.cos(a + q)
                k = k + share * torch.exp(-u.abs() / length - (v / (.35 * f)) ** 2)
        ker.append(k)
    k = torch.fft.rfft2(torch.fft.ifftshift(torch.stack(ker), (1, 2)))
    return torch.fft.irfft2(torch.fft.rfft2(dots) * k, s=(S, S)).clamp(min=0), beta


def blurred(a, f, beta):
    """A háttér ugyanolyan életlen, mint a csillagok, különben a galaxis csomóit az élességükről ismerné fel."""
    if f < .4:
        return a
    k = moffat(f, beta)
    pad = (S - C) // 2
    x = F.pad(a[None], (pad,) * 4, mode="reflect")[0]
    return torch.fft.irfft2(torch.fft.rfft2(x) * torch.fft.rfft2(torch.fft.ifftshift(k)), s=(S, S))[:, pad:pad + C, pad:pad + C]


def stretch(x, top):
    """Ugyanaz a nyújtás, mint a szerkesztőben, zajegységben."""
    lo = -2.8
    z = 2.8 / (top + 2.8)
    m = .8 * z / (.2 + z - .4 * z)  # ettől lesz a háttér 0,2
    x = ((x - lo) / (top - lo)).clamp(0, 1)
    return ((m - 1) * x / ((2 * m - 1) * x - m)).clamp(0, 1)


def batch(items, n):
    xs, ys, ws = [], [], []
    for _ in range(n):
        f = float(np.clip(g.normal(3.1, .8), 1.7, 5.2))
        a, w, sharp = scene(items)
        st, beta = stars(f)
        a = blurred(a, np.sqrt(max(f * f - sharp * sharp, 0)), beta)
        pad = (S - C) // 2
        st = st[:, pad:pad + C, pad:pad + C]
        noise = torch.randn(3, C, C, device=dev)
        if g.random() < .7:  # a stackelt kép zaja egy kicsit összefügg a szomszédokkal
            q = g.uniform(.2, .8)
            noise = (1 - q) * noise + q * F.avg_pool2d(noise[None], 3, 1, 1)[0] * 3
            noise = noise / noise.std()
        noise = noise * g.choice([.15, .4, .7, 1.0, 1.0]) * g.uniform(.8, 1.2)
        gain, top = L(15, 400), L(120, 6000)
        full = a + st
        x = full + noise * torch.sqrt(1 + full.clamp(0) / gain)
        y = a + noise * torch.sqrt(1 + a.clamp(0) / gain)
        xs.append(stretch(x, top))
        ys.append(stretch(y, top))
        ws.append(w)
    e = slice(EDGE, EDGE + P)
    return torch.stack(xs), torch.stack(ys)[:, :, e, e], torch.stack(ws)[:, None, e, e]


def loss_of(p, x, y, w):
    """Átlagos eltérés több léptékben; a csillagok helye többet számít, mert a kép nagy részén nincs teendő."""
    w = w * (1 + 3 * ((x - y).amax(1, keepdim=True) > .03).float())
    total, e = 0, (p - y) * w
    for s in (1, 1, 1, .7):
        total = total + s * (torch.sqrt(e * e + 1e-6).mean() + (torch.sqrt((e[..., 1:] - e[..., :-1]) ** 2 + 1e-6).mean() + torch.sqrt((e[..., 1:, :] - e[..., :-1, :]) ** 2 + 1e-6).mean()))
        e = F.avg_pool2d(e, 2)
    return total


def check(net):
    """(maradó csillagfény aránya, jelenetenkénti közép; belenyúlás máshol ezrelékben) ismeretlen hátterű képeken."""
    global g
    keep, g = g, np.random.default_rng(9)
    torch.manual_seed(9)
    items = [[q for q in test if not q[0]], [q for q in test if q[0]]]
    a, c, d = [], 0.0, 0.0
    with torch.no_grad():
        for _ in range(10):
            x, y, w = batch(items, B)
            p = net(x)[:, :, EDGE:-EDGE, EDGE:-EDGE]
            x = x[:, :, EDGE:-EDGE, EDGE:-EDGE]
            on = ((x - y).amax(1, keepdim=True) > .03) * w
            off = ((x - y).amax(1, keepdim=True) < .002) * w
            u, v = (((p - y) ** 2) * on).sum((1, 2, 3)), (((x - y) ** 2) * on).sum((1, 2, 3))
            a += torch.sqrt(u / v)[v > .01].tolist()
            c, d = c + float((((p - y) ** 2) * off).sum()), d + 3 * float(off.sum())
    g = keep
    torch.manual_seed(int(time.time()))
    return float(np.median(a)), 1000 * (c / max(d, 1)) ** .5


net = Deep(WIDTH).to(dev)
opt = torch.optim.AdamW(net.parameters(), LR, weight_decay=1e-5)
ema = {k: v.detach().clone() for k, v in net.state_dict().items()}
print(round(sum(p.numel() for p in net.parameters()) / 1e6, 2), "millió paraméter", flush=True)


def averaged():
    a = Deep(WIDTH).to(dev)
    a.load_state_dict(ema)
    return a.eval()


if os.name == "nt":  # amíg ez a program fut, a gép ne aludjon el; kilépéskor magától megszűnik
    import ctypes
    ctypes.windll.kernel32.SetThreadExecutionState(0x80000001)
t0, step, shown, saved = time.time(), 0, 0, 0
while (used := time.time() - t0) < minutes * 60:
    for q in opt.param_groups:
        q["lr"] = LR * min(1, (step + 1) / 500) * (.5 + .5 * np.cos(np.pi * used / (minutes * 60))) + 1e-6
    x, y, w = batch([[pics[i] for i in k] for k in kinds], B)
    with torch.autocast(device_type=dev, dtype=torch.bfloat16, enabled=dev == "cuda"):
        p = net(x)[:, :, EDGE:-EDGE, EDGE:-EDGE]
    loss = loss_of(p.float(), x[:, :, EDGE:-EDGE, EDGE:-EDGE], y, w)
    opt.zero_grad(set_to_none=True)
    loss.backward()
    torch.nn.utils.clip_grad_norm_(net.parameters(), 1.0)
    opt.step()
    step += 1
    if step % 10 == 0:
        with torch.no_grad():
            for k, v in net.state_dict().items():
                ema[k].lerp_(v, .01)
    if used - shown > 120 or step == 200:
        shown = used
        print("%.0f perc, %d lépés, maradó csillag %.3f, belenyúlás %.2f ezrelék" % (used / 60, step, *check(averaged() if step > 2500 else net)), flush=True)
        torch.save(dict(c=WIDTH, net=ema), out)
        if used - saved > 900:  # köztes állapotok: a túl hosszú tanítás a valódi képeken rosszabb is lehet
            saved = used
            torch.save(dict(c=WIDTH, net=ema), out.replace(".pt", f"-{used / 60:.0f}.pt"))
torch.save(dict(c=WIDTH, net=ema), out)
print("kész: %d lépés, maradó csillag %.3f, belenyúlás %.2f ezrelék" % (step, *check(averaged())), flush=True)
