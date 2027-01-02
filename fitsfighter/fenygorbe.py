"""Fénygörbe: minden nyers képen megméri a csillagok fényét, és megmutatja, melyik hogyan változott.
A zöld képpontokból dolgozik, mert ez áll legközelebb a csillagászok V színéhez. Hogy mennyi fényt evett meg a levegő vagy a felhő,
azt képenként a sok mozdulatlan csillag mondja meg; így ami a görbén marad, az magáé a csillagé."""
import json
import os
import warnings

import cv2
import numpy as np

from . import align, fajlok, kisbolygo, stars, szurok

VERSION = 1
MOST = 1200            # legfeljebb ennyi csillag, a legfényesebbek
RADII = (1.15, 1.7, 2.4)  # a mérőkör sugara a csillagok méretéhez (FWHM) képest; csillagonként a legkevésbé zajos marad meg
RING = (3.2, 4.8)      # a háttér gyűrűje ugyanígy
EDGE = .03             # az érzékelő szélén ennyi kimarad
PHASE = "csillagok fénye"
SURE = 9.0             # ennyire kell kilógnia egy csillagnak, hogy változónak számítson
LEAST = 20             # ennyi kép kell egy távcsőtől
FEW = "Ehhez legalább 20 nyers kép kell ugyanazzal a távcsővel"


class Cancelled(Exception):
    pass


def key(pid):
    """Az adatbázisban ez jelzi, hogy a felhasználó mérést kért."""
    return f"fenygorbe:{pid}"


def load(folder):
    try:
        with open(os.path.join(folder, "fenygorbe.json")) as f:
            q = json.load(f)
        return q if q["verzio"] == VERSION else None
    except (OSError, ValueError, KeyError):
        return None


def save(folder, data):
    tmp = os.path.join(folder, "fenygorbe.json.tmp")
    with open(tmp, "w") as f:
        json.dump(dict(data, verzio=VERSION), f)
    fajlok.replace(tmp, os.path.join(folder, "fenygorbe.json"))


def sets(rows):
    """A képek távcsövenként és szűrőnként, a legtöbb képet adó elöl. Ami külön mérhető, az külön szinten megy."""
    out = {}
    for r in rows:
        out.setdefault((r["eszkoz"], r["szel"], r["mag"], r["szuro"]), []).append(r)
    return sorted((q for q in out.values() if len(q) >= LEAST), key=len, reverse=True)


warnings.filterwarnings("ignore", "All-NaN slice|Mean of empty", RuntimeWarning, __name__)  # ahol egy csillag nincs rajta a képeken, ott nan marad
_rob = lambda a: 1.4826 * float(np.median(np.abs(a - np.median(a))))


# ---- mérés ----

def find(img, grid, fwhm):
    """A mérendő csillagok a kész, lineáris képről: (x, y) a közös rácson (a viszonyítási nyers kép képpontjaiban), a legfényesebb elöl."""
    z = grid.zoom
    h, w = (n // z * z for n in img.shape[:2])
    green = img[:h, :w, 1]
    if z > 1:
        green = cv2.resize(green, (w // z, h // z), interpolation=cv2.INTER_AREA)
    got = stars._find(green, MOST)[0]
    got = got[got[:, 3] < 2.2 * max(fwhm, 2)]  # ködcsomó, galaxis nem csillag
    return align.apply(np.linalg.inv(grid.A), got[:, :2].astype(float))


class Meter:
    """Egy távcső képeinek mérője: ugyanaz a mérőkör minden képen."""

    def __init__(self, xy, fwhm):
        self.xy, self.fwhm = xy, fwhm
        self.n = int(np.ceil(RING[1] * fwhm)) + 1
        self.yy, self.xx = np.mgrid[-self.n:self.n + 1, -self.n:self.n + 1].astype(np.float32)

    @staticmethod
    def green(cfa, bayer):
        """A zöld képpontok; közöttük a négy szomszéd átlaga, így a körben a fény összege ugyanannyi marad."""
        a = cfa.astype(np.float32)
        if bayer == szurok.MONO:
            return a
        near = cv2.filter2D(a, -1, np.float32([[0, 1, 0], [1, 0, 1], [0, 1, 0]]) / 4, borderType=cv2.BORDER_REFLECT_101)
        for i, c in enumerate(bayer):
            if c == "G":
                near[i // 2::2, i % 2::2] = a[i // 2::2, i % 2::2]
        return near

    def measure(self, cfa, r):
        """(fény másodpercenként, a három mérőkörben; a legfényesebb képpont; hely az érzékelőn). Ami nincs rajta, az nan."""
        h, w = cfa.shape
        g = self.green(cfa, r["bayer"])  # forró képpontot itt nem javít: az a halványabb csillagok közepét is lecsípné, és háromszoros szórást adna
        xy = align.apply(np.linalg.inv(np.asarray(json.loads(r["h"]), float)), self.xy)
        at = np.round(xy).astype(int)
        edge = max(self.n, int(EDGE * min(h, w)))
        ok = (at[:, 0] >= edge) & (at[:, 1] >= edge) & (at[:, 0] < w - edge) & (at[:, 1] < h - edge)
        light, peak = np.full((len(xy), len(RADII)), np.nan, np.float32), np.full(len(xy), np.nan, np.float32)
        idx = np.nonzero(ok)[0]
        span = np.arange(-self.n, self.n + 1)
        for part in np.array_split(idx, max(1, len(idx) * self.xx.size // 400_000)):
            if not len(part):
                continue
            a, b = at[part, 0], at[part, 1]
            q = g[b[:, None, None] + span[None, :, None], a[:, None, None] + span[None, None, :]]
            d = np.hypot(self.xx - (xy[part, 0] - a)[:, None, None].astype(np.float32), self.yy - (xy[part, 1] - b)[:, None, None].astype(np.float32))
            ring = np.where((d > RING[0] * self.fwhm) & (d <= RING[1] * self.fwhm), q, np.nan).reshape(len(part), -1)
            ring = ring[:, np.hypot(self.xx, self.yy).ravel() > RING[0] * self.fwhm - 1]
            mid = np.nanmedian(ring, 1, keepdims=True)
            dev = 1.4826 * np.nanmedian(np.abs(ring - mid), 1, keepdims=True) + 1e-3
            sky = np.nanmean(np.where(np.abs(ring - mid) < 2.5 * dev, ring, np.nan), 1)  # a szomszéd csillag a gyűrűben ne számítson
            q = q - sky[:, None, None]
            for k, s in enumerate(RADII):
                light[part, k] = (q * np.clip(s * self.fwhm + .5 - d, 0, 1)).sum((1, 2))
            peak[part] = cfa[b[:, None, None] + span[None, self.n - 2:self.n + 3, None], a[:, None, None] + span[None, None, self.n - 2:self.n + 3]].max((1, 2))
        return light / max(r["exp"] or 1, 1e-3), peak, xy.astype(np.float32)


# ---- közös szint: mennyit vett el a levegő, a felhő és az érzékelő széle ----

def _shape(xy, size):
    """Az érzékelő állandó foltossága: másod-negyedfokú tagok a képen elfoglalt hely szerint (a ferde síkot a képenkénti rész viszi)."""
    x, y = (xy[..., i] / size[i] * 2 - 1 for i in (0, 1))
    return np.stack([x ** a * y ** (k - a) for k in (2, 3, 4) for a in range(k + 1)], -1).astype(np.float64)


def level(light, xy, size, rounds=8):
    """light: fény [kép, csillag], nan, ahol nincs. Visszaad: dict(add: ennyi magnitúdót kell levonni minden mérésből, c: a csillagok
    fényessége a saját skálánkon, good: az összehasonlító csillagok, noise: a képek zaja a szokásoshoz képest), vagy None."""
    with np.errstate(all="ignore"):
        m = np.where(light > 0, -2.5 * np.log10(light), np.nan)
    seen = np.isfinite(m)
    use = np.nonzero(seen.mean(0) > .25)[0]
    if len(use) < 6:
        return None
    bright = use[np.argsort(np.nanmedian(m[:, use], 0))][:400]
    # aki egy-egy képen is jól mérhető: a szomszédos képek eltérése kicsi
    first = m[:, bright] - np.nanmedian(m[:, bright] - np.nanmedian(m[:, bright], 0), 1, keepdims=True)
    s = np.array([_jump(q) for q in first.T])
    bright = bright[s < max(.12, np.nanpercentile(s, 20))]
    if len(bright) < 6:
        return None
    y, ok = m[:, bright], seen[:, bright]
    p = np.nan_to_num(xy[:, bright] / np.float32(size) * 2 - 1).astype(float)
    U = np.nan_to_num(_shape(xy[:, bright], size))
    G = np.concatenate([np.ones((*p.shape[:2], 1)), p], 2)
    frame, L = np.zeros((len(m), 3)), np.zeros(U.shape[2])
    c, sig = np.nanmedian(y, 0), np.full(len(bright), .03)
    for n in range(rounds):
        r = np.nan_to_num(y - c - (G @ frame[:, :, None])[..., 0] - U @ L)
        if n:
            sig = np.maximum(np.array([_rob(r[ok[:, j], j]) if ok[:, j].sum() > 4 else 9. for j in range(len(bright))]), .004)
        w = np.where(ok & (np.abs(r) < 4 * np.maximum(sig, .01) + (.3 if n < 2 else 0)), 1 / sig ** 2, 0)
        r += (G @ frame[:, :, None])[..., 0]
        A = np.einsum("ijk,ij,ijl->ikl", G, w, G)
        A += np.diag([1e-6, 1, 1]) * (400 if n > 1 else 4e6) + np.eye(3) * 1e-6  # kevés csillagnál a ferde sík nem szabadulhat el
        frame = np.linalg.solve(A, np.einsum("ijk,ij->ik", G, w * r)[..., None])[..., 0]
        r -= (G @ frame[:, :, None])[..., 0]
        d = (w * r).sum(0) / np.maximum(w.sum(0), 1e-9)
        c, r = c + d, r - d
        if n > 1:
            V = U - (w[..., None] * U).sum(0) / np.maximum(w.sum(0), 1e-9)[:, None]
            k = w > 0
            q = V[k] * np.sqrt(w[k])[:, None]
            L = L + np.linalg.solve(q.T @ q + np.eye(len(L)) * 400, q.T @ (r[k] * np.sqrt(w[k])) - 400 * L)
    G = np.concatenate([np.ones((*xy.shape[:2], 1)), xy / np.float32(size) * 2 - 1], 2)
    add = (G @ frame[:, :, None])[..., 0] + _shape(xy, size) @ L
    r = y - c - add[:, bright]
    noise = np.array([_rob(q[np.isfinite(q)]) if np.isfinite(q).sum() > 4 else np.nan for q in r / sig])
    dim = (r > np.maximum(5 * sig, .08)) | (ok.mean(0) > .9) & ~ok & np.isfinite(xy[:, bright, 0])  # egyszerre több csillag is halványabb: faág, tető, felhő széle
    covered, some = (dim.sum(1) >= 3) & (dim.mean(1) > .08), (dim.sum(1) >= 3) & (dim.mean(1) > .03)
    for _ in range(20):  # a takarás lassan csúszik be: a mellette lévő, még csak kicsit takart képek is hozzá tartoznak
        covered |= some & (np.convolve(covered, np.ones(5), "same") > 0)
    return dict(add=add, good=bright, noise=noise, haze=frame[:, 0], covered=covered)


def _jump(q):
    """Egy sor mérési zaja a szomszédos értékek különbségéből; a lassú változás nem számít bele."""
    d = np.diff(q[np.isfinite(q)])
    return 1.4826 * float(np.median(np.abs(d))) / np.sqrt(2) if len(d) > 4 else np.nan


def even(F, P, XY, size):
    """Egy távcső összes képe kiegyenlítve. Visszaad: dict(fény: a csillag átlagához mért arány [kép, csillag], c, zaj, kör, good, rossz) vagy None."""
    top, burnt = float(np.nanmax(P)), np.zeros(P.shape[1], bool)
    close = min(abs(top / white - 1) for white in (4095, 16383, 65535))
    many, less = (P > .95 * top).sum(), ((P > .85 * top) & (P <= .95 * top)).sum()
    if many >= 5 and (close < .01 or close < .3 and many >= 2 * less):  # kalibrálás után a beégett képpont értéke kicsit más, de ott is feltorlódnak
        over = P > .8 * top
        burnt = over.sum(0) > .15 * np.maximum(np.isfinite(P).sum(0), 1)  # csak az elmosódottabb képei maradnának, azok pedig félrevezetnek
        F = np.where((over | burnt)[..., None], np.nan, F)
    best = None
    for k in range(F.shape[2]):
        got = level(F[:, :, k], XY, size)
        if got is None:
            continue
        a = F[:, :, k] * 10 ** (.4 * got["add"])
        bad = ~(got["noise"] < 3) | (got["haze"] - np.median(got["haze"]) > 1) | got["covered"]  # felhő, bemozdult kép, takarás
        a[bad] = np.nan
        mid = np.nanmedian(a, 0)
        with np.errstate(all="ignore"):
            a = np.where(mid > 0, a / mid, np.nan).astype(np.float32)
        now = dict(arany=a, mid=mid, zaj=np.array([_jump(q) for q in a.T]), good=got["good"], bad=bad, burnt=burnt, suly=1 / np.clip(got["noise"], .7, 5) ** 2)
        if best is None:
            best = dict(now, kor=np.zeros(a.shape[1], int), mind=[a])
            continue
        best["mind"].append(a)
        win = now["zaj"] < .97 * best["zaj"]
        for key in ("mid", "zaj"):
            best[key] = np.where(win, now[key], best[key])
        best["arany"][:, win], best["kor"][win] = a[:, win], k
    return best


# ---- a görbék ----

class Table:
    """A kész mérés: minden csillag minden képen. A fájl kicsi, a görbék ebből azonnal kijönnek."""
    KEYS = ("t", "nap", "napok", "suly", "arany", "mag", "zaj", "ra", "dec", "jo", "kozel", "beegett")

    def __init__(self, data):
        self.__dict__.update({k: data[k] for k in self.KEYS})

    @classmethod
    def open(cls, folder):
        with np.load(os.path.join(folder, "fenygorbe.npz")) as f:
            return cls(f)

    def save(self, folder):
        tmp = os.path.join(folder, "fenygorbe.tmp.npz")
        np.savez_compressed(tmp, **{k: getattr(self, k) for k in self.KEYS})
        fajlok.replace(tmp, os.path.join(folder, "fenygorbe.npz"))

    def bins(self, minutes, which=None):
        """Átlagolás: (idő, éjszaka, arány [szakasz, csillag], hiba, képek száma). minutes=0: minden kép külön."""
        which = np.arange(len(self.mag)) if which is None else np.atleast_1d(which)
        if not minutes:
            a = self.arany[:, which]
            return self.t, self.nap, a, np.broadcast_to(self.zaj[which] / np.sqrt(np.maximum(self.suly, .04))[:, None], a.shape), np.isfinite(a).astype(int)
        start = np.array([self.t[self.nap == n].min() for n in self.nap])
        at = self.nap * 100000 + np.floor((self.t - start) * 60 / minutes + 1e-6).astype(int)
        keys, pos = np.unique(at, return_inverse=True)
        typical = np.median(np.bincount(pos))
        T, N, A, E, K = [], [], [], [], []
        for n in range(len(keys)):
            k = pos == n
            if k.sum() < max(1, .3 * typical):
                continue
            a, w = self.arany[k][:, which], np.broadcast_to(self.suly[k][:, None], (k.sum(), len(which)))
            mid = np.nanmedian(a, 0)
            ok = np.isfinite(a) & (np.abs(a - mid) < 4 * self.zaj[which] / np.sqrt(w) + 1e-4)  # műhold, forró képpont
            w = np.where(ok, w, 0)
            W, few = w.sum(0), ok.sum(0) < max(1, .25 * k.sum())
            with np.errstate(all="ignore"):
                A.append(np.where(few, np.nan, (np.nan_to_num(a) * w).sum(0) / W))
                E.append(np.where(few, np.nan, self.zaj[which] / np.sqrt(W)))
            T.append(self.t[k].mean())
            N.append(self.nap[k][0])
            K.append(ok.sum(0))
        return np.array(T), np.array(N), np.array(A), np.array(E), np.array(K)

    def swap(self, arany, i, minutes):
        """Ugyanennek a csillagnak az átlagolt görbéje más mérőkörrel."""
        other = Table({k: getattr(self, k) for k in self.KEYS})
        other.arany = arany
        return other.bins(minutes, i)[2][:, 0]

    def near(self, i, count=8):
        """A legközelebbi, legalább hasonlóan jól mérhető csillagok: ha ők is változnak, az nem a csillagé, hanem az égé."""
        d = _apart(self.ra, self.dec, self.ra[i], self.dec[i])
        ok = self.jo & (self.zaj < max(1.3 * self.zaj[i], .03)) & (d > 0)
        idx = np.nonzero(ok)[0]
        return idx[np.argsort(d[idx])][:count]


    def minutes(self, i):
        """Mekkora átlagolás illik ehhez a csillaghoz: a hiba már kicsi, a pontok nem torlódnak össze, de még elég marad belőlük."""
        best = STEPS[0]
        for m in STEPS:
            e, a = (self.bins(m, i)[k][:, 0] for k in (3, 2))
            if np.isfinite(a).sum() < 10 and m != STEPS[0]:
                break
            best = m
            if np.nanmedian(e) < .012 and np.isfinite(a).sum() <= 75:
                break
        return best

    def curve(self, i, minutes):
        """Egy csillag görbéje és a szomszédaié a felületnek: [[idő mp-ben, éjszaka, magnitúdó, hiba, képek száma], ...]."""
        near = self.near(i, 6)
        T, N, A, E, K = self.bins(minutes, np.r_[i, near])
        with np.errstate(all="ignore"):
            M = -2.5 * np.log10(A)
        row = lambda k, base: [[round(float(t) * 3600), int(n), round(base + float(m), 4), round(1.0857 * float(e / a), 4), int(c)] for t, n, m, e, a, c in zip(T, N, M[:, k], E[:, k], A[:, k], K[:, k]) if np.isfinite(m)]
        return dict(pont=row(0, float(self.mag[i])), szomszed=[row(k + 1, 0.0) for k in range(len(near))])


STEPS = (2, 5, 10, 20, 60)  # percek; ezekből lehet választani


def _apart(ra, dec, ra0, dec0):
    """Távolság fokban; kis látómezőn ennyi elég."""
    return np.hypot(((ra - ra0 + 180) % 360 - 180) * np.cos(np.radians(dec0)), dec - dec0)


def finish(got, ra, dec, cat, fwhm):
    """A távcsövenként kiegyenlített mérésekből a közös tábla és az összefoglaló. got: [(képek, even() eredménye)], a több képet adó elöl;
    cat: a katalógus (ra, dec, V, ...) csillagai; fwhm: a csillagok mérete fokban. Visszaad: (Table, dict)."""
    rows = [r for q, _ in got for r in q]
    t, nights = np.array([kisbolygo.hours(r) for r in rows]), sorted({r["ejszaka"] for r in rows})
    main = got[0][1]
    with np.errstate(all="ignore"):
        mag = -2.5 * np.log10(main["mid"])
    known = np.full(len(ra), np.nan)
    for i in range(len(ra)) if len(cat) else ():
        d = _apart(cat[:, 0], cat[:, 1], ra[i], dec[i])
        if d.min() < 5 / 3600:
            known[i] = cat[d.argmin(), 2]
    k = np.isfinite(known) & np.isfinite(mag) & (known > 7) & (known < 11.8)
    zero = float(np.median((known - mag)[k])) if k.sum() >= 4 else None
    flux, crowd = np.nan_to_num(main["mid"]), np.zeros(len(ra), bool)
    for i in range(len(ra)):
        near = _apart(ra, dec, ra[i], dec[i])
        near[i] = 99
        crowd[i] = (flux[near < 3.2 * fwhm] > .05 * flux[i]).any()  # a mérőkörbe belelóg a szomszéd
    good = np.zeros(len(ra), bool)
    for _, g in got:
        good[g["good"]] = True
    order = np.argsort(t)
    tab = Table(dict(t=t[order], nap=np.array([nights.index(r["ejszaka"]) for r in rows])[order], suly=np.concatenate([np.nan_to_num(g["suly"], nan=.04) for _, g in got]).astype(np.float32)[order],
                     arany=np.concatenate([g["arany"] for _, g in got])[order], mag=(mag + (zero if zero is not None else 0)).astype(np.float32), zaj=np.fmax.reduce([g["zaj"] for _, g in got]).astype(np.float32),
                     ra=ra, dec=dec, jo=good & ~crowd, kozel=crowd, beegett=np.any([g["burnt"] for _, g in got], 0), napok=np.array(nights)))
    rings = [np.concatenate([g["mind"][k] for _, g in got])[order] for k in range(min(len(g["mind"]) for _, g in got))]
    found, best = suspects(tab, rings)
    return tab, dict(csillag=int(np.isfinite(mag).sum()), kep=len(t), ora=round(float(sum(np.ptp(t[[r["ejszaka"] == n for r in rows]]) for n in nights)), 1), ejszaka=len(nights), szoras=best, nulla=zero is not None, valtozo=found)


def suspects(tab, rings=(), minutes=10):
    """A változó csillagok: nagyobbat mozdul a görbéjük, mint a hasonló fényességűeké, a mozgás folyamatos, a szomszédok közben nyugodtak,
    és mindegyik mérőkörrel ugyanaz látszik. rings: az arányok a többi mérőkörrel. Visszaad: (lista, a fényesebb csillagok szórása)."""
    T, N, A, E, _ = tab.bins(minutes)
    if len(T) < 5:
        return [], None
    B = np.full_like(A, np.nan)
    for i in np.nonzero(np.isfinite(tab.mag))[0]:
        near = tab.near(i)
        if len(near) >= 3 and np.isfinite(A[:, i]).sum() >= max(5, .5 * len(T)):
            B[:, i] = A[:, i] - np.nanmedian(A[:, near], 1)
            B[:, i] -= np.nanmedian(B[:, i])
    with np.errstate(all="ignore"):
        sd, err = np.sqrt(np.nanmean(B ** 2, 0)), np.nanmedian(E, 0)
    idx = np.nonzero(np.isfinite(sd) & ~tab.kozel & (err < .05))[0]
    idx, out = idx[np.argsort(tab.mag[idx])], []
    for n, i in enumerate(idx):
        usual = max(float(np.median(sd[idx[max(0, n - 15):n + 16]])), .003)
        ok = np.isfinite(B[:, i])
        v = B[ok, i]
        many, times, same = len(v), sd[i] / usual, np.diff(N[ok]) == 0
        link = float((v[1:] * v[:-1])[same].sum() / max((v ** 2).sum(), 1e-12))  # 1: lassan változik, 0: csak szór
        wave = float(np.percentile(v, 92) - np.percentile(v, 8))
        sure = (many * times ** 2 - many) / np.sqrt(2 * many) + link * np.sqrt(many)
        q = dict(n=int(i), ra=round(float(tab.ra[i]), 5), dec=round(float(tab.dec[i]), 5), mag=round(float(tab.mag[i]), 1), hullam=round(wave, 3), biztos=round(float(sure), 1), szor=round(float(times), 1), kapcsolat=round(link, 2), hiba=round(float(err[i]), 4))
        if sure > SURE and times > 1.8 and link > .25 and wave > max(.02, 3 * err[i]) and all(_agrees(v, tab.swap(a, i, minutes)[ok]) for a in rings):
            out.append(q)
    return sorted(out, key=lambda q: -q["biztos"])[:12], float(np.median(sd[idx[:40]])) if len(idx) > 4 else None


def _agrees(v, w):
    """Ugyanazt mutatja-e egy másik mérőkör. Ha nem, a szomszéd fénye vagy az élesség változott, nem a csillag."""
    ok = np.isfinite(w)
    if ok.sum() < 5:
        return True  # ezzel a körrel nem mérhető
    a, b = v[ok] - v[ok].mean(), w[ok] - w[ok].mean()
    return .5 < float((a * b).sum() / max((a * a).sum(), 1e-12)) < 2
