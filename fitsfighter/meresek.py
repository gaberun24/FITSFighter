"""Mérések a részstackekből: két független félstack a valódi zajhoz, zajgörbe és határfényrend az összegyűlt fény
szerint, és videó arról, hogyan bukkan elő a kép a zajból."""
import json
import os

import cv2
import numpy as np

from . import fajlok, platesolve, retegek, stack, szerkeszto as z

POINTS, SAMPLE, VERSION = 700, 1800, 3
_rob = lambda a: 1.4826 * float(np.median(np.abs(a - np.median(a))))


def _disc(r):
    n = int(np.ceil(2.6 * r))
    d = np.hypot(*np.mgrid[-n:n + 1, -n:n + 1])
    return n, d <= r, (d > 1.6 * r) & (d <= 2.6 * r)


def aperture(img, xy, r):
    """Fényesség egy r sugarú körben, a környező gyűrű háttere nélkül."""
    n, inner, ring = _disc(r)
    area, out = int(inner.sum()), np.full(len(xy), np.nan)
    for i, (x, y) in enumerate(np.round(xy).astype(int)):
        c = img[y - n:y + n + 1, x - n:x + n + 1]
        if c.shape == inner.shape:
            out[i] = c[inner].sum() - area * np.median(c[ring])
    return out


def places(img, cover, fwhm, seed=1):
    """Üres helyek a zaj méréséhez: csillagtól, galaxistól, ködtől és a kép szélétől távol. A kép zöld csatornáján."""
    g = np.random.default_rng(seed)
    h, w = img.shape[:2]
    k = max(1, round(max(h, w) / 1100))
    small = cv2.resize(img, (w // k, h // k), interpolation=cv2.INTER_AREA)
    ok = cv2.resize(cover, (w // k, h // k), interpolation=cv2.INTER_AREA) > .8 * np.median(cover[cover > 0])
    s = small[:, :, 1] - np.median(small[ok][:, 1])
    noise = _rob(s[ok]) + 1e-9
    base = np.repeat(np.where(ok, s, 0)[:, :, None], 3, 2).astype(np.float32)
    f = max(1.5, fwhm / k)
    meta = dict(zaj=noise, top=float(base.max()) + 1e-6, fwhm=f)
    clean, mask = retegek.split(base, meta)
    busy = (retegek.objects(clean, ~ok, noise) > .1) | (mask > 0) | ~ok
    edge = int(np.ceil(4 * fwhm / k)) + 1
    for room in (3, 2, 1.2, 0):  # sűrű csillagmezőben kisebb távolság is jó
        n = int(np.ceil(room * fwhm / k)) | 1
        free = cv2.dilate(busy.astype(np.uint8), np.ones((n, n), np.uint8)) == 0
        free[:edge] = free[-edge:] = False
        free[:, :edge] = free[:, -edge:] = False
        ys, xs = np.nonzero(free)
        if len(ys) >= 400:
            break
    if len(ys) < 120:
        return None
    pick = g.choice(len(ys), min(POINTS, len(ys)), replace=False)
    return (np.stack([xs[pick], ys[pick]], 1) + .5) * k


def zero_point(img, wcs, cat, r):
    """Hány magnitúdós az a csillag, amelynek a mért fénye 1. A katalógus nem túl fényes csillagaiból."""
    h, w = img.shape
    x, y, ok = platesolve.to_pixel(wcs, cat[:, 0], cat[:, 1])
    ok &= (cat[:, 2] > 8.5) & (cat[:, 2] < 12.2) & (x > 4 * r) & (y > 4 * r) & (x < w - 4 * r) & (y < h - 4 * r)
    f = aperture(img, np.stack([x[ok], y[ok]], 1), r)
    good = np.isfinite(f) & (f > 0)
    if good.sum() < 8:
        return None
    v = cat[ok, 2][good] + 2.5 * np.log10(f[good])
    for _ in range(4):
        v = v[np.abs(v - np.median(v)) < max(.1, 2.5 * _rob(v))]
    return (float(np.median(v)), len(v)) if len(v) >= 6 else None


def _look(img, meta):
    st = z.stretch(img, meta)
    return z.tone(st, dict(z.DEFAULT, fekete=.11, feher=.97, valodi=.8, telit=1.3, kiemel=.2))


def film(path, frames, name, fps=24):
    """Áttűnő videó: [(kép 0..1, másodperc fény)]. WebM, a böngészők és a legtöbb oldal lejátssza."""
    h, w = (n // 2 * 2 for n in frames[0][0].shape[:2])
    tmp = path[:-5] + ".tmp.webm"
    out = cv2.VideoWriter(tmp, cv2.VideoWriter_fourcc(*"VP80"), fps, (w, h))
    if not out.isOpened():
        return False
    font, size = cv2.FontFace("sans"), max(14, w // 22)

    def put(img, sec):
        a = (np.clip(img[:h, :w, ::-1], 0, 1) * 255 + .5).astype(np.uint8).copy()
        t = f"{sec / 60:.0f} perc" if sec < 3600 else f"{sec / 3600:.1f} óra".replace(".", ",")
        for d, c in ((1, (0, 0, 0)), (0, (255, 255, 255))):
            cv2.putText(a, f"{name}   {t}", (w // 28 + d, h - w // 24 + d), c, font, size)
        out.write(a)

    hold, fade = int(.55 * fps), int(.5 * fps)
    for i, (img, sec) in enumerate(frames):
        for _ in range(hold if i + 1 < len(frames) else int(2.5 * fps)):
            put(img, sec)
        if i + 1 < len(frames):
            nxt, end = frames[i + 1]
            for j in range(1, fade):
                t = j / fade
                put(img * (1 - t) + nxt * t, sec + (end - sec) * t)
    out.release()
    fajlok.replace(tmp, path)
    return True


def analyse(folder, parts, name, final, cover, origin, gain, fwhm, wcs=None, cat=None, tick=None):
    """parts: [(részstack fájlja, másodperc fény)] időrendben; final, cover: a kész, kivágott mesterkép és a fedése;
    origin: a kivágás bal felső sarka a közös rácson. Az eredmény a projekt előnézetei mellé kerül."""
    tick = tick or (lambda *_: None)
    h, w = final.shape[:2]
    x0, y0 = origin
    r = 1.1 * fwhm
    spots = places(final, cover, fwhm)
    zp = zero_point(final[:, :, 1], wcs, cat, r) if wcs and cat is not None and len(cat) else None
    S, W = np.zeros((h, w, 3), np.float32), np.zeros((h, w, 3), np.float32)
    total = sum(s for _, s in parts)
    half, sec, curve, frames = None, 0.0, [], []
    k = min(1.0, 1080 / max(h, w))
    size = (round(w * k), round(h * k))
    for i, (path, s) in enumerate(parts):
        tick("mérések", i, len(parts))
        p = stack.load_part(path)
        a, b = max(0, p["x0"] - x0), max(0, p["y0"] - y0)
        c, d = min(w, p["x0"] + p["S"].shape[1] - x0), min(h, p["y0"] + p["S"].shape[0] - y0)
        if c > a and d > b:
            cut = np.s_[b + y0 - p["y0"]:d + y0 - p["y0"], a + x0 - p["x0"]:c + x0 - p["x0"]]
            S[b:d, a:c] += p["S"][cut]
            W[b:d, a:c] += np.maximum(p["W"][cut], 0)
        del p
        sec += s
        if half is None and i + 1 < len(parts) and sec >= .5 * total - 1e-6:
            half = S.copy(), W.copy()
        top = float(np.percentile(W[::4, ::4, 1], 95)) or 1.0
        if spots is not None:  # ugyanazokon az üres helyeken, csillag méretű körökben, hogy az összefüggő zaj is számítson
            v = aperture(np.where(W[:, :, 1] > .05 * top, S[:, :, 1] / np.maximum(W[:, :, 1], 1e-9), 0).astype(np.float32), spots, r)
            curve.append((sec, _rob(v[np.isfinite(v)])))
        light, share = (cv2.resize(q, size, interpolation=cv2.INTER_AREA) for q in (S, W))
        frames.append(((light / np.maximum(share, .02 * top)).astype(np.float32), sec))
    out = dict(verzio=VERSION, gorbe=[], hatar=None, csillag=0)
    for t, n in curve:
        out["gorbe"].append(dict(mp=t, zaj=n / max(curve[-1][1], 1e-12), **({"hatar": round(zp[0] - 2.5 * float(np.log10(5 * n)), 2)} if zp and n > 0 else {})))
    if zp and curve:
        out["hatar"], out["csillag"], out["nulla"] = out["gorbe"][-1].get("hatar"), zp[1], zp[0]

    # a zaj két független félstack különbségéből, a szerkesztő léptékében; a köd és a galaxis kiesik belőle
    if half is not None:
        A, Wa = half
        B, Wb = S - A, W - Wa
        ok = (Wa > .02 * W) & (Wb > .02 * W) & (W > 0)
        D = np.where(ok, (A / np.maximum(Wa, 1e-9) - B / np.maximum(Wb, 1e-9)) * np.sqrt(np.maximum(Wa * Wb, 0)) / np.maximum(W, 1e-9), 0) * np.float32(gain)
        del A, B, Wa, Wb, half
        a, b = max(0, h // 2 - SAMPLE // 2), max(0, w // 2 - SAMPLE // 2)
        D = D[a:a + SAMPLE, b:b + SAMPLE].astype(np.float32)
        D -= cv2.resize(cv2.GaussianBlur(cv2.resize(D, None, fx=1 / 16, fy=1 / 16, interpolation=cv2.INTER_AREA), (0, 0), 3), D.shape[1::-1], interpolation=cv2.INTER_LINEAR)
        unit = max(_rob(D[::5, ::5].ravel()) / 400, 1e-12)
        np.save(os.path.join(folder, "zajminta.tmp.npy"), np.clip(D / unit, -32000, 32000).astype(np.int16))
        fajlok.replace(os.path.join(folder, "zajminta.tmp.npy"), os.path.join(folder, "zajminta.npy"))
        out["egyseg"] = unit
    s = min(1.0, 550 / max(h, w))
    np.save(os.path.join(folder, "fedes.tmp.npy"), cv2.resize(cover, (max(2, round(w * s)), max(2, round(h * s))), interpolation=cv2.INTER_AREA).astype(np.float16))
    fajlok.replace(os.path.join(folder, "fedes.tmp.npy"), os.path.join(folder, "fedes.npy"))

    # videó: minden lépés ugyanazzal a nyújtással, így látszik, ahogy a zaj eltűnik
    if len(frames) >= 3:
        tick("videó készítése", 0, 0)
        last = frames[-1][0]
        med = np.median(last[::3, ::3], (0, 1))
        dev = float(np.mean([_rob((last[::3, ::3, c] - med[c]).ravel()) * gain[c] for c in range(3)]))
        meta = dict(zaj=dev * 1.5, top=max(float(np.percentile((last - med) * np.float32(gain), 99.98)), 30 * dev))
        ready = [(_look(((f - np.median(f[::3, ::3], (0, 1))) * np.float32(gain)).astype(np.float32), meta), t) for f, t in frames]
        out["film"] = film(os.path.join(folder, "epul.webm"), ready, name)
    tmp = os.path.join(folder, "meresek.json.tmp")
    with open(tmp, "w") as f:
        json.dump(out, f)
    fajlok.replace(tmp, os.path.join(folder, "meresek.json"))
    return out
