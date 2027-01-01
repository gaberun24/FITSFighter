"""Üstökös mód: a mag megkeresése a képeken, a mozgása, és a kész kép összerakása.

Az üstökös a csillagokhoz képest elmozdul, ezért két stack készül: az egyik a csillagokra igazítva,
a másik a magra. A végső kép a másodikból az üstökös, az elsőből a csillagok."""
import re
from datetime import datetime

import cv2
import numpy as np

from . import align, retegek, stars

NAME = re.compile(r"^(?:[CPDXAI][-/ ]?\d{4}\b|\d{1,3}P\b)|comet|üstökös", re.I)


def is_comet(name):
    return bool(NAME.search(name or ""))


def nucleus(cfa, near=None):
    """A mag helye a kép saját koordinátáin: a legfényesebb kiterjedt folt a csillagok kitakarása után."""
    lum = stars.luminance(stars.cool(cfa))
    h, w = lum.shape
    lum = lum - cv2.resize(cv2.medianBlur(stars.grid_median(lum, 120), 5), (w, h), interpolation=cv2.INTER_LINEAR)
    s, _, noise = stars.detect(cfa)
    size = max(stars.typical_fwhm(s), 2.0)
    ok = np.ones((h, w), np.float32)
    for x, y, flux, f in s:
        if f < 1.7 * size:  # a kóma maga is lehet a listán, azt nem takarja ki
            cv2.circle(ok, (int(x), int(y)), int(np.ceil(min(12, 1.6 * size) + 2)), 0, -1)
    sig = 2.6 * size
    num, den = cv2.GaussianBlur(lum * ok, (0, 0), sig), cv2.GaussianBlur(ok, (0, 0), sig)
    soft = np.where(den > .15, num / np.maximum(den, .15), 0)
    a, b = int(.12 * h), int(.12 * w)
    if near is not None:
        x, y = near
        win = np.s_[max(0, int(y) - 60):int(y) + 61, max(0, int(x) - 60):int(x) + 61]
    else:
        win = np.s_[a:h - a, b:w - b]
    cut = soft[win]
    if not cut.size or cut.max() < 1.2 * noise / sig ** .5:
        return None
    dy, dx = np.unravel_index(cut.argmax(), cut.shape)
    y, x = dy + win[0].start, dx + win[1].start
    r = int(3 * size)
    y0, y1, x0, x1 = max(0, y - r), min(h, y + r + 1), max(0, x - r), min(w, x + r + 1)
    fine = cv2.GaussianBlur(lum, (0, 0), size / 2)[y0:y1, x0:x1]
    v = np.maximum(fine - .55 * fine.max(), 0)
    if v.sum() <= 0:
        return float(x), float(y)
    yy, xx = np.mgrid[y0:y1, x0:x1]
    return float((v * xx).sum() / v.sum()), float((v * yy).sum() / v.sum())


def path(times, points, tol=5.0):
    """Egyenes vonalú mozgás a mért helyekből, a tévedések nélkül. Visszaad: függvény idő -> (x, y), vagy None."""
    t, p = np.asarray(times, float), np.asarray(points, float)
    if len(t) < 5:
        return None
    t0 = t.mean()
    u = (t - t0) / 60
    best = None
    for i in range(len(u)):
        for j in range(i + max(1, len(u) // 4), len(u), max(1, len(u) // 12)):
            if u[j] == u[i]:
                continue
            v = (p[j] - p[i]) / (u[j] - u[i])
            ok = np.hypot(*(p - (p[i] + v * (u[:, None] - u[i]))).T) < tol
            if best is None or ok.sum() > best.sum():
                best = ok
    if best is None or best.sum() < max(5, .5 * len(u)):
        return None
    A = np.c_[np.ones(best.sum()), u[best]]
    k = np.linalg.lstsq(A, p[best], rcond=None)[0]
    return lambda s: k[0] + k[1] * (s - t0) / 60


def seconds(when):
    return datetime.fromisoformat(when[:26]).timestamp()


def follow(frames, anchor):
    """A képek illesztésének eltolása úgy, hogy a mag egy helyben maradjon.
    frames: [{cfa, H, ido}]. Visszaad: (új H-k, a mag helye a közös rácson, csillagmaszkok) vagy None."""
    seen, times, near = [], [], None
    for f in frames:
        q = nucleus(f["cfa"], near)
        if q is None and near is not None:
            q = nucleus(f["cfa"])
        if q is not None:
            near = q
            seen.append(align.apply(f["H"], [q])[0])
            times.append(seconds(f["ido"]))
    go = path(times, seen) if len(seen) >= .5 * len(frames) else None
    if go is None:
        return None
    if anchor is None:
        anchor = go(seconds(frames[len(frames) // 2]["ido"]))
    out, keep = [], []
    for f in frames:
        at = go(seconds(f["ido"]))
        dx, dy = np.asarray(anchor) - at
        out.append(np.array([[1, 0, dx], [0, 1, dy], [0, 0, 1]]) @ f["H"])
        keep.append(without_stars(f["cfa"], align.apply(np.linalg.inv(f["H"]), [at])[0]))
    return out, [float(v) for v in anchor], keep


def without_stars(cfa, head):
    """Maszk: 0 a csillagok helyén. A mag közvetlen környékét nem takarja ki."""
    s, _, noise = stars.detect(cfa)
    size = max(stars.typical_fwhm(s), 2.0)
    keep = np.ones(cfa.shape, np.uint8)
    for x, y, flux, f in s:
        if np.hypot(x - head[0], y - head[1]) < 5 * size and f > 1.4 * size:
            continue
        peak = flux / (1.13 * max(f, size) ** 2)
        r = size * (1.1 + .55 * np.log2(max(1.0, peak / (2 * noise))) ** .8)
        if np.hypot(x - head[0], y - head[1]) > 2.5 * size:
            cv2.circle(keep, (int(round(x)), int(round(y))), int(np.ceil(min(r, 14 * size))), 0, -1)
    return keep


def compose(star_img, star_cover, comet, zaj, fwhm):
    """Az üstökös a saját stackjéből, a csillagok a másikból. comet: (kép, lefedettség) ugyanazon a vásznon."""
    img, cover = comet
    top = float(np.percentile(star_img[::3, ::3], 99.99))
    meta = dict(zaj=zaj, fwhm=fwhm, top=max(top, 20 * zaj))
    base, _ = retegek.split(star_img, meta)
    lamps = np.maximum(star_img - base, 0)
    # a kóma helyén a csillagra igazított stackben elkent üstökös van, onnan csak a biztos csillagok kellenek
    lamps[lamps.max(2) < 3 * zaj] = 0
    return img + lamps, np.minimum(cover, star_cover)
