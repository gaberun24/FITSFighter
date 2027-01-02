"""Csillagok, háttér és zaj mérése egyetlen nyers képen."""
import cv2
import numpy as np

# 3x3-as szimmetrikus átlag: bármelyik Bayer-pixel fölött ugyanazt a színkeveréket adja,
# ezért a csillagok helye nem tolódik el, akkor sem, ha a látómező elfordul.
_LUM = np.float32([[1, 2, 1], [2, 4, 2], [1, 2, 1]]) / 16


def luminance(cfa):
    return cv2.filter2D(cfa.astype(np.float32), -1, _LUM, borderType=cv2.BORDER_REFLECT_101)


LONE = 6  # ennyiszer fényesebb a forró pixel a szomszédjainál; a csillag fénye mindig átterjed a szomszédaira is
WARM = 200  # millió képpontonként ennyi magányos forró pixel fölött az érzékelő meleg: ilyenkor az összeérő párok is gyakoriak


def _quench(out, twins, strip=512):
    """A kiugró képpontok lecserélése helyben az azonos színű szomszédok középső értékére; visszaadja, hány volt. twins: a párban állók is."""
    h, total, found = len(out), 0, []
    for top in range(0, h, strip):
        a, b = max(0, top - 4), min(h, top + strip + 4)
        x = out[a:b].astype(np.float32)
        y = cv2.copyMakeBorder(x, 2, 2, 2, 2, cv2.BORDER_REFLECT_101)
        p, q, r, s = y[:-4, 2:-2], y[4:, 2:-2], y[2:-2, :-4], y[2:-2, 4:]  # két képponttal odébb színes érzékelőn is ugyanaz a szín van
        base = (p + q + r + s - cv2.max(cv2.max(p, q), cv2.max(r, s)) - cv2.min(cv2.min(p, q), cv2.min(r, s))) / 2
        over = x - base
        noise = 1.4826 * float(np.median(np.abs(over[::3, ::3]))) + 1e-6
        ys, xs = np.nonzero(over > 8 * noise)
        wide = cv2.copyMakeBorder(over, 1, 1, 1, 1, cv2.BORDER_CONSTANT, value=0)
        near = np.stack([wide[ys + 1 + i, xs + 1 + j] for i in (-1, 0, 1) for j in (-1, 0, 1) if i or j])
        k = -2 if twins else -1
        hot = (over[ys, xs] > LONE * np.partition(near, k, axis=0)[k]) & (ys >= top - a) & (ys < top - a + strip)
        found.append((ys[hot] + a, xs[hot], base[ys[hot], xs[hot]]))
        total += int(hot.sum())
    for ys, xs, v in found:  # a végén, hogy a sávok határán se számítson, melyik készült el előbb
        out[ys, xs] = v.astype(out.dtype)
    return total


def cool(cfa):
    """A nyers kép a forró pixelek nélkül, a csillagkereséshez és az összeadáshoz. Sötétkép híján ezek is pontnak látszanának, és mivel minden képen
    ugyanott vannak, az illesztés rájuk állna a csillagok helyett. A csillagok közepéhez nem nyúl: a fényük mindig átterjed a közvetlen szomszédokra is."""
    out = cfa.copy()
    if _quench(out, False) > WARM * cfa.size / 1e6:
        for _ in range(4):  # a sűrűn álló forró pixelek rétegenként fogynak el
            if _quench(out, True) < .1 * WARM * cfa.size / 1e6:
                break
    return out


def grid_median(img, cell=60):
    h, w = img.shape
    ny, nx = max(4, round(h / cell)), max(4, round(w / cell))
    ch, cw = h // ny, w // nx
    part = img[:ch * ny, :cw * nx].reshape(ny, ch, nx, cw).transpose(0, 2, 1, 3)
    return np.median(part.reshape(ny, nx, -1)[:, :, ::3], axis=2).astype(np.float32)


def detect(cfa, limit=500):
    """Visszaad: (csillagok [x, y, fluxus, fwhm], háttér, zaj)."""
    lum = luminance(cool(cfa))
    out, bg, noise = _find(lum, limit)
    k = int(round(typical_fwhm(out) / 3))
    if k >= 2:  # hosszú fókusz, nagy csillagok: kicsinyítve keres, különben a fényesek túl nagynak számítanának
        h, w = (n // k * k for n in lum.shape)
        small, _, _ = _find(cv2.resize(lum[:h, :w], (w // k, h // k), interpolation=cv2.INTER_AREA), limit)
        if len(small) >= 8:
            small[:, :2] = (small[:, :2] + .5) * k - .5
            small[:, 2] *= k * k
            small[:, 3] *= k
            out = small
    return out, bg, noise


def _find(lum, limit):
    h, w = lum.shape
    grid = cv2.medianBlur(grid_median(lum), 3)
    bg = cv2.resize(grid, (w, h), interpolation=cv2.INTER_LINEAR)
    flat = lum - bg
    sample = flat[::4, ::4]
    noise = 1.4826 * float(np.median(np.abs(sample - np.median(sample)))) + 1e-6
    mask = (cv2.GaussianBlur(flat, (0, 0), 1.0) > 3.5 * noise).astype(np.uint8)
    n, labels, stats, _ = cv2.connectedComponentsWithStats(mask, connectivity=8)
    area = stats[:, cv2.CC_STAT_AREA]
    keep = (area >= 5) & (area <= 900)
    keep[0] = False
    left, top = stats[:, cv2.CC_STAT_LEFT], stats[:, cv2.CC_STAT_TOP]
    bw, bh = stats[:, cv2.CC_STAT_WIDTH], stats[:, cv2.CC_STAT_HEIGHT]
    keep &= (left > 3) & (top > 3) & (left + bw < w - 3) & (top + bh < h - 3)
    keep &= np.maximum(bw, bh) <= 3 * np.minimum(bw, bh)
    empty = np.zeros((0, 4), np.float32)
    if not keep.any():
        return empty, float(np.median(grid)), noise
    ys, xs = np.nonzero(keep[labels])
    lab = labels[ys, xs]
    v = np.maximum(flat[ys, xs], 0).astype(np.float64)
    total = np.bincount(lab, v, n)
    ok = keep & (total > 0)
    safe = np.where(ok, total, 1)
    cx, cy = np.bincount(lab, v * xs, n) / safe, np.bincount(lab, v * ys, n) / safe
    var = np.bincount(lab, v * ((xs - cx[lab]) ** 2 + (ys - cy[lab]) ** 2), n) / safe / 2
    idx = np.nonzero(ok)[0]
    idx = idx[np.argsort(-total[idx])][:limit]
    out = np.stack([cx[idx], cy[idx], total[idx], 2.3548 * np.sqrt(var[idx])], 1)
    return out.astype(np.float32), float(np.median(grid)), noise


def typical_fwhm(stars):
    """A közepesen fényes csillagok jellemző mérete, pixelben."""
    if len(stars) < 5:
        return 0.0
    part = stars[len(stars) // 20: max(6, len(stars) // 2)]
    return float(np.median(part[:, 3]))
