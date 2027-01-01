"""Adagok stackelése. Két menetben dolgozik, így illesztett képeket nem kell tárolni:
az elsőben átlagot és szórást gyűjt, a másodikban a kiugró pixelek nélkül összegez."""
import json
import os
from concurrent.futures import ThreadPoolExecutor

import cv2
import numpy as np

from . import align, fajlok, kepfajl
from .stars import grid_median

BAYER = {"GRBG": cv2.COLOR_BayerGRBG2RGB, "RGGB": cv2.COLOR_BayerRGGB2RGB,
         "GBRG": cv2.COLOR_BayerGBRG2RGB, "BGGR": cv2.COLOR_BayerBGGR2RGB}


MONO = "MONO"  # fekete-fehér kamera: minden képpont ugyanaz a (nulladik) szín, a részstack egycsatornás


def _color_index(bayer):
    return [[0, 0], [0, 0]] if bayer == MONO else [["RGB".index(bayer[y * 2 + x]) for x in (0, 1)] for y in (0, 1)]


class Stopped(Exception):
    """A munkát félbe kellett hagyni (szünet vagy leállítás)."""


def fix_hot_pixels(cfa, bg, noise, mono=False):
    """Magányos forró pixelek javítása az azonos színű szomszédok alapján."""
    ring = np.ones((3, 3), np.uint8)
    ring[1, 1] = 0
    out, step = cfa, 1 if mono else 2
    for y in range(step):
        for x in range(step):
            p = cfa[y::step, x::step].copy()
            top = cv2.dilate(p, ring).astype(np.float32)
            v = p.astype(np.float32)
            hot = (v - top > 10 * noise) & (top - bg < 0.1 * (v - bg) + 4 * noise)
            if hot.any():
                if out is cfa:
                    out = cfa.copy()
                p[hot] = cv2.medianBlur(p, 3)[hot]
                out[y::step, x::step] = p
    return out


def background_plane(cfa, bayer="GRBG"):
    """Lineáris háttér csatornánként [állandó, x, y], közvetlenül a Bayer-pixelekből.
    A fényes részek (köd, galaxis) nem számítanak bele."""
    colors = _color_index(bayer)
    planes = np.zeros((1 if bayer == MONO else 3, 3), np.float32)
    for c in range(len(planes)):
        sub = [cfa[y::2, x::2] for y in (0, 1) for x in (0, 1) if colors[y][x] == c]
        g = np.mean([grid_median(s, 45) for s in sub], axis=0)
        ny, nx = g.shape
        yy, xx = np.mgrid[0:ny, 0:nx]
        A = np.c_[np.ones(g.size), ((xx + .5) / nx - .5).ravel(), ((yy + .5) / ny - .5).ravel()]
        z, ok = g.ravel().astype(np.float64), np.ones(g.size, bool)
        for _ in range(6):
            coef, *_ = np.linalg.lstsq(A[ok], z[ok], rcond=None)
            res = z - A @ coef
            s = 1.4826 * np.median(np.abs(res[ok] - np.median(res[ok]))) + 1e-6
            new = (res < 2.0 * s) & (res > -4 * s)
            if new.sum() < 12 or (new == ok).all():
                break
            ok = new
        planes[c] = coef
    return planes


def _ramp(planes, h, w):
    x = ((np.arange(w, dtype=np.float32) + .5) / w - .5)[None, :, None]
    y = ((np.arange(h, dtype=np.float32) + .5) / h - .5)[:, None, None]
    return x * planes[:, 1] + (planes[:, 0] + y * planes[:, 2])


def load_rgb(f):
    cfa = f["cfa"]
    if f["bayer"] == MONO:
        img = cfa.astype(np.float32)[:, :, None]
    else:
        img = cv2.cvtColor(cfa, BAYER.get(f["bayer"], BAYER["GRBG"])).astype(np.float32)
    img -= _ramp(f["plane"], *cfa.shape)
    img *= np.float32(f["k"])
    return img


def frame_box(H, w, h):
    c = align.apply(H, [[0, 0], [w - 1, 0], [w - 1, h - 1], [0, h - 1]])
    x0, y0 = np.floor(c.min(0)).astype(int)
    x1, y1 = np.ceil(c.max(0)).astype(int) + 1
    return int(x0), int(y0), int(x1), int(y1)


def union(boxes):
    b = np.array(boxes)
    return int(b[:, 0].min()), int(b[:, 1].min()), int(b[:, 2].max()), int(b[:, 3].max())


def warp(img, H, box, keep=None):
    """keep: 0 ott, ahol a kép pixeleit ki kell hagyni."""
    x0, y0, x1, y1 = box
    T = np.array([[1, 0, -x0], [0, 1, -y0], [0, 0, 1]], np.float64) @ H
    size = (x1 - x0, y1 - y0)
    out = cv2.warpPerspective(img, T, size, flags=cv2.INTER_CUBIC, borderMode=cv2.BORDER_REPLICATE).reshape(size[1], size[0], -1)
    good = np.zeros(img.shape[:2], np.uint8)
    good[3:-3, 3:-3] = 1 if keep is None else keep[3:-3, 3:-3]
    good = cv2.warpPerspective(good, T, size, flags=cv2.INTER_NEAREST, borderValue=0)
    return out, good.astype(bool)


def _drizzle(S, W, val, ok, T, zoom, drop, weight, bayer):
    """Drizzle téglalap alakú cseppekkel. Minden finom pixel megkeresi a legközelebbi négy
    eredeti Bayer-pixelt, és azzal az aránnyal veszi figyelembe, amennyire a csepp ráesik."""
    h, w = val.shape
    vals, wts = np.zeros((h, w, S.shape[2]), np.float32), np.zeros((h, w, S.shape[2]), np.float32)
    for by, row in enumerate(_color_index(bayer)):
        for bx, c in enumerate(row):
            o = ok[by::2, bx::2].astype(np.float32)
            wts[by::2, bx::2, c] = o
            vals[by::2, bx::2, c] = val[by::2, bx::2] * o
    inv = np.linalg.inv(T).astype(np.float64)
    box = frame_box(T, w, h)
    X0, Y0 = max(0, box[0] * zoom - zoom), max(0, box[1] * zoom - zoom)
    X1, Y1 = min(S.shape[1], box[2] * zoom + zoom), min(S.shape[0], box[3] * zoom + zoom)
    half, side = (drop + 1 / zoom) / 2, min(drop, 1 / zoom)
    overlap = lambda d: np.clip(half - d, 0, side)
    gx = (np.arange(X0, X1) + .5) / zoom - .5
    for top in range(Y0, Y1, 256):
        gy = ((np.arange(top, min(top + 256, Y1)) + .5) / zoom - .5)[:, None]
        den = inv[2, 0] * gx + inv[2, 1] * gy + inv[2, 2]
        u = ((inv[0, 0] * gx + inv[0, 1] * gy + inv[0, 2]) / den).astype(np.float32)
        v = ((inv[1, 0] * gx + inv[1, 1] * gy + inv[1, 2]) / den).astype(np.float32)
        fu, fv = np.floor(u), np.floor(v)
        sl = np.s_[top:top + len(gy), X0:X1]
        for dy in (0, 1):
            ky = overlap(np.abs(v - fv - dy))
            for dx in (0, 1):
                kw = (ky * overlap(np.abs(u - fu - dx)) * np.float32(weight * zoom * zoom))[:, :, None]
                at = dict(map1=fu + dx, map2=fv + dy, interpolation=cv2.INTER_NEAREST, borderMode=cv2.BORDER_CONSTANT)
                S[sl] += cv2.remap(vals, **at).reshape(kw.shape[:2] + (-1,)) * kw
                W[sl] += cv2.remap(wts, **at).reshape(kw.shape[:2] + (-1,)) * kw


def _mosaic(img, colors):
    out = np.empty(img.shape[:2], np.float32)
    for y, row in enumerate(colors):
        for x, c in enumerate(row):
            out[y::2, x::2] = img[y::2, x::2, c]
    return out


def _trails(high, dev, limit):
    """A már kidobott fényes csíkok halvány széle: ahol legalább három kidobott pixel van egymás mellett, ott a
    szomszédokra szigorúbb határ érvényes. Magányos kidobott pixel körül nem változik semmi."""
    core = cv2.boxFilter(high.astype(np.float32), -1, (3, 3), normalize=False).reshape(high.shape) >= 2.5
    near = cv2.dilate((core & high).astype(np.uint8), np.ones((5, 5), np.uint8)).reshape(high.shape) > 0
    return near & (dev > .6 * limit)


def stack_batch(frames, sigma=3.0, drizzle=1, drop=0.7, tick=None, cfa=False, thorough=False):
    """frames: [{cfa, plane, H, k, w, noise, bayer}], k = szorzó közös skálára, w = súly.
    cfa=True: a színes érzékelőpontok eredeti méretben is közvetlenül kerülnek a közös rácsra, a hiányzó színek
    kitalálása nélkül (drizzle-nél mindig így van). Egy 90 képes M 51 adagon 5%-kal kisebb csillagokat adott,
    a nagyobb foltok zaja viszont 1-7%-kal nőtt.
    thorough=True: a kiugró értékek nélkül új átlagot és szórást számol, és ahhoz méri újra az összes képet. Akkor kell,
    ha egy erős hiba mellett gyengébbek is vannak ugyanott, mert azokat egy körben eltakarja. Kb. 2,5-szer lassabb.
    Visszaad: dict(S, W, x0, y0, scale, rejected); S és W alakja (H, W, 3), fekete-fehér kameránál (H, W, 1)."""
    tick = tick or (lambda *_: None)
    cfa = cfa or drizzle > 1
    boxes = [frame_box(f["H"], f["cfa"].shape[1], f["cfa"].shape[0]) for f in frames]
    x0, y0, x1, y1 = union(boxes)
    ch = 1 if frames[0]["bayer"] == MONO else 3
    shape = (y1 - y0, x1 - x0, ch)
    place = lambda b: np.s_[b[1] - y0:b[3] - y0, b[0] - x0:b[2] - x0]
    n = np.zeros(shape, np.float32)
    s1, s2 = np.zeros(shape, np.float32), np.zeros(shape, np.float32)
    steps = len(frames) * (2 if thorough else 1)

    def test(img, good, sl, f, mine):
        """Melyik pixel marad a többi képhez mérve. mine: benne van-e ez a kép az összegekben (pixelenként)."""
        fn = f["noise"] * f["k"]
        # a vizsgált kép nélküli átlag és szórás: így egy műhold nem rejti el saját magát
        c = n[sl] - mine
        m = np.maximum(c, 1)
        mu = (s1[sl] - img * mine) / m
        var = (s2[sl] - img * img * mine) / m - mu * mu
        var *= m / np.maximum(m - 1, 1)
        dev = img - mu
        limit = sigma * np.sqrt(np.maximum(var, (0.6 * fn) ** 2))
        bad = np.abs(dev) > limit
        bad |= _trails(bad & (dev > 0), dev, limit)
        return (~bad | (c < 4)) & good[:, :, None]

    for i, (f, b) in enumerate(zip(frames, boxes)):
        tick("átlag", i, steps)
        img, good = warp(load_rgb(f), f["H"], b, f.get("keep"))
        img[~good] = 0
        sl = place(b)
        n[sl] += good[:, :, None]
        s1[sl] += img
        s2[sl] += img * img
    if thorough:
        n2, t1, t2 = np.zeros_like(n), np.zeros_like(s1), np.zeros_like(s2)
    for i, (f, b) in enumerate(zip(frames, boxes) if thorough else ()):
        tick("átlag", len(frames) + i, steps)
        img, good = warp(load_rgb(f), f["H"], b, f.get("keep"))
        img[~good] = 0
        sl = place(b)
        ok = test(img, good, sl, f, good[:, :, None].astype(np.float32))
        n2[sl] += ok
        t1[sl] += np.where(ok, img, 0)
        t2[sl] += np.where(ok, img * img, 0)
    if thorough:
        few = n2 < np.minimum(n, 3)  # ahol alig maradt kép, ott az első kör összege érvényes
        for a, b in ((n, n2), (s1, t1), (s2, t2)):
            a[~few] = b[~few]
        del n2, t1, t2, few
    rejected = used = 0
    if not cfa:
        S, W = np.zeros(shape, np.float32), np.zeros(shape, np.float32)
    else:
        S = np.zeros((shape[0] * drizzle, shape[1] * drizzle, ch), np.float32)
        W = np.zeros_like(S)
        m = np.maximum(n, 1)
        mean = s1 / m
        std = np.sqrt(np.maximum(s2 / m - mean * mean, 0) * (m / np.maximum(m - 1, 1)))
        grad = np.stack([np.abs(cv2.Laplacian(mean[:, :, c], cv2.CV_32F, ksize=1)) for c in range(ch)], 2)
        del s1, s2
    for i, (f, b) in enumerate(zip(frames, boxes)):
        tick("összegzés", i, len(frames))
        fn = f["noise"] * f["k"]
        if not cfa:
            img, good = warp(load_rgb(f), f["H"], b, f.get("keep"))
            sl = place(b)
            inside = good[:, :, None]
            if thorough:  # benne van-e a megmaradtak összegében
                c = np.maximum(n[sl], 1)
                mu = s1[sl] / c
                var = np.maximum(s2[sl] / c - mu * mu, 0)
                inside = (np.abs(img - mu) <= sigma * np.sqrt(np.maximum(var, (.6 * fn) ** 2))) & inside
            ok = test(img, good, sl, f, inside.astype(np.float32))
            rejected += int(good.sum()) * ch - int(ok.sum())
            used += int(good.sum()) * ch
            wt = ok.astype(np.float32) * np.float32(f["w"])
            S[sl] += img * wt
            W[sl] += wt
        else:
            raw = f["cfa"]
            h, w = raw.shape
            T = np.array([[1, 0, -x0], [0, 1, -y0], [0, 0, 1]], np.float64) @ f["H"]
            inv = np.linalg.inv(T)
            back = [cv2.warpPerspective(a, inv, (w, h), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE).reshape(h, w, ch)
                    for a in (mean, std, grad)]
            colors = _color_index(f["bayer"])
            pick = lambda a: _mosaic(a, colors)
            val = (raw.astype(np.float32) - pick(np.broadcast_to(_ramp(f["plane"], h, w), (h, w, ch)))) * np.float32(f["k"])
            mu, sd, gr = map(pick, back)
            dev = val - mu
            limit = sigma * np.maximum(sd, fn * 1.5) + 0.7 * gr
            bad = np.abs(dev) > limit
            bad |= _trails(bad & (dev > 0), dev, limit)
            ok = ~bad
            if f.get("keep") is not None:
                ok &= f["keep"] > 0
            ok[:4] = ok[-4:] = False
            ok[:, :4] = ok[:, -4:] = False
            rejected += (h - 8) * (w - 8) - int(ok.sum())
            used += (h - 8) * (w - 8)
            _drizzle(S, W, val, ok, T, drizzle, drop if drizzle > 1 else 1.0, f["w"], f["bayer"])
    return {"S": S, "W": W, "x0": x0 * drizzle, "y0": y0 * drizzle, "scale": drizzle,
            "rejected": rejected / max(used, 1)}


# ---- részstackek és mesterkép a lemezen ----

def save_part(path, part):
    tmp = f"{path}.tmp"
    meta = {k: part[k] for k in ("x0", "y0", "scale", "rejected") if k in part}
    with open(tmp, "wb") as f:
        head = json.dumps({**meta, "shape": part["S"].shape}).encode()
        f.write(len(head).to_bytes(4, "little") + head)
        part["S"].astype(np.float32, copy=False).tofile(f)
        part["W"].astype(np.float32, copy=False).tofile(f)
        f.flush()
        os.fsync(f.fileno())
    fajlok.replace(tmp, path)


def load_part(path):
    with open(path, "rb") as f:
        meta = json.loads(f.read(int.from_bytes(f.read(4), "little")))
        shape = tuple(meta.pop("shape"))
        count = int(np.prod(shape))
        S = np.fromfile(f, np.float32, count)
        W = np.fromfile(f, np.float32, count)
    if W.size != count:
        raise OSError(f"sérült részstack: {path}")
    return {**meta, "S": S.reshape(shape), "W": W.reshape(shape)}


def add_part(master, part, sign=1, own=False, role=None):
    """A részstack hozzáadása a mesterképhez; ha kell, a vászon megnő (mozaik, elfordult látómező).
    own=True: a részstack tömbjei átvehetők, nem kell másolat.
    role: egycsatornás részstack melyik színekbe számít, pirossal kezdve ('100', '011'…); None: csatornánként, ahogy van."""
    h, w, ch = part["S"].shape
    if role and ch == 1:
        if master is None:
            zero = lambda: np.zeros((h, w, 3), np.float32)
            master = {"S": zero(), "W": zero(), "x0": part["x0"], "y0": part["y0"], "scale": part["scale"]}
        to = [c for c in range(3) if role[c] == "1"]
    else:
        to = range(ch)
    if master is None and own and sign > 0:
        return {k: part[k] for k in ("S", "W", "x0", "y0", "scale")}
    if master is None:
        return {"S": sign * part["S"], "W": sign * part["W"], "x0": part["x0"], "y0": part["y0"], "scale": part["scale"]}
    mh, mw = master["S"].shape[:2]
    x0, y0, x1, y1 = union([(master["x0"], master["y0"], master["x0"] + mw, master["y0"] + mh),
                            (part["x0"], part["y0"], part["x0"] + w, part["y0"] + h)])
    if (x1 - x0, y1 - y0) != (mw, mh):
        for k in ("S", "W"):
            big = np.zeros((y1 - y0, x1 - x0, master[k].shape[2]), np.float32)
            big[master["y0"] - y0:master["y0"] - y0 + mh, master["x0"] - x0:master["x0"] - x0 + mw] = master[k]
            master[k] = big
        master["x0"], master["y0"] = x0, y0
    sl = np.s_[part["y0"] - y0:part["y0"] - y0 + h, part["x0"] - x0:part["x0"] - x0 + w]
    for k in ("S", "W"):
        if len(to) < master[k].shape[2] or ch == 1:
            for c in to:
                master[k][sl][:, :, c] += sign * part[k][:, :, 0]
        elif sign > 0:
            master[k][sl] += part[k]
        else:
            master[k][sl] -= part[k]
    return master


def result(master, mono=False):
    """(kép, lefedettség 0..1). Ahol nincs adat, ott 0. mono: a színek külön szűrőkből valók."""
    W = np.maximum(master["W"], 0)
    if not mono:
        top = float(np.percentile(W[::4, ::4, 1][W[::4, ::4, 1] > 0], 99)) if (W[::4, ::4, 1] > 0).any() else 1.0
        good = W > 1e-4 * top
        img = np.where(good, master["S"] / np.where(good, W, 1), 0).astype(np.float32)
        return img, np.clip(W[:, :, 1] / top, 0, 1)
    # külön szűrőkből: a színek súlya nagyon eltérő lehet, ezért mindegyik a sajátjához mérve; a kép ott jó, ahol mindegyik megvan
    tops = np.array([float(np.percentile(q[q > 0], 99)) if (q > 0).any() else 1.0 for q in np.moveaxis(W[::4, ::4], 2, 0)], np.float32)
    good = (W > .02 * tops).all(2)[:, :, None]
    img = np.where(good, master["S"] / np.where(good, W, 1), 0).astype(np.float32)
    return img, np.where(good[:, :, 0], np.clip((W / tops).min(2), 0, 1), 0).astype(np.float32)


def crop_box(cover, level=0.4, share=0.6):
    """A jól lefedett rész befoglaló téglalapja: a szélek, ahol kevés kép fedi egymást, kimaradnak."""
    small = cover[::2, ::2]
    if not (small > 0).any():
        return 0, 0, cover.shape[1], cover.shape[0]
    ok = small >= level * np.median(small[small > 0])
    rows, cols = np.ones(ok.shape[0], bool), np.ones(ok.shape[1], bool)
    for _ in range(3):
        r, c = ok[:, cols].mean(1), ok[rows].mean(0)
        rows, cols = r > share * r.max(), c > share * c.max()
    ys, xs = np.nonzero(rows)[0] * 2, np.nonzero(cols)[0] * 2
    return int(xs[0]), int(ys[0]), int(min(xs[-1] + 2, cover.shape[1])), int(min(ys[-1] + 2, cover.shape[0]))


def reader(paths, ahead=3):
    """Képek beolvasása előre, hogy a processzor ne várjon a NAS-ra."""
    with ThreadPoolExecutor(2) as pool:
        waiting = []
        it = iter(paths)
        for p in it:
            waiting.append((p, pool.submit(kepfajl.read, p)))
            if len(waiting) >= ahead:
                q, fut = waiting.pop(0)
                yield q, fut
        for q, fut in waiting:
            yield q, fut


def color_match(master, part, points, radius=5):
    """Két távcső színeinek összehangolása ugyanazokon a csillagokon mérve.
    points: csillagok (x, y) a közös rácson. Visszaad: szorzó a részstack három csatornájához; a zöld az alap."""
    z = part["scale"]
    r = radius * z
    n = int(np.ceil(2.4 * r))
    yy, xx = np.mgrid[-n:n + 1, -n:n + 1]
    d = np.hypot(xx, yy)
    inner, ring = d <= r, (d > 1.6 * r) & (d <= 2.4 * r)

    def color(m, x, y):
        i, j = int(round((y + .5) * z - .5)) - m["y0"], int(round((x + .5) * z - .5)) - m["x0"]
        h, w = m["S"].shape[:2]
        if not (n <= i < h - n and n <= j < w - n):
            return None
        s = np.s_[i - n:i + n + 1, j - n:j + n + 1]
        wt = m["W"][s]
        if (wt <= 0).any():
            return None
        cut = m["S"][s] / wt
        back = np.median(cut[ring], axis=0)
        err = 1.4826 * np.median(np.abs(cut[ring] - back), axis=0) * np.sqrt(inner.sum())
        f = (cut[inner] - back).sum(0)
        return f / f[1] if (f > 15 * err).all() else None
    rows = []
    for x, y in points:
        a = color(master, x, y)
        b = color(part, x, y) if a is not None else None
        if b is not None:
            rows.append(a / b)
        if len(rows) >= 150:
            break
    if len(rows) < 8:
        return None
    f = np.median(np.array(rows), axis=0)
    return f.astype(np.float32) if ((f > 0.1) & (f < 10)).all() else None
