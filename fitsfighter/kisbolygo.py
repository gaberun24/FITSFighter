"""Kisbolygókereső. Ami egy éjszakán belül elmozdul a csillagok között, az a közös képen halvány csíkká kenődik szét.
Itt a nyers képek néhány perces kötegekbe kerülnek, a mozdulatlan égbolt levonódik, a maradék pedig minden szóba jöhető
mozgás mentén összeadódik: amelyik mozgás eltalálja a kisbolygóét, ott a halvány nyom egyetlen ponttá áll össze."""
import base64
import json
import os
import time
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone

import cv2
import numpy as np

from . import eszlelesek, fajlok, platesolve, stars

VERSION = 1
FAST = 60.0      # a leggyorsabb keresett mozgás, ívmásodperc óránként; a kisbolygóöv lakói 20-45-tel mennek
WINDOW = 3.3     # óra; a hosszabb éjszaka több ablakban kerül sorra, mert a munka a hossz négyzetével nő
SHORT = 0.6      # óra; ennél rövidebb sorozaton a lassú mozgás nem válik el a csillagokétól
LIMIT = 6.7      # ekkora jel/zaj fölött jelez; hét valódi projekt összekevert időrendű képein a véletlen legfeljebb 6,4-et adott
KNOWN = 4.5      # ismert égitest helyén és mozgásával ennyi is elég, mert ott csak néhány helyet kell megnézni
CLIP = 3.5       # egy köteg legfeljebb ennyit adhat a jelhez, így egyetlen hibás képpontból nem lesz kisbolygó
SURE = 8.0
GLOW = 6.0       # a köd vagy galaxis ennél fényesebb része kimarad: a maradványa mozgó pontnak látszhatna
BRIGHT = 12.0    # efölött az égitest már szinte minden kötegen külön is látszik
PHASE = "kisbolygók keresése"
TOO_SHORT = "Ehhez egy éjszakán legalább 40 percig tartó sorozat kell"
SKYBOT = "https://ssp.imcce.fr/webservices/skybot/api/conesearch.php?"


class Cancelled(Exception):
    pass


def key(pid):
    """Az adatbázisban ez jelzi, hogy a felhasználó keresést kért."""
    return f"kisbolygo:{pid}"


def load(folder):
    try:
        with open(os.path.join(folder, "kisbolygok.json")) as f:
            q = json.load(f)
        return q if q["verzio"] == VERSION else None
    except (OSError, ValueError, KeyError):
        return None


def save(folder, data):
    tmp = os.path.join(folder, "kisbolygok.json.tmp")
    with open(tmp, "w") as f:
        json.dump(dict(data, verzio=VERSION), f)
    fajlok.replace(tmp, os.path.join(folder, "kisbolygok.json"))


def rows(con, pid):
    """A projekt stackbe került nyers képei, időrendben."""
    return [dict(r) for r in con.execute(f"SELECT * FROM kepek WHERE projekt=? AND allapot='jo' AND h IS NOT NULL AND ido IS NOT NULL AND NOT {eszlelesek.OFF.format('kepek.adag')} ORDER BY ido", (pid,))]


def title(q):
    k = q["ismert"]
    return f"{k['szam']} {k['nev']}" if k["szam"] and not k["nev"][:1].isdigit() else k["nev"]


def hours(row):
    """A felvétel közepe, órában."""
    t = datetime.fromisoformat(row["ido"].replace("Z", ""))
    return t.replace(tzinfo=timezone.utc).timestamp() / 3600 + (row["exp"] or 0) / 7200


def windows(rows, arcsec, memory=3.0, pixels=5e5):
    """Kereshető időablakok: [[köteg, ...], ...], egy köteg a hozzá tartozó képek listája. arcsec: a nyers kép léptéke."""
    groups, out = {}, []
    for r in rows:
        groups.setdefault((r["ejszaka"], r["eszkoz"], r["szel"], r["mag"]), []).append(r)
    for _, mine in sorted(groups.items(), key=lambda q: str(q[0])):
        mine.sort(key=hours)
        fwhm = float(np.median([r["fwhm"] or 3 for r in mine]))
        step = float(np.clip(.6 * fwhm * arcsec / 50, 2 / 60, .25))  # ennyi idő alatt a mozgás még a csillag méretén belül marad
        t = np.array([hours(r) for r in mine])
        parts = max(1, int(np.ceil((t[-1] - t[0]) / WINDOW)))
        edge = np.linspace(t[0], t[-1] + 1e-6, parts + 1)
        for a, b in zip(edge[:-1], edge[1:]):
            idx, s = np.nonzero((t >= a) & (t < b))[0], step
            if len(idx) < 6:
                continue
            while True:
                bins = np.floor((t[idx] - t[idx[0]]) / s).astype(int)
                lots = [[mine[i] for i in idx[bins == q]] for q in np.unique(bins)]
                if len(lots) * pixels * 16 < .6e9 * memory or len(lots) <= 12:
                    break
                s *= 1.4
            if len(lots) >= 6 and t[idx[-1]] - t[idx[0]] >= SHORT:
                out.append(lots)
    return out


class Grid:
    """A kész kép kicsinyített rácsa: egy képpontja `step` nyers képpont. A koordináták a kész kép képpontjaiban jönnek-mennek."""

    def __init__(self, wcs, wcs_image, size, zoom, fwhm, step=None):
        self.step = step or 2 * max(1, round(fwhm / 3.5))  # páros, hogy minden pontba ugyanannyi szín jusson
        self.zoom = zoom
        self.k = self.step * zoom
        self.size = (size[0] // self.k, size[1] // self.k)
        x0, y0 = ((wcs["crpix"][i] + .5) * zoom - .5 - wcs_image["crpix"][i] for i in (0, 1))
        self.A = np.array([[zoom, 0, .5 * zoom - x0 - .5 * self.k], [0, zoom, .5 * zoom - y0 - .5 * self.k], [0, 0, self.k]], float) / self.k
        self.wcs = dict(wcs_image, crpix=[(c + .5) / self.k - .5 for c in wcs_image["crpix"]], cd=(np.array(wcs_image["cd"]) * self.k).tolist())
        self.arcsec = platesolve.pixel_scale(self.wcs)
        self.fwhm = float(np.sqrt((fwhm / self.step) ** 2 + .8))  # a kicsinyítés és az átmintázás is szélesít

    def bring(self, cfa, row, H):
        """Egy nyers kép ezen a rácson: (fény, súly)."""
        z = self.step
        h, w = (n // z * z for n in cfa.shape[:2])
        small = cv2.resize(cfa[:h, :w].astype(np.float32), (w // z, h // z), interpolation=cv2.INTER_AREA)
        sky = cv2.medianBlur(stars.grid_median(small, 32), 3)
        small -= cv2.resize(sky, (w // z, h // z), interpolation=cv2.INTER_LINEAR)
        small /= max(row["exp"] or 1, 1e-3) * max(row["atlatszo"] or 1, .05)
        noise = 1.4826 * float(np.median(np.abs(small[::3, ::3] - np.median(small[::3, ::3])))) + 1e-9
        B = np.array([[z, 0, .5 * z - .5], [0, z, .5 * z - .5], [0, 0, 1]], float)
        T = self.A @ np.asarray(H, float) @ B
        mask = np.zeros(small.shape, np.float32)
        mask[2:-2, 2:-2] = 1
        out = cv2.warpPerspective(small, T, self.size, flags=cv2.INTER_LINEAR)
        good = cv2.warpPerspective(mask, T, self.size, flags=cv2.INTER_LINEAR) > .999
        return np.where(good, out, 0), good / np.float32(noise ** 2)


def _middle(a, ok, threads=None):
    """A réteghalom középső értéke képpontonként, csak ahol ok; ahol egy sincs, ott 0. Sávonként, több szálon."""
    out = np.zeros(a.shape[1:], np.float32)

    def strip(y):
        q = np.sort(np.where(ok[:, y:y + 64], a[:, y:y + 64], np.inf), 0)
        n = ok[:, y:y + 64].sum(0)
        lo, hi = (np.take_along_axis(q, np.maximum(i, 0)[None], 0)[0] for i in ((n - 1) // 2, np.minimum(n // 2, len(a) - 1)))
        out[y:y + 64] = np.where(n > 0, (np.where(n > 0, lo, 0) + np.where(n > 0, hi, 0)) / 2, 0)

    with ThreadPoolExecutor(threads or min(8, os.cpu_count() or 1)) as pool:
        list(pool.map(strip, range(0, a.shape[1], 64)))
    return out


def combine(frames):
    """Egy köteg képei összeadva, a kiugró pontok (műhold, kozmikus sugár, forró pixel) nélkül: (fény, súly)."""
    a, w = np.stack([f[0] for f in frames]), np.stack([f[1] for f in frames])
    if len(a) >= 4:
        mid = _middle(a, w > 0)
        w = np.where((a - mid) ** 2 * w > 16 * (1 + (.15 * mid) ** 2 * w), 0, w)  # a csillagokon a kis elmozdulás is nagyobb eltérés
    total = w.sum(0)
    return ((a * w).sum(0) / np.maximum(total, 1e-20)).astype(np.float32), total.astype(np.float32)


class Field:
    """Egy időablak kötegei a mozdulatlan égbolt nélkül, a csillag alakjára szűrve. S / V egy adott helyen a fény, S / √V a jel/zaj."""

    def __init__(self, grid, lots, t):
        self.grid, self.t = grid, np.asarray(t, float)
        self.mid = float(self.t.mean())
        light, W = np.stack([q[0] for q in lots]), np.stack([q[1] for q in lots])
        ring = np.ones((7, 7), np.uint8)
        ok = np.stack([cv2.erode((cv2.blur(w, (5, 5)) > .6 * (np.percentile(w[w > 0], 80) if (w > 0).any() else 1)).astype(np.uint8), ring) > 0 for w in W])
        self.least = max(5, .25 * len(ok))  # mozaiknál egy-egy rész csak a kötegek egy részén van rajta
        enough = ok.sum(0) >= self.least
        ok &= enough
        self.still = _middle(light, ok)
        star = cv2.GaussianBlur(np.maximum(self.still, 0), (0, 0), .7)
        glow = cv2.medianBlur(self.still, 5)  # csillagok nélkül: köd vagy galaxis fénye
        glow = cv2.dilate(glow, np.ones((5, 5), np.uint8)) - np.minimum(cv2.erode(glow, np.ones((5, 5), np.uint8)), 0)
        s = grid.fwhm / 2.3548
        n = int(np.ceil(3 * s))
        yy, xx = np.mgrid[-n:n + 1, -n:n + 1]
        self.psf = np.exp(-(xx ** 2 + yy ** 2) / (2 * s * s)).astype(np.float32)
        self.psf /= self.psf.sum()
        self.S, self.V = np.zeros_like(light), np.zeros_like(light)
        for i in range(len(light)):
            good = ok[i]
            if good.mean() < .02:
                continue
            d = light[i] - self.still
            base = 1.4826 * float(np.median(np.abs(d[good][::5]))) + 1e-9
            weight = np.median(W[i][good])
            var = base ** 2 * np.clip(weight / np.maximum(W[i], 1e-20), .5, 4) + (.15 * star) ** 2  # csillagon az igazítás kis hibája is nagy
            inv = np.where(good & (star < 60 * base) & (glow < GLOW * base), 1 / var, 0).astype(np.float32)
            S = cv2.filter2D((np.where(good, d, 0) * inv).astype(np.float32), -1, self.psf)
            V = np.maximum(cv2.filter2D(inv, -1, self.psf * self.psf), 0)
            m = V > .3 * np.percentile(V[good], 90)
            unit = 1.4826 * float(np.median(np.abs((S[m] / np.sqrt(V[m]))[::5]))) + 1e-9 if m.any() else 1.0
            self.S[i], self.V[i] = np.where(m, S, 0) / unit ** 2, np.where(m, V, 0) / unit ** 2
        # ahol a kötegek egymáshoz képest is jobban szórnak a vártnál (köd, csillagok széle), ott ugyanannyi jel kevesebbet ér
        total, count = np.zeros(self.still.shape, np.float32), np.zeros(self.still.shape, np.float32)
        for S, V in zip(self.S, self.V):
            total += np.clip(S / np.sqrt(np.maximum(V, 1e-12)), -CLIP, CLIP) ** 2
            count += V > 0
        rough = np.maximum(cv2.blur(total, (7, 7)) / np.maximum(cv2.blur(count, (7, 7)), 1e-3), 1)
        self.S /= rough
        self.V /= rough
        self.C = np.clip(self.S, -CLIP * np.sqrt(self.V), CLIP * np.sqrt(self.V))
        total = self.V.sum(0)
        self.full = float(np.percentile(total[total > 0], 90)) if (total > 0).any() else 1.0
        self.share = float((total > .35 * self.full).sum() / max((W.sum(0) > 0).sum(), 1))  # mozaiknál egy-egy részről kevés a felvétel

    # ---- egy adott mozgás ----

    def along(self, x, y, vx, vy, clipped=True, r=1, pick=None):
        """A legjobb jel/zaj az (x, y) hely r sugarú környezetében, ha vx, vy képpont/óra a mozgás: (jel/zaj, fény, x, y, kötegek száma)."""
        src, n = self.C if clipped else self.S, 2 * r + 1
        P, Q, used = np.zeros((n, n)), np.zeros((n, n)), 0
        h, w = self.still.shape
        for i, u in enumerate(self.t - self.mid):
            if pick is not None and not pick[i]:
                continue
            a, b = int(round(x + vx * u)), int(round(y + vy * u))
            if r <= a < w - r and r <= b < h - r and self.V[i, b, a] > 0:
                P += src[i, b - r:b + r + 1, a - r:a + r + 1]
                Q += self.V[i, b - r:b + r + 1, a - r:a + r + 1]
                used += 1
        if not used or Q.min() <= 0:
            return 0.0, 0.0, x, y, 0
        q = P / np.sqrt(Q)
        j, i = np.unravel_index(int(q.argmax()), q.shape)
        return float(q[j, i]), float(P[j, i] / Q[j, i]), x + i - r, y + j - r, used

    def hide(self, x, y, vx, vy, radius):
        """Egy már megtalált égitest kitakarása, hogy a fényéből ne legyen még egy találat."""
        h, w = self.still.shape
        for i, u in enumerate(self.t - self.mid):
            a, b = int(round(x + vx * u)), int(round(y + vy * u))
            cut = np.s_[i, max(0, b - radius):max(0, b + radius + 1), max(0, a - radius):max(0, a + radius + 1)]
            self.C[cut] = self.V[cut] = 0

    # ---- vak keresés ----

    def search(self, tick=None, threads=None):
        """Minden szóba jöhető mozgás végigpróbálása: [(jel/zaj, x, y, vx, vy)], a legerősebb elöl.
        Két lépcsőben megy: előbb a szomszédos kötegek adódnak össze durva sebességekkel, utána ezek a csoportok finoman."""
        t = self.t - self.mid
        span = float(t[-1] - t[0])
        top, low = FAST / self.grid.arcsec, max(2.5 * self.grid.fwhm / span, .5)
        groups = [g for g in np.array_split(np.arange(len(t)), max(3, round(len(t) / 6))) if len(g)]
        mids = [float(t[g].mean()) for g in groups]
        coarse = 1 / max(max(t[g[-1]] - t[g[0]] for g in groups), span / 12)
        fine = 1 / span
        n = int(top / fine)
        plan = {}
        for a in range(-n, n + 1):
            for b in range(-n, n + 1):
                v = (a * fine, b * fine)
                if low <= np.hypot(*v) <= top:
                    plan.setdefault((round(v[0] / coarse), round(v[1] / coarse)), []).append(v)
        jobs, shape = sorted(plan.items()), self.still.shape
        threads = threads or min(8, max(1, os.cpu_count() or 1))

        def add(out, a, dx, dy):
            h, w = shape
            y0, y1, x0, x1 = max(0, -dy), min(h, h - dy), max(0, -dx), min(w, w - dx)
            if y1 > y0 and x1 > x0:
                out[y0:y1, x0:x1] += a[y0 + dy:y1 + dy, x0 + dx:x1 + dx]

        halt = []

        def run(mine):
            best, arg = np.zeros(shape, np.float32), np.zeros(shape, np.int32)
            P, Q = np.zeros(shape, np.float32), np.zeros(shape, np.float32)
            G, K = np.zeros((len(groups), *shape), np.float32), np.zeros((len(groups), *shape), np.float32)
            for at in mine:
                if halt:
                    break
                (ca, cb), fines = jobs[at]
                G[:] = K[:] = 0
                for j, g in enumerate(groups):
                    for i in g:
                        dx, dy = int(round(ca * coarse * (t[i] - mids[j]))), int(round(cb * coarse * (t[i] - mids[j])))
                        add(G[j], self.C[i], dx, dy)
                        add(K[j], self.V[i], dx, dy)
                for f, (vx, vy) in enumerate(fines):
                    P[:] = Q[:] = 0
                    for j in range(len(groups)):
                        dx, dy = int(round(vx * mids[j])), int(round(vy * mids[j]))
                        add(P, G[j], dx, dy)
                        add(Q, K[j], dx, dy)
                    r = np.where(Q > .35 * self.full, P, 0) / np.sqrt(np.maximum(Q, 1e-12))
                    m = r > best
                    best[m] = r[m]
                    arg[m] = at * 10000 + f
                done[0] += 1
            return best, arg

        done = [0]
        with ThreadPoolExecutor(threads) as pool:
            waiting = [pool.submit(run, range(i, len(jobs), threads)) for i in range(threads)]
            try:
                while not all(f.done() for f in waiting):
                    if tick:
                        tick(done[0], len(jobs))
                    time.sleep(.1)
            except BaseException:
                halt.append(1)  # a szálak a következő lépésnél megállnak
                raise
            got = [f.result() for f in waiting]
        best = np.max([g[0] for g in got], 0)
        arg = np.take_along_axis(np.stack([g[1] for g in got]), np.argmax([g[0] for g in got], 0)[None], 0)[0]
        ys, xs = np.nonzero((best >= cv2.dilate(best, np.ones((9, 9), np.uint8))) & (best > LIMIT - 1.3))
        out = []
        for i in np.argsort(-best[ys, xs])[:120]:
            x, y = int(xs[i]), int(ys[i])
            at, f = divmod(int(arg[y, x]), 10000)
            out.append((float(best[y, x]), x, y, *jobs[at][1][f]))
        return out

    def refine(self, x, y, vx, vy):
        """A mozgás pontosítása minden köteggel: (jel/zaj, fény, x, y, kötegek, vx, vy)."""
        step = .5 / float(self.t[-1] - self.t[0])
        best = (*self.along(x, y, vx, vy, r=2), vx, vy)

        def walk(best, clipped):
            for _ in range(3):
                x, y, vx, vy = best[2], best[3], best[5], best[6]
                for a in range(-2, 3):
                    for b in range(-2, 3):
                        q = self.along(x, y, vx + a * step, vy + b * step, clipped)
                        if q[0] > best[0]:
                            best = (*q, vx + a * step, vy + b * step)
            return best

        best = walk(best, True)
        if best[0] < BRIGHT:
            return best
        full = walk((*self.along(*best[2:4], *best[5:], False), *best[5:]), False)  # a fényesnél a levágott jel már nem mutatja, hol a legerősebb
        return (best[0], *full[1:])

    def steady(self, x, y, vx, vy, total):
        """Az ablak mindkét felében ott van-e: egy valódi égitest végig látszik."""
        h, w = self.still.shape
        at = np.round(np.stack([x + vx * (self.t - self.mid), y + vy * (self.t - self.mid)])).astype(int)
        there = (at[0] >= 0) & (at[1] >= 0) & (at[0] < w) & (at[1] < h)
        there[there] = self.V[np.nonzero(there)[0], at[1][there], at[0][there]] > 0
        first = np.cumsum(there) <= there.sum() / 2
        need = .45 * total / np.sqrt(2)
        return all(self.along(x, y, vx, vy, pick=p)[0] >= need for p in (first, ~first))

    def find(self, tick=None, threads=None):
        out = []
        for _, x, y, vx, vy in self.search(tick, threads):
            q = self.refine(x, y, vx, vy)
            if q[0] < LIMIT or q[4] < self.least or not self.steady(*q[2:4], *q[5:], q[0]):
                continue
            out.append(self.entry(q))
            self.hide(*q[2:4], *q[5:], int(np.ceil((1.5 if q[0] < BRIGHT else 3) * self.grid.fwhm)))
        return out

    # ---- ami a listára kerül ----

    def entry(self, q):
        """Egy találat: helye az ablak közepén, mozgása, fénye és a két kis képe. Az (x, y) a kicsinyített rácson értendő."""
        snr, _, x, y, used, vx, vy = q
        light = self.along(x, y, vx, vy, clipped=False)[1]
        return dict(jel=snr, x=float(x), y=float(y), vx=float(vx), vy=float(vy), db=used, feny=light, kep=self.stamp(x, y, vx, vy, snr))

    def stamp(self, x, y, vx, vy, snr, side=22):
        """Balra a hely csillagokra igazítva, jobbra a mozgás mentén összeadva."""
        size = (2 * side + 1, 2 * side + 1)
        src = self.S if snr > BRIGHT else self.C
        P, Q = np.zeros(size, np.float32), np.zeros(size, np.float32)
        for i, u in enumerate(self.t - self.mid):
            at = (float(x + vx * u), float(y + vy * u))
            P += cv2.getRectSubPix(src[i], size, at)
            Q += cv2.getRectSubPix(self.V[i], size, at)
        move = np.where(Q > .1 * Q.max(), P / np.maximum(Q, 1e-20), 0)
        still = cv2.getRectSubPix(cv2.filter2D(self.still, -1, self.psf) / float((self.psf ** 2).sum()), size, (float(x), float(y)))
        out = []
        for img in (still, move):
            img = img - np.median(img)
            s = 1.4826 * float(np.median(np.abs(img))) + 1e-12
            out.append(np.pad(cv2.resize(np.clip(img / s / 9 + .2, 0, 1), (210, 210), interpolation=cv2.INTER_CUBIC), ((0, 0), (0, 6)), constant_values=1))
        row = (np.clip(np.hstack(out)[:, :-6], 0, 1) * 255).astype(np.uint8)
        return "data:image/jpeg;base64," + base64.b64encode(cv2.imencode(".jpg", row, [cv2.IMWRITE_JPEG_QUALITY, 88])[1]).decode()

    def limit(self, zero):
        """Milyen halvány lehet, ami ebben az ablakban még megvan."""
        return zero - 2.5 * float(np.log10(LIMIT / np.sqrt(max(self.full, 1e-20))))

    def zero(self, cat):
        """Hány magnitúdós az, aminek a fénye 1: a katalógus csillagaiból, ugyanazzal a szűréssel."""
        if cat is None or not len(cat):
            return None
        h, w = self.still.shape
        x, y, ok = platesolve.to_pixel(self.grid.wcs, cat[:, 0], cat[:, 1])
        ok &= (cat[:, 2] > 9) & (cat[:, 2] < 12.2) & (x > 6) & (y > 6) & (x < w - 7) & (y < h - 7)
        light = cv2.filter2D(self.still, -1, self.psf) / float((self.psf ** 2).sum())
        v = []
        for a, b, m in zip(np.round(x[ok]).astype(int), np.round(y[ok]).astype(int), cat[ok, 2]):
            f = light[b - 1:b + 2, a - 1:a + 2].max()
            if f > 0:
                v.append(m + 2.5 * np.log10(f))
        if len(v) < 6:
            return None
        v = np.array(v)
        for _ in range(3):
            v = v[np.abs(v - np.median(v)) < max(.15, 2.5 * 1.4826 * np.median(np.abs(v - np.median(v))))]
        return float(np.median(v))


# ---- ismert égitestek ----

def _angle(text, unit=1.0):
    p = [float(q) for q in text.split()]
    return (-1 if text.strip().startswith("-") else 1) * (abs(p[0]) + p[1] / 60 + p[2] / 3600) * unit


def parse(text):
    """A SkyBoT szöveges válasza: [dict(szam, nev, fajta, mag, hiba, ra, dec, vra, vdec, tav)]; vra, vdec ívmásodperc/óra."""
    out = []
    for line in text.splitlines():
        q = [a.strip() for a in line.split("|")]
        if line.startswith("#") or len(q) < 11:
            continue
        try:
            out.append(dict(szam=int(q[0]) if q[0].isdigit() else None, nev=q[1], fajta=q[4], mag=float(q[5]), hiba=float(q[6]), ra=_angle(q[2], 15), dec=_angle(q[3]),
                            vra=float(q[8]), vdec=float(q[9]), tav=float(q[10])))
        except ValueError:
            continue
    return out


def known(ra, dec, radius, when, tries=3, wait=4, timeout=50):
    """Mi járt ott akkor: a párizsi IMCCE SkyBoT szolgáltatása. Csak az égi irány és az időpont megy el, az észlelő helye nem;
    a Föld közepéről nézve a kisbolygóöv lakói legfeljebb néhány ívmásodperccel látszanak máshol. when: óra 1970 óta."""
    stamp = datetime.fromtimestamp(when * 3600, timezone.utc).strftime("%Y-%m-%dT%H:%M:%S")
    q = urllib.parse.urlencode({"-ep": stamp, "-ra": round(ra, 4), "-dec": round(dec, 4), "-rd": round(min(radius, 9.9), 3), "-mime": "text", "-output": "basic",
                                "-loc": "500", "-filter": 120, "-objFilter": "111"})
    empty = 0
    for n in range(tries):
        try:
            with urllib.request.urlopen(SKYBOT + q, timeout=timeout) as r:
                text = "" if r.status == 204 else r.read(8_000_000).decode("utf8", "replace")
                got = parse(text)
            if got:
                return got
            if r.status == 204 or "# Flag" in text:  # üres válasz túlterheltség miatt is jöhet, ezért csak a második számít
                empty += 1
                if empty == 2:
                    return []
        except (OSError, ValueError):
            pass
        if n + 1 < tries:
            time.sleep(wait * (n + 1))
    return None


def _motion(grid, q):
    """Egy ismert égitest helye és sebessége a kicsinyített rácson."""
    x, y, ok = platesolve.to_pixel(grid.wcs, np.array([q["ra"]]), np.array([q["dec"]]))
    c = np.cos(np.radians(q["dec"]))
    x1, y1, _ = platesolve.to_pixel(grid.wcs, np.array([q["ra"] + q["vra"] / 3600 / c]), np.array([q["dec"] + q["vdec"] / 3600]))
    return float(x[0]), float(y[0]), float(x1[0] - x[0]), float(y1[0] - y[0]), bool(ok[0])


def name(field, found, listed):
    """Nevet ad a találatoknak, és megnézi az ismert, de magától nem talált égitestek helyét is. listed: a known() eredménye az ablak közepére.
    Visszaad: (találatok, hány ismert égitest járt még a képen, ami ehhez túl halvány)."""
    g, rest = field.grid, 0
    h, w = field.still.shape
    near = max(3 * g.fwhm, 20 / g.arcsec)
    free = list(range(len(found)))
    for q in sorted(listed, key=lambda q: q["mag"]):
        x, y, vx, vy, ok = _motion(g, q)
        if not ok or not (-near < x < w + near and -near < y < h + near):
            continue
        hit = [(np.hypot(found[i]["x"] - x, found[i]["y"] - y), i) for i in free if np.hypot(found[i]["vx"] - vx, found[i]["vy"] - vy) * g.arcsec < 8]
        if hit and min(hit)[0] < near:
            i = min(hit)[1]
            found[i]["ismert"] = q
            free.remove(i)
            continue
        if not (0 <= x < w and 0 <= y < h):
            continue
        s = field.along(x, y, vx, vy, r=2)
        if s[0] >= KNOWN and s[4] >= field.least and field.steady(*s[2:4], vx, vy, s[0]):
            found.append(dict(field.entry((*s, vx, vy)), ismert=q))
            field.hide(*s[2:4], vx, vy, int(np.ceil(1.5 * g.fwhm)))
        else:
            rest += 1
    return found, rest


def result(field, q, night, zero):
    """Egy találat úgy, ahogy a projekt eltárolja: égi koordinátákkal, hogy egy későbbi vágás után is a helyén legyen."""
    g, (a, b) = field.grid, (field.t[0] - field.mid, field.t[-1] - field.mid)
    ra, dec = platesolve.to_sky(g.wcs, np.array([q["x"] + q["vx"] * u for u in (a, 0, b)]), np.array([q["y"] + q["vy"] * u for u in (a, 0, b)]))
    out = dict(nap=night, jel=round(q["jel"], 1), db=q["db"], sebesseg=round(float(np.hypot(q["vx"], q["vy"])) * g.arcsec, 1), kep=q["kep"],
               ido=[round(field.mid + u, 4) for u in (a, 0, b)], ut=[[round(float(r), 6), round(float(d), 6)] for r, d in zip(ra, dec)], mag=None, ismert=None)
    if zero is not None and q["feny"] > 0:
        out["mag"] = round(zero - 2.5 * float(np.log10(q["feny"])), 1)
    if q.get("ismert"):
        out["ismert"] = _card(q["ismert"])
    return out


def rename(old):
    """A nevek újbóli lekérése egy kész kereséshez, ha az első alkalommal nem volt internet."""
    for w in old["ablakok"]:
        listed = known(w["ra"], w["dec"], w["sugar"], w["ido"])
        if listed is None:
            return dict(old, nevek=False)
        for q in old["talalt"]:
            if q["ismert"] or not q["ido"][0] - .2 <= w["ido"] <= q["ido"][-1] + .2:
                continue
            (r0, d0), (r1, d1) = q["ut"][0], q["ut"][-1]
            k = (w["ido"] - q["ido"][0]) / max(q["ido"][-1] - q["ido"][0], 1e-6)
            c = np.cos(np.radians(d0))
            near = [(np.hypot((r0 + (r1 - r0) * k - z["ra"]) * c, d0 + (d1 - d0) * k - z["dec"]) * 3600, abs(np.hypot(z["vra"], z["vdec"]) - q["sebesseg"]), i) for i, z in enumerate(listed)]
            near = [z for z in near if z[0] < 25 and z[1] < 8]
            if near:
                q["ismert"] = _card(listed[min(near)[2]])
    return dict(old, nevek=True)


def _card(k):
    return dict(szam=k["szam"], nev=k["nev"], fajta=k["fajta"], mag=k["mag"], tav=round(k["tav"], 2))


def merge(items):
    """Ugyanaz az égitest az éjszaka több ablakában: egy bejegyzés lesz belőle, a teljes úttal és a legerősebb képpel."""
    out = []
    for q in sorted(items, key=lambda q: q["ido"][1]):
        for p in out:
            if p["nap"] != q["nap"]:
                continue
            if p["ismert"] and q["ismert"]:
                same = p["ismert"]["nev"] == q["ismert"]["nev"]
            else:  # a korábbi út meghosszabbítva eltalálja-e a későbbit
                (r0, d0), (r1, d1), t0, t1 = p["ut"][0], p["ut"][-1], p["ido"][0], p["ido"][-1]
                k = (q["ido"][1] - t0) / max(t1 - t0, 1e-6)
                dra, ddec = (r0 + (r1 - r0) * k - q["ut"][1][0]) * np.cos(np.radians(d0)), d0 + (d1 - d0) * k - q["ut"][1][1]
                same = np.hypot(dra, ddec) * 3600 < 25 and abs(p["sebesseg"] - q["sebesseg"]) < 8
            if same:
                best = p if p["jel"] >= q["jel"] else q
                p.update(jel=best["jel"], kep=best["kep"], mag=best["mag"], ismert=p["ismert"] or q["ismert"], db=p["db"] + q["db"], ut=[p["ut"][0], best["ut"][1], q["ut"][-1]], ido=[p["ido"][0], best["ido"][1], q["ido"][-1]])
                break
        else:
            out.append(dict(q))
    return sorted(out, key=lambda q: -q["jel"])
