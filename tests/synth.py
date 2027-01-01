"""Mesterséges Seestar-képek ismert csillagokkal, elforgatással és hibákkal."""
import numpy as np

HEAD = dict(BAYERPAT="GRBG", INSTRUME="Seestar S50", TELESCOP="S50_teszt", FILTER="IRCUT", FOCALLEN=250, XPIXSZ=2.9)


def sky(n=260, size=(900, 700), seed=1):
    r = np.random.default_rng(seed)
    xy = r.uniform((-250, -250), (size[1] + 250, size[0] + 250), (n, 2))
    flux = 10 ** r.uniform(3.2, 5.3, n)
    color = r.uniform(0.6, 1.4, (n, 3))
    return xy, flux, color


def frame(stars, size=(900, 700), rot=0.0, shift=(0, 0), fwhm=2.6, exp=10.0, trans=1.0, bg=500.0, seed=0, trail=False, hot=0,
          zoom=1.0, gains=(1, 1, 1), pattern="GRBG", glow=0.0):
    """CFA-kép és a valódi H (kép -> égbolt). pattern="MONO": fekete-fehér érzékelő; glow: egy köd fényessége az ég közepén."""
    r = np.random.default_rng(seed + 1000)
    h, w = size
    xy, flux, color = stars
    c, s = np.cos(rot), np.sin(rot)
    R = np.array([[c, -s], [s, c]])
    mid = np.array([w / 2, h / 2])
    pos = (xy - mid - np.array(shift)) @ R + mid
    if zoom != 1:  # más pixelméretű távcső: ugyanaz az ég nagyobb vagy kisebb léptékben
        pos = (pos - mid) * zoom + mid
    H = np.eye(3)
    H[:2, :2] = R
    H[:2, 2] = mid + np.array(shift) - R @ mid
    ch = np.array([1] * 4 if pattern == "MONO" else ["RGB".index(q) for q in pattern]).reshape(2, 2)
    if pattern == "MONO":
        color = np.ones_like(color)
    yy, xx = np.mgrid[0:h, 0:w]
    cmap = ch[yy % 2, xx % 2]
    img = bg * exp / 10 * (1 + 0.1 * xx / w + 0.05 * yy / h)
    sg = fwhm / 2.3548
    for (x, y), f, col in zip(pos, flux, color):
        if not (-9 < x < w + 9 and -9 < y < h + 9):
            continue
        x0, x1, y0, y1 = max(0, int(x) - 9), min(w, int(x) + 10), max(0, int(y) - 9), min(h, int(y) + 10)
        if x0 >= x1 or y0 >= y1:
            continue
        g = np.exp(-((xx[y0:y1, x0:x1] - x) ** 2 + (yy[y0:y1, x0:x1] - y) ** 2) / (2 * sg * sg)) / (2 * np.pi * sg * sg)
        img[y0:y1, x0:x1] += f * exp / 10 * trans * g * (col * np.array(gains))[cmap[y0:y1, x0:x1]]
    if glow:
        img += glow * np.exp(-((xx - w / 2 + shift[0]) ** 2 + (yy - h / 2 + shift[1]) ** 2) / 2 / 45 ** 2)
    img = img + r.normal(0, 1, size) * np.sqrt(np.maximum(img, 1) * 0.6 + 60)
    if trail:
        x = np.arange(w)
        y = (h * 0.3 + 0.4 * x).astype(int)
        for d in (-1, 0, 1):
            ok = (y + d >= 0) & (y + d < h)
            img[y[ok] + d, x[ok]] += 4000
    for _ in range(hot):
        img[r.integers(9, h - 9), r.integers(9, w - 9)] += 20000
    return np.clip(img + 0.5, 0, 65535).astype(np.uint16), H


def save(path, cfa, **head):
    """uint16 FITS mentése úgy, ahogy a Seestar is teszi (BZERO = 32768)."""
    from fitsfighter.fitsio import _card
    cards = [("SIMPLE", True), ("BITPIX", 16), ("NAXIS", 2), ("NAXIS1", cfa.shape[1]), ("NAXIS2", cfa.shape[0]),
             ("BZERO", 32768), ("BSCALE", 1), *[(k, v) for k, v in {**HEAD, **head}.items() if v is not None]]
    raw = ("".join(_card(*c) for c in cards) + "END".ljust(80)).encode()
    raw += b" " * (-len(raw) % 2880)
    data = (cfa.astype(np.int32) - 32768).astype(">i2").tobytes()
    with open(path, "wb") as f:
        f.write(raw + data + b"\0" * (-len(data) % 2880))
