"""Előnézetek a mesterképből: fehéregyensúly, nyújtás, szerkesztés."""
import os

import cv2
import numpy as np

from . import fajlok, kevero, szerkeszto, vagas
from .platesolve import to_pixel
from .stack import crop_box


def white_balance(img, ok):
    """Színszorzók, amelyekkel a képen lévő csillagok jellemző színe fehér lesz.
    Csak a kis, fényes foltokat nézi, így a ködök és galaxisok színe nem húzza el."""
    ker = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (25, 25))
    k = max(1.0, max(img.shape[:2]) / 2000)
    size = (round(img.shape[1] / k), round(img.shape[0] / k))
    small = [cv2.GaussianBlur(cv2.resize(img[:, :, c], size, interpolation=cv2.INTER_AREA), (0, 0), 1.2) for c in range(3)]
    hat = [cv2.morphologyEx(s, cv2.MORPH_TOPHAT, ker) for s in small]
    mask = cv2.resize(ok.astype(np.uint8), size, interpolation=cv2.INTER_NEAREST) > 0
    dev = [1.4826 * float(np.median(np.abs(h[mask][::5] - np.median(h[mask][::5])))) + 1e-9 for h in hat]
    top = float(np.percentile(hat[1][mask], 99.98))
    pick = mask & (hat[1] < 0.6 * top)
    for h, d in zip(hat, dev):
        pick &= h > 12 * d
    if pick.sum() < 60:
        return np.ones(3, np.float32)
    gain = np.array([np.median(hat[1][pick] / h[pick]) for h in hat], np.float32)
    return np.clip(gain, 0.3, 4.0)


def catalog_balance(img, wcs, cat, scale=1):
    """Fehéregyensúly a csillagok katalógusból ismert valódi színe alapján: a Naphoz hasonló csillag lesz fehér."""
    h, w = img.shape[:2]
    x, y, ok = to_pixel(wcs, cat[:, 0], cat[:, 1])
    r = 5 * scale
    ok &= np.isfinite(cat[:, 3]) & (np.abs(cat[:, 3]) < 2.2) & (cat[:, 2] > 8.5) & (x > 3 * r) & (y > 3 * r) & (x < w - 3 * r) & (y < h - 3 * r)
    rows = []
    n = int(2.4 * r)
    gy, gx = np.mgrid[-n:n + 1, -n:n + 1]
    d = np.hypot(gx, gy)
    inner, ring = d <= r, (d > 1.6 * r) & (d <= 2.4 * r)
    for a, b, bv in zip(x[ok], y[ok], cat[ok, 3]):
        i, j = int(round(b)), int(round(a))
        cut = img[i - n:i + n + 1, j - n:j + n + 1]
        if cut.shape[:2] != d.shape:
            continue
        back = np.median(cut[ring], axis=0)
        f = (cut[inner] - back).sum(0)
        err = (np.abs(cut[ring] - back).mean(0) * 1.25 * np.sqrt(inner.sum()))
        if (f > 12 * err).all():
            rows.append((bv, np.log2(f[1] / f[0]), np.log2(f[1] / f[2])))
    if len(rows) < 12:
        return None
    t = np.array(rows)
    A = np.c_[np.ones(len(t)), t[:, 0] - 0.76]  # a Nap színe a Tycho-rendszerben: B-V = 0,76
    out = []
    for c in (1, 2):
        keep = np.ones(len(t), bool)
        for _ in range(6):
            k, *_ = np.linalg.lstsq(A[keep], t[keep, c], rcond=None)
            res = t[:, c] - A @ k
            keep = np.abs(res) < max(0.05, 2.5 * 1.4826 * np.median(np.abs(res[keep])))
            if keep.sum() < 8:
                return None
        out.append(2 ** k[0])
    gain = np.array([out[0], 1, out[1]], np.float32)
    return gain if (0.3 < gain).all() and (gain < 4).all() else None


def save(path, rgb, quality=88):
    ext = os.path.splitext(path)[1]
    args = [cv2.IMWRITE_JPEG_QUALITY, quality] if ext == ".jpg" else []
    if args and quality >= 95:  # a letölthető képen az apró csillagok színe is maradjon meg
        args += [cv2.IMWRITE_JPEG_SAMPLING_FACTOR, cv2.IMWRITE_JPEG_SAMPLING_FACTOR_444]
    ok, buf = cv2.imencode(ext, cv2.cvtColor(rgb, cv2.COLOR_RGB2BGR), args)
    if not ok:
        raise OSError(f"nem sikerült menteni: {path}")
    with open(path + ".tmp", "wb") as f:
        f.write(buf.tobytes())
    fajlok.replace(path + ".tmp", path)


def fit(img, side):
    h, w = img.shape[:2]
    k = side / max(h, w)
    return img if k >= 1 else cv2.resize(img, (round(w * k), round(h * k)), interpolation=cv2.INTER_AREA)


def write_all(folder, img, cover, gain=None, edit=None, fwhm=3.0, filters=None):
    """Előnézetek a mesterképből, a mentett szerkesztéssel. Visszaad: (szélesség, magasság, bal, felső)."""
    code, meta, box = write_linear(folder, img, cover, gain, fwhm, filters)
    write_edited(folder, code, meta, edit)
    return box


def write_linear(folder, img, cover, gain=None, fwhm=3.0, filters=None):
    """A kidolgozás alapja a mesterképből: (lineáris kép, adatai, (szélesség, magasság, bal, felső)). Külön lépés, hogy a hívó a kidolgozás
    előtt elengedhesse a mesterképet: nagy mozaiknál a kettő együtt nem fér el a memóriában.
    filters: {betű: függvény} a fekete-fehér kamera szűrőnkénti stackjei ugyanazon a rácson; a keverő ezekből készít külön rétegeket."""
    x0, y0, x1, y1 = crop_box(cover)
    img, cover = img[y0:y1, x0:x1], cover[y0:y1, x0:x1]
    ok = cover > 0.3 if (cover > 0.3).any() else np.ones(cover.shape, bool)
    code, meta = szerkeszto.save_linear(folder, img, cover, white_balance(img, ok) if gain is None else gain, fwhm)
    lin = np.clip(img / (float(np.percentile(img, 99.995)) or 1.0), 0, 1)
    for old in (f for f in os.listdir(folder) if f.startswith("szuro-") and f[6:-4] not in (filters or {})):
        fajlok.remove(os.path.join(folder, old))
    for k, f in (filters or {}).items():
        np.save(f"{folder}/szuro.tmp.npy", f()[y0:y1, x0:x1].astype(np.float32))
        fajlok.replace(f"{folder}/szuro.tmp.npy", f"{folder}/szuro-{k}.npy")
    meta["kevero"] = kevero.Maps(folder)
    save(f"{folder}/nyers.jpg", fit((lin * 255 + .5).astype(np.uint8), 1600), 85)
    return code, meta, (x1 - x0, y1 - y0, x0, y0)


def write_edited(folder, code, meta, edit):
    """teljes.png, kep.jpg és kicsi.jpg a lineáris képből és a szerkesztés beállításaiból."""
    full = szerkeszto.render(code, meta, edit)
    save(f"{folder}/teljes.png", vagas.cut(full, edit or {}))  # ez a letölthető kész kép: a vágás csak itt érvényes
    save(f"{folder}/kep.jpg", fit(full, 2400))
    h, w = full.shape[:2]
    s = int(min(h, w) * 0.62)
    mid = full[(h - s) // 2:(h + s) // 2, (w - s) // 2:(w + s) // 2]
    save(f"{folder}/kicsi.jpg", fit(mid, 320))
