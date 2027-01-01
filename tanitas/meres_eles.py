"""Az élesítők összehasonlítása sosem látott célponton. python meres_eles.py élesítő_párok valódi_lineáris_mappa [modell]
1) mesterségesen rontott, de ismert jó mintájú képeken: melyik jut közelebb a jóhoz;
2) a valódi mély képen: csillagméret, sötét gyűrű és a háttér zaja."""
import glob
import os
import sys

import cv2
import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from fitsfighter import halo, retegek, szerkeszto as z  # noqa: E402

model = sys.argv[3] if len(sys.argv) > 3 else "eles"
W = retegek.WEIGHTS


def unstretch(st, meta):
    g = np.linspace(-2.8 * meta["zaj"], meta["top"], 60001, dtype=np.float32)
    s = z.stretch(np.repeat(g[:, None, None], 3, 2), meta)[:, 0, 0]
    return np.interp(st, s, g).astype(np.float32)


def fwhm(img, spots):
    out = []
    for x, y in spots:
        c = img[y - 9:y + 10, x - 9:x + 10]
        c = cv2.resize(c - np.median(np.r_[c[0], c[-1], c[:, 0], c[:, -1]]), None, fx=6, fy=6, interpolation=cv2.INTER_CUBIC)
        n, l = cv2.connectedComponents((c > c.max() / 2).astype(np.uint8))
        out.append(2 * np.sqrt((l == l[np.unravel_index(c.argmax(), c.shape)]).sum() / np.pi) / 6)
    return float(np.median(out))


res = {}
for f in sorted(glob.glob(sys.argv[1] + "/m-101-ircut-*.npy")):
    x, y = (np.load(f).astype(np.float32) / 65535)
    meta = dict(zaj=1.0, top=2000.0, fwhm=3.0)
    lin = unstretch(x, meta)
    base = z.stretch(lin, meta)
    ways = {"nyers": base, "hagyományos": z.stretch(z.sharpen(lin, meta), meta), "háló": halo.run(model, base)}
    sm = cv2.GaussianBlur(y @ W, (0, 0), 6)
    gal = sm > np.percentile(sm, 88)
    T = z._wavelets(y @ W, 4)[0]
    for k, s in ways.items():
        L = z._wavelets(s @ W, 4)[0]
        res.setdefault(k, []).append([float(np.mean((p - q)[gal] ** 2)) for p, q in zip(L, T)])
b = np.mean(res["nyers"], 0)
for k, v in res.items():
    r = np.mean(v, 0) / b
    print(f"ismert mintával  {k:12s} hiba rétegenként " + "  ".join(f"{q:.2f}" for q in r) + f"   összes {np.mean(v, 0).sum() / b.sum():.2f}")

code, meta = z.load_linear(sys.argv[2])
img, _ = z.decode(np.asarray(code), meta)
st = z.stretch(img, meta)
lum = st @ W
s = retegek.find_stars(img @ W, meta["zaj"] * .62, meta["fwhm"], meta["top"])
h, w = lum.shape
spots = [(int(x), int(y)) for x, y, r in s if 30 < x < w - 30 and 30 < y < h - 30 and .5 < lum[int(y), int(x)] < .9][:150]
yy, xx = np.mgrid[-14:15, -14:15]
ring = (np.hypot(xx, yy) > 5) & (np.hypot(xx, yy) < 9)
far = np.hypot(xx, yy) > 12
dark = cv2.GaussianBlur(lum, (0, 0), 6) < np.percentile(lum, 45)
for k, v in {"nyers": st, "hagyományos": z.stretch(z.sharpen(img, meta), meta), "háló": halo.run(model, st)}.items():
    q = v @ W
    dip = np.median([np.median(q[y - 14:y + 15, x - 14:x + 15][ring]) - np.median(q[y - 14:y + 15, x - 14:x + 15][far]) for x, y in spots])
    d = q - cv2.GaussianBlur(q, (0, 0), 3)
    print(f"valódi M 101     {k:12s} csillagméret {fwhm(q, spots):.2f} px   gyűrű {dip:+.4f}   háttérzaj {1.4826 * np.median(np.abs(d[dark])):.4f}")
