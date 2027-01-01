"""A nagyító-élesítő háló a saját galaxisképeken, az SDSS éles képéhez mérve. python meres_eg.py projektmappák modellmappa kimenet projekt [projekt...]
A mércét a háló sosem látta. Rétegenként: egyezés (1 = a rajzolat teljesen valódi) és erő (1 = ugyanolyan erős, mint az SDSS-en)."""
import json
import os
import sys
import urllib.parse
import urllib.request

import cv2
import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from fitsfighter import fitsio, halo, platesolve, retegek, szerkeszto as z  # noqa: E402

STEP, SIDE, GOAL = 1.19, 900, 3.0
W, G = retegek.WEIGHTS, lambda a, s: cv2.GaussianBlur(a.astype(np.float32), (0, 0), s)


def survey(band, ra, dec, path):
    if not os.path.exists(path):
        q = urllib.parse.urlencode(dict(hips="CDS/P/SDSS9/" + band, ra=round(ra, 5), dec=round(dec, 5), fov=SIDE * STEP / 3600, width=SIDE, height=SIDE, projection="TAN", format="fits"))
        with urllib.request.urlopen("https://alasky.cds.unistra.fr/hips-image-services/hips2fits?" + q, timeout=90) as r, open(path, "wb") as f:
            f.write(r.read(20_000_000))
    return np.nan_to_num(np.squeeze(fitsio.read(path)[1])).astype(np.float32)


def scene(folder, name, center, more=None):
    """(saját lineáris kép a kétszeres rácson, meta, SDSS fényesség a mi egységünkben, maradék elcsúszás). more(kép, meta): további képek az
    eredeti rácson, például a hálók kimenete; ezek ugyanúgy illesztve egy ötödik elemben jönnek vissza."""
    code, meta = z.load_linear(os.path.join(folder, name))
    meta = {k: meta[k] for k in ("lo", "top", "zaj", "fwhm")}
    eg = json.load(open(os.path.join(folder, name, "eg.json")))
    img, empty = z.decode(np.asarray(code), meta)
    c = z.background(img, empty, meta)
    if c is not None:
        z.flatten(img, c, 0, img.shape[0])
    ra, dec = center
    y, x = np.mgrid[0:SIDE, 0:SIDE].astype(np.float32)
    own = dict(crval=[ra, dec], crpix=[(SIDE - 1) / 2] * 2, cd=[[-STEP / 3600, 0], [0, STEP / 3600]])
    a, b = platesolve.to_sky(own, x.ravel(), y.ravel())
    u, v, _ = platesolve.to_pixel(eg, a, b)
    u, v = (q.reshape(SIDE, SIDE).astype(np.float32) for q in (u, v))
    g, r = (survey(q, ra, dec, os.path.join(folder, name, f"sdss_{q}.fits")) for q in "gr")
    s = np.sqrt(GOAL ** 2 - 1.1 ** 2) / 2.3548
    ref = G(g, s) + G(r, s)
    take = lambda u, v, q=img: cv2.remap(q, u, v, cv2.INTER_CUBIC, borderMode=cv2.BORDER_REFLECT)
    extra = more(img, meta) if more else None
    pic = take(u, v)
    blur = np.sqrt(max((meta["fwhm"] * platesolve.pixel_scale(eg) / STEP) ** 2 - GOAL ** 2, 1)) / 2.3548
    f = lambda q: np.arcsinh((q - np.median(q)) / (3 * z_mad(q)))
    win, X, Y = cv2.createHanningWindow((SIDE, SIDE), cv2.CV_64F), *np.meshgrid(np.arange(SIDE, dtype=np.float32), np.arange(SIDE, dtype=np.float32))
    fixed = f(G(ref, blur)).astype(np.float32)
    # a koordináták maradék eltérése: előbb eltolás, majd kis forgatás és nagyítás
    (dx, dy), _ = cv2.phaseCorrelate(fixed.astype(np.float64), f(G(pic @ W, .8)).astype(np.float64), win)
    M = np.float32([[1, 0, dx], [0, 1, dy]])
    _, M = cv2.findTransformECC(fixed, f(G(pic @ W, .8)).astype(np.float32), M, cv2.MOTION_AFFINE, (cv2.TERM_CRITERIA_EPS | cv2.TERM_CRITERIA_COUNT, 60, 1e-6), None, 5)
    u, v = (cv2.remap(q, M[0, 0] * X + M[0, 1] * Y + M[0, 2], M[1, 0] * X + M[1, 1] * Y + M[1, 2], cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE) for q in (u, v))
    pic = take(u, v)
    (dx, dy), _ = cv2.phaseCorrelate(fixed.astype(np.float64), f(G(pic @ W, .8)).astype(np.float64), win)
    A, B = G(pic @ W, 8), G(ref, np.hypot(blur, 8))
    ok = A > np.percentile(A, 60)
    k = np.polyfit(B[ok], A[ok], 1)
    scale = meta["fwhm"] * platesolve.pixel_scale(eg) / STEP
    out = pic, dict(meta, fwhm=scale), (ref * k[0] + k[1]).astype(np.float32), (dx, dy)
    return (*out, {n: take(u, v, q) for n, q in extra.items()}) if more else out


def z_mad(q):
    return 1.4826 * np.median(np.abs(q - np.median(q))) + 1e-9


if __name__ == "__main__":
    folder, models, out = sys.argv[1:4]
    halo.FOLDER = models
    CENTERS = {"m-101-ircut": (210.80, 54.349), "m-51-ircut": (202.47, 47.21), "ngc-2903-ircut": (143.042, 21.501), "m-81-ircut": (148.888, 69.065)}
    for name in sys.argv[4:]:
        pic, meta, ref, shift = scene(folder, name, CENTERS[name])
        st, truth = z.stretch(pic, meta), z.stretch(np.repeat(ref[:, :, None], 3, 2), meta)[:, :, 0]
        y = st @ W
        ways = {"sima nagyítás": y, "hagyományos élesítés": z.stretch(z.sharpen(pic, meta), meta) @ W}
        if halo.available("nagyit"):
            net = halo.run("nagyit", np.repeat(y[:, :, None], 1, 2))[:, :, 0]
            ways["új háló"] = net
            ways["a szerkesztőben"] = z.net_sharp(st, meta) @ W
        smooth = G(truth, 10)
        gal = smooth > np.median(smooth) + .05
        star = cv2.dilate((retegek.star_mask(y.shape, retegek.find_stars(pic @ W, meta["zaj"] * .62, meta["fwhm"], meta["top"])) > 0).astype(np.uint8), np.ones((5, 5), np.uint8)) > 0
        band = lambda a, p: (a if p[0] == 0 else G(a, p[0])) - G(a, p[1])
        print(f"{name}: csillagméret {meta['fwhm']:.1f} képpont, utolsó igazítás {shift[0]:+.2f} {shift[1]:+.2f}, galaxis {100 * gal.mean():.0f}%")
        for label, sel in (("galaxis", gal & ~star), ("csillagok", star)):
            for n, o in ways.items():
                row = []
                for p in ((.6, 1.5), (1.5, 3), (3, 6)):
                    a, b = band(o, p)[sel], band(truth, p)[sel]
                    row.append(f"{np.corrcoef(a, b)[0, 1]:.2f}/{a.std() / b.std():.2f}")
                print(f"   {label:9s} {n:22s} egyezés/erő finomtól a durváig: {'  '.join(row)}   teljes hiba {1000 * np.sqrt(((G(o, .6) - G(truth, .6))[sel] ** 2).mean()):.1f}")
        cy, cx = np.unravel_index(np.where(gal & ~star, G(truth, 25), 0).argmax(), y.shape)
        cy, cx = min(max(cy, 230), SIDE - 230), min(max(cx, 230), SIDE - 230)
        keys = ["sima nagyítás", "hagyományos élesítés"] + [k for k in ("új háló", "a szerkesztőben") if k in ways][-1:]
        cv2.imwrite(os.path.join(out, f"eg_{name}.jpg"), (np.hstack([q[cy - 230:cy + 230, cx - 230:cx + 230] for q in [ways[k] for k in keys] + [truth]]).clip(0, 1) * 255).astype(np.uint8), [1, 93])
