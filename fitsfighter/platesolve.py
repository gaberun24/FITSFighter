"""Saját plate solver: a képen lévő csillagokból megmondja, pontosan hova néz a kép.

A Seestar fejléce hozzávetőleges irányt és pixelméretet ad, ezért nem kell az egész égen keresni:
a katalógus környékbeli csillagait a kép síkjára vetíti, és ugyanazzal a csillagpáros
szavazással illeszti, amelyik a képeket is egymáshoz igazítja."""
import numpy as np

from . import align
from .katalogus import project, unproject


def _fit(pix, sky):
    """Lineáris illesztés: pixel -> érintősík (fok)."""
    A = np.c_[np.ones(len(pix)), pix]
    return np.linalg.lstsq(A, sky, rcond=None)[0]


def _match(stars, plane, H, radius):
    """Kölcsönösen legközelebbi párok a katalógus és a kép csillagai között."""
    return align.nearest(plane, align.apply(H, stars), radius)


def _refine(stars, plane, H):
    for r in (9.0, 5.0, 3.0, 2.0):
        i, j = _match(stars, plane, H, r)
        if len(i) < 6:
            return None
        coef = _fit(stars[j, :2], plane[i, :2])
        H = np.eye(3)
        H[:2, 2], H[:2, 0], H[:2, 1] = coef[0], coef[1], coef[2]
    i, j = _match(stars, plane, H, 2.0)
    s = np.linalg.svd(H[:2, :2], compute_uv=False)
    if len(i) < 6 or not (0.985 < s.min() and s.max() < 1.015):
        return None
    return H, i, j


def solve(stars, ra, dec, scale, catalog, year=2025.0, slack=0.7, guess=None, wide=False):
    """stars: [x, y, fluxus] a kép saját rácsán; scale: ívmásodperc/pixel, 2-3% pontossággal.
    wide: kézzel megadott fókuszhoz, 12%-os eltérésig keres, és a képméretnek megfelelően messzebb is.
    Visszaad: dict(crval, crpix (0-tól számolt), cd (fok/pixel), rms (ívmp), db) vagy None."""
    stars = np.asarray(stars, np.float64)
    if len(stars) < 8:
        return None
    stars = stars[np.argsort(-stars[:, 2])]
    lo, hi = stars[:, :2].min(0), stars[:, :2].max(0)
    mid = (lo + hi) / 2
    half = float(np.hypot(*(hi - lo))) / 2 * scale / 3600
    if wide:
        slack = max(slack, half)
    if guess:
        ra, dec = [float(v) for v in to_sky(guess, *mid)]
        slack = 0.05
    cat = catalog.cone(ra, dec, half + slack, year)
    if len(cat) < 6:
        return None
    cat = cat[:1500]
    px, py, _ = project(cat[:, 0], cat[:, 1], ra, dec)
    centered = stars.copy()
    centered[:, :2] -= mid
    area = np.prod(hi - lo)
    expect = max(8, 0.3 * len(cat) * min(1.0, area * (scale / 3600) ** 2 / (np.pi * (half + slack) ** 2)))
    best = None
    steps = [0.0] + [s * k * 0.0025 for k in range(1, 13) for s in (1, -1)]
    if wide:
        steps += [s * k * 0.005 for k in range(6, 25) for s in (1, -1)]
    for mirror in (-1, 1):  # -1: a megszokott égi kép, 1: tükrözött
        for step in steps:
            q = 3600 / (scale * (1 + step))
            plane = np.c_[mirror * px * q, -py * q]
            for H in align.vote(plane, centered)[:4]:
                got = _refine(centered, plane, H)
                if got and (best is None or len(got[1]) > len(best[1])):
                    best = got
            if best and len(best[1]) >= max(12, 1.6 * expect):
                break
        if best and len(best[1]) >= max(12, 1.6 * expect):
            break
    if best is None or len(best[1]) < expect:
        return None
    _, i, j = best
    return _wcs(stars[j, :2], cat[i], mid)


def _wcs(pix, cat, mid):
    ra, dec = float(cat[:, 0].mean()), float(cat[:, 1].mean())
    ok = np.ones(len(pix), bool)
    if np.ptp(cat[:, 0]) > 180:
        ra = float(np.mod(np.mean(np.where(cat[:, 0] > 180, cat[:, 0] - 360, cat[:, 0])), 360))
    for _ in range(6):  # az érintőpont a kép közepére vándorol
        x, y, _ = project(cat[:, 0], cat[:, 1], ra, dec)
        coef = _fit(pix[ok] - mid, np.c_[x, y][ok])
        res = np.hypot(*(np.c_[np.ones(len(pix)), pix - mid] @ coef - np.c_[x, y]).T) * 3600
        limit = max(1.0, 3 * 1.2 * float(np.median(res[ok])))
        ok = res < limit
        ra, dec = (float(v) for v in unproject(coef[0, 0], coef[0, 1], ra, dec))
        if ok.sum() < 6:
            return None
    x, y, _ = project(cat[:, 0], cat[:, 1], ra, dec)
    coef = _fit(pix[ok] - mid, np.c_[x, y][ok])
    ra, dec = (float(v) for v in unproject(coef[0, 0], coef[0, 1], ra, dec))
    return dict(crval=[ra, dec], crpix=[float(mid[0]), float(mid[1])], cd=coef[1:].T.tolist(),
                rms=float(np.sqrt(np.mean(res[ok] ** 2))), db=int(ok.sum()))


def to_sky(w, x, y):
    cd, p = np.array(w["cd"]), w["crpix"]
    d = np.stack([np.asarray(x, float) - p[0], np.asarray(y, float) - p[1]])
    e, n = np.tensordot(cd, d, 1)
    return unproject(e, n, *w["crval"])


def to_pixel(w, ra, dec):
    x, y, ok = project(ra, dec, *w["crval"])
    v = np.tensordot(np.linalg.inv(np.array(w["cd"])), np.stack([x, y]), 1)
    return v[0] + w["crpix"][0], v[1] + w["crpix"][1], ok


def shift(w, x0, y0, zoom=1):
    """Ugyanaz a koordináta-rendszer egy kivágott és nagyított képre. x0, y0: a kivágás sarka a nagyított rácson."""
    return dict(w, crpix=[(w["crpix"][0] + .5) * zoom - .5 - x0, (w["crpix"][1] + .5) * zoom - .5 - y0], cd=(np.array(w["cd"]) / zoom).tolist())


def pixel_scale(w):
    return float(np.sqrt(abs(np.linalg.det(np.array(w["cd"])))) * 3600)


def cards(w):
    """Szabványos FITS-koordináták; a FITS 1-től számolja a pixeleket."""
    cd = w["cd"]
    return [("CTYPE1", "RA---TAN"), ("CTYPE2", "DEC--TAN"), ("CUNIT1", "deg"), ("CUNIT2", "deg"), ("RADESYS", "ICRS"),
            ("CRVAL1", w["crval"][0]), ("CRVAL2", w["crval"][1]), ("CRPIX1", w["crpix"][0] + 1), ("CRPIX2", w["crpix"][1] + 1),
            ("CD1_1", cd[0][0]), ("CD1_2", cd[0][1]), ("CD2_1", cd[1][0]), ("CD2_2", cd[1][1])]
