"""Háttér egy égboltfelméréshez mérve. Az NSNS (Northern Sky Narrowband Survey, Stefan Ziegenbalg) egyenletes, mély
képei megmutatják, melyik halvány derengés valódi: csak az vonódik le a háttérből, ami a felmérésen nem látszik.
A képet a CDS hips2fits szolgáltatása adja, a program csak az égi koordinátát és a látómezőt küldi el.
Az adat nem kereskedelmi célra használható; forrás: simg.de/nebulae3."""
import json
import os
import urllib.parse
import urllib.request

import cv2
import numpy as np

from . import fajlok, fitsio, platesolve

URL = "https://alasky.cds.unistra.fr/hips-image-services/hips2fits?"
MAPS = {"fenyes": ("vc",), "ketsavos": ("halpha", "oiii")}
SIDE, VERSION = 700, 1


def _get(name, ra, dec, fov, tmp):
    q = urllib.parse.urlencode(dict(hips="simg.de/P/NSNS/DR0_2/" + name, ra=round(ra, 4), dec=round(dec, 4), fov=round(fov, 3), width=SIDE, height=SIDE, projection="TAN", format="fits"))
    with urllib.request.urlopen(URL + q, timeout=60) as r:
        data = r.read(20_000_000)
    with open(tmp, "wb") as f:
        f.write(data)
    try:
        _, img = fitsio.read(tmp)
    finally:
        fajlok.remove(tmp)
    return np.squeeze(img).astype(np.float32)


def onto(img, ra, dec, fov, wcs, size):
    """A felmérés képe a projekt kivágására vetítve; size: (szélesség, magasság), legfeljebb 550 pixelesen."""
    w, h = size
    k = min(1.0, 550 / max(w, h))
    W, H = max(2, round(w * k)), max(2, round(h * k))
    x, y = np.meshgrid((np.arange(W) + .5) / k - .5, (np.arange(H) + .5) / k - .5)
    a, b = platesolve.to_sky(wcs, x.ravel(), y.ravel())
    step = fov / SIDE
    own = dict(crval=[ra, dec], crpix=[(SIDE - 1) / 2, (SIDE - 1) / 2], cd=[[-step, 0], [0, step]])
    u, v, _ = platesolve.to_pixel(own, a, b)
    shape = (H, W)
    bad = cv2.remap((~np.isfinite(img)).astype(np.float32), u.reshape(shape).astype(np.float32), v.reshape(shape).astype(np.float32), cv2.INTER_LINEAR, borderValue=1)
    out = cv2.remap(np.nan_to_num(img), u.reshape(shape).astype(np.float32), v.reshape(shape).astype(np.float32), cv2.INTER_LINEAR)
    out[bad > .01] = np.nan
    return out


def fetch(folder, wcs, size, two_band):
    """Letölti és eltárolja a projekthez a felmérés képét. Hamis, ha a felmérés nem fedi ezt a helyet."""
    ra, dec = (float(q) for q in platesolve.to_sky(wcs, size[0] / 2, size[1] / 2))
    fov = min(12.0, 1.15 * np.hypot(*size) * platesolve.pixel_scale(wcs) / 3600)
    maps = [onto(_get(n, ra, dec, fov, os.path.join(folder, "felmeres.tmp.fits")), ra, dec, fov, wcs, size) for n in MAPS["ketsavos" if two_band else "fenyes"]]
    ok = all(np.isfinite(m).mean() > .8 for m in maps)
    tmp = os.path.join(folder, "felmeres.tmp.npy")
    np.save(tmp, np.stack(maps, 2) if ok else np.zeros((2, 2, 0), np.float32))
    fajlok.replace(tmp, os.path.join(folder, "felmeres.npy"))
    with open(os.path.join(folder, "felmeres.json"), "w") as f:
        json.dump(dict(verzio=VERSION, van=bool(ok), kozep=[ra, dec], meret=list(size)), f)
    return bool(ok)


def state(folder):
    try:
        with open(os.path.join(folder, "felmeres.json")) as f:
            q = json.load(f)
        return q if q["verzio"] == VERSION else None
    except (OSError, ValueError, KeyError):
        return None


def surface(grid, good, basis, refs):
    """A rácspontok fénye = sima felület + b × felmérés. Együtt illeszti a kettőt, csatornánként, a kilógó pontok nélkül.
    grid: (n, 3), basis: (n, tagok), refs: (n, képek). Visszaad: a felület együtthatói (3, tagok) és b (3, képek)."""
    scale = np.maximum(np.nanpercentile(np.abs(refs), 90, axis=0), 1e-9)
    R = np.nan_to_num(refs / scale)
    seen = good & np.isfinite(refs).all(1)
    # a legfényesebb helyeken a két kép élessége és telítettsége eltér, ezért ott nem arányosak
    seen &= (R <= np.nanpercentile(R[seen], 97, axis=0)).all(1)
    coef, part = [], []
    for c in range(grid.shape[1]):
        ok, use = seen.copy(), list(range(R.shape[1]))
        for _ in range(3):  # a negatív arány értelmetlen: az a kép ennél a színnél kimarad
            A = np.c_[basis, R[:, use]]
            ok = seen.copy()
            for _ in range(12):
                if ok.sum() < 3 * A.shape[1]:
                    return None
                k, *_ = np.linalg.lstsq(A[ok], grid[ok, c], rcond=None)
                res = grid[:, c] - A @ k
                s = 1.4826 * np.median(np.abs(res[ok] - np.median(res[ok]))) + 1e-9
                new = seen & (np.abs(res) < 3 * s)
                if (new == ok).all():
                    break
                ok = new
            b = k[basis.shape[1]:]
            if (b >= 0).all() or not use:
                break
            use = [u for u, v in zip(use, b) if v > 0]
        full = np.zeros(R.shape[1])
        full[use] = b
        coef.append(k[:basis.shape[1]])
        part.append(full / scale)
    return np.float32(coef), np.float32(part)


def leftover(grid, good, basis, refs, coef, part, shape, sigma=1.6):
    """Ami a felület és a felmérésen látszó fény levonása után marad, simítva: sávok, nagy foltok. Csak azért szabad
    ilyen finoman levonni, mert a felmérés megmutatta, mi a valódi fény. A fényes tárgyak helyén a környezetből egészíti ki.
    shape: a rács (sorok, oszlopok). Visszaad: (sorok, oszlopok, 3)."""
    ny, nx = shape
    R = np.nan_to_num(refs)
    res = (grid - basis @ coef.T - R @ part.T).astype(np.float32)
    s = 1.4826 * np.median(np.abs(res[good] - np.median(res[good], 0)), 0) + 1e-9
    # a tárgyak helyén a két kép eltérő élessége és telítettsége miatt a különbség nem háttér
    light = R @ part.T
    light = (light - np.median(light[good], 0)).max(1)  # a felmérés saját alapszintje nem számít
    calm = good & np.isfinite(refs).all(1) & (np.abs(res) < 5 * s).all(1) & (light < 6 * s.max())
    ok = cv2.erode(calm.reshape(ny, nx).astype(np.uint8), np.ones((3, 3), np.uint8), borderType=cv2.BORDER_REPLICATE).astype(np.float32)
    if ok.sum() < .15 * ok.size:
        return None
    out, res = np.zeros((ny, nx, 3), np.float32), res.reshape(ny, nx, 3)
    left = np.ones((ny, nx), bool)
    for k in (1, 2, 4, 8):  # ahol a közelben nincs jó pont, ott távolabbról
        w = cv2.GaussianBlur(ok, (0, 0), sigma * k, borderType=cv2.BORDER_REFLECT_101)
        v = cv2.GaussianBlur(res * ok[:, :, None], (0, 0), sigma * k, borderType=cv2.BORDER_REFLECT_101) / np.maximum(w, 1e-6)[:, :, None]
        use = left & ((w > .25) | (k == 8))
        out[use] = v[use]
        left &= ~use
    return cv2.GaussianBlur(out, (0, 0), .8, borderType=cv2.BORDER_REFLECT_101)
