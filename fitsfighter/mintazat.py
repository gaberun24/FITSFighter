"""Az érzékelő állandó mintázata, a fényképekből magukból kimérve.

A Seestar a saját sötétképét vonja le, és annak a zaja minden képen ugyanott marad. Mivel az ég lassan elcsúszik
az érzékelő fölött, ebből a stackben színes foltok lesznek. Sok kép csillagok és ködök nélküli átlaga megmutatja
a mintázatot, és az illesztés előtt levonható. Csak azonos távcső, záridő és időszak képeire érvényes."""
import cv2
import numpy as np

from . import retegek, stack

NEED, MOST = 200, 400  # ennyi kép kell legalább, és ennyiből mér legfeljebb
LARGE = 28  # ennél (fél felbontású pixelben) lassabb változás nem mintázat, hanem égi háttér vagy halvány köd


def _smooth_mask(x, ok, s):
    """Simítás a hiányzó pixelek nélkül."""
    w = cv2.GaussianBlur(ok, (0, 0), s)
    return cv2.GaussianBlur(x * ok, (0, 0), s) / np.maximum(w, 0.05)


def residual(cfa, bayer, plane=None):
    """(eltérés a sík háttértől, használható pixelek). A csillagok és a fényes ködök kiesnek."""
    d = cfa.astype(np.float32)
    h, w = d.shape
    plane = stack.background_plane(cfa, bayer) if plane is None else plane
    e = d - stack._mosaic(np.broadcast_to(stack._ramp(plane, h, w), (h, w, len(plane))), stack._color_index(bayer))
    ok = np.ones(e.shape, bool)
    for s in (2.5, 8):
        g = cv2.GaussianBlur(e, (0, 0), s)
        c = g[::5, ::5]
        k = int(5 * s) | 1
        ok &= cv2.dilate((g > 4 * 1.4826 * np.median(np.abs(c - np.median(c)))).astype(np.uint8), np.ones((k, k), np.uint8)) == 0
    ok &= np.abs(e) < 5 * 1.4826 * float(np.median(np.abs(e[::5, ::5])))
    return e, ok


def objects(img, cover, scale=1):
    """A mesterképen felismert galaxisok és ködök helye (1 = tárgy), a mesterkép rácsán, legfeljebb 1100 pixelesen."""
    k = min(1.0, 1100 / max(img.shape[:2]))
    size = (max(1, round(img.shape[1] * k)), max(1, round(img.shape[0] * k)))
    small = cv2.resize(img, size, interpolation=cv2.INTER_AREA)
    empty = cv2.resize(cover, size, interpolation=cv2.INTER_AREA) < .3 * np.percentile(cover, 95)
    ok = ~empty
    if ok.mean() < .1:
        return np.ones(small.shape[:2], np.uint8)
    small = small - np.median(small[ok], 0)
    noise = float(np.mean(1.4826 * np.median(np.abs(small[ok]), 0))) + 1e-9
    small[empty] = 0
    fwhm = max(1.5, 3.2 * scale * k)
    base = retegek.split(small.astype(np.float32), dict(zaj=noise, top=float(small.max()), fwhm=fwhm))[0]
    found = retegek.objects(base, empty, noise) > .02
    return cv2.dilate(found.astype(np.uint8), np.ones((15, 15), np.uint8))


def in_frame(mask, box, H, shape):
    """A tárgyak helye egy nyers képen. box: a maszk helye a közös rácson (x0, y0, szélesség, magasság)."""
    x0, y0, w, h = box
    M = np.array([[w / mask.shape[1], 0, x0], [0, h / mask.shape[0], y0], [0, 0, 1]], np.float64)
    T = np.linalg.inv(np.asarray(H, np.float64)) @ M
    return cv2.warpPerspective(mask, T, (shape[1], shape[0]), flags=cv2.INTER_NEAREST, borderValue=0) > 0


class Pattern:
    """Két félben gyűjti az átlagot: a kettő egyezése megmutatja, mennyi belőle a valódi mintázat."""

    def __init__(self):
        self.s, self.n, self.count = [None, None], [None, None], 0

    def add(self, e, ok):
        k = self.count % 2
        if self.s[k] is None:
            self.s[k], self.n[k] = np.zeros(e.shape, np.float32), np.zeros(e.shape, np.float32)
        self.s[k] += np.where(ok, e, 0)
        self.n[k] += ok
        self.count += 1

    def result(self):
        """(levonandó mintázat, megbízhatóság 0..1). Megbízhatatlan mintázat helyett None."""
        if self.count < NEED // 5 or self.s[1] is None:
            return None, 0.0
        good = np.minimum(*self.n) > .25 * np.maximum(*self.n).max()
        half = []
        for s, n in zip(self.s, self.n):
            out = np.zeros_like(s)
            for y in (0, 1):
                for x in (0, 1):
                    g = good[y::2, x::2].astype(np.float32)
                    v = np.where(good[y::2, x::2], s[y::2, x::2] / np.maximum(n[y::2, x::2], 1), 0)
                    out[y::2, x::2] = (v - _smooth_mask(v, g, LARGE)) * g
            half.append(out)
        a, b = (v[good][::7] for v in half)
        r = float(np.corrcoef(a, b)[0, 1]) if len(a) > 1000 else 0.0
        if not r > .3:
            return None, max(r, 0.0) if r == r else 0.0
        trust = 2 * r / (1 + r)
        return ((half[0] + half[1]) * np.float32(.5 * trust)).astype(np.float32), trust


def strength(e, ok, pattern):
    """Mennyire van benne a mintázat egy képcsoport átlagos eltérésében: 1 = pontosan, 0 = egyáltalán nem."""
    m = ok & (pattern != 0)
    if m.sum() < 1000:
        return 0.0
    p = pattern[m]
    return float((e[m] * p).sum() / (p * p).sum())
