"""Videó egy megtalált kisbolygóról: a nyers képek színes kivágásai időrendben, a csillagokra igazítva, így látszik, ahogy arrébb megy.
Amelyik égitest egy-egy lépésben túl halvány, annál több szomszédos lépés fénye adódik össze a mozgása mentén.
Az MP4-et (H.264) külön folyamat írja: a PyAV és az OpenCV ugyanazt a videós könyvtárat hozza két változatban, egy folyamatban összeakadhatnak."""
import base64
import functools
import json
import os
import struct
import subprocess
import sys

STEPS, LEAST = 36, 6  # ennyi lépésből áll egy végigjátszás
CLEAR = 7.0      # ekkora jel/zaj kell egy lépésben, hogy az égitest szabad szemmel is látszódjon a videón
CANVAS = 300     # a kivágás legfeljebb ekkora, a memória miatt
SIDE, FPS = 1080, 30
MOST = 8         # ennyi égitestről készül videó, a legerősebbekről
DATES = {"hu": "%Y. %m. %d.", "en": "%Y-%m-%d", "de": "%d.%m.%Y", "fr": "%d/%m/%Y", "es": "%d/%m/%Y"}
PHASE = "kisbolygók videója"
VERSION = 1


# ---- az MP4 írása, külön folyamatban ----

def encode(path, frames, size, fps=FPS, loops=1):
    """frames: (BGR kép, hányszor látszik egymás után) sorban; loops: ennyiszer játssza le az egészet."""
    w, h = size
    hide = dict(creationflags=subprocess.CREATE_NO_WINDOW) if os.name == "nt" else {}
    child = subprocess.Popen([sys.executable, "-I", os.path.abspath(__file__), path, *map(str, (w, h, fps, loops))], stdin=subprocess.PIPE, stderr=subprocess.PIPE, **hide)
    try:
        for img, times in frames:
            child.stdin.write(struct.pack("<I", times) + img.tobytes())
        child.stdin.close()
    except OSError:  # a másik oldal hibával leállt, az okát ő mondja meg
        pass
    except BaseException:
        child.kill()
        raise
    finally:
        text = child.stderr.read().decode("utf8", "replace")
        child.stderr.close()
        code = child.wait()
    if code:
        raise RuntimeError("A videó írása nem sikerült: " + (text.strip().splitlines() or ["?"])[-1])


def _write(path, w, h, fps, loops):
    import av
    import numpy as np
    with av.open(path, "w", format="mp4", options={"movflags": "faststart"}) as out:
        s = out.add_stream("libx264", rate=fps, options={"crf": "21", "preset": "fast"})
        c = s.codec_context
        c.width, c.height, c.pix_fmt = w, h, "yuv420p"
        c.color_primaries = c.color_trc = c.colorspace = 1  # BT.709, különben a lejátszók egy része más színt mutat
        c.color_range = 1
        n, ready = 0, []
        while head := sys.stdin.buffer.read(4):
            img = np.frombuffer(sys.stdin.buffer.read(w * h * 3), np.uint8).reshape(h, w, 3)
            f = av.VideoFrame.from_ndarray(img, format="bgr24").reformat(format="yuv420p", dst_colorspace="ITU709")
            for _ in range(struct.unpack("<I", head)[0]):
                f.pts = n
                n += 1
                ready += s.encode(f)
        ready += s.encode()
        ready = [(bytes(q), q.pts, q.dts, q.is_keyframe, q.duration, q.time_base) for q in ready if q.pts is not None]
        for k in range(loops):  # az ismétlés ugyanaz a kódolt kép, csak későbbi időponttal, így nem kell újra kódolni
            for data, pts, dts, first, length, base in ready:
                q = av.Packet(data)
                shift = round(k * n / fps / base)
                q.pts, q.dts, q.time_base, q.duration, q.is_keyframe, q.stream = pts + shift, dts + shift, base, length, first, s
                out.mux(q)


if __name__ == "__main__":
    _write(sys.argv[1], *map(int, sys.argv[2:6]))
    sys.exit()


from datetime import datetime, timezone, timedelta  # noqa: E402

import cv2  # noqa: E402
import numpy as np  # noqa: E402

from . import fajlok, kisbolygo, platesolve, stack, stars, szurok  # noqa: E402

LUMA, YELLOW = np.float32([.3, .5, .2]), (90, 200, 255)
_rob = lambda a: 1.4826 * float(np.median(np.abs(a - np.median(a))))


# ---- a kivágások összegyűjtése ----

def groups(items):
    """Az azonos időszakban látott égitestek együtt, hogy egy nyers képet csak egyszer kelljen beolvasni."""
    out = {}
    for q in items[:MOST]:
        out.setdefault((q["nap"], round(q["ido"][0], 1), round(q["ido"][-1], 1)), []).append(q)
    return list(out.values())


def lots(rows, items):
    """Az égitestek időszakának nyers képei lépésekre osztva. Ha több távcső dolgozott, az, amelyiktől több kép van."""
    a, b = min(q["ido"][0] for q in items) - .1, max(q["ido"][-1] for q in items) + .1
    sets = {}
    for r in rows:
        if r["ejszaka"] == items[0]["nap"] and a <= kisbolygo.hours(r) <= b:
            sets.setdefault((r["eszkoz"], r["szel"], r["mag"], r["szuro"] if r["bayer"] == szurok.MONO else None), []).append(r)
    if not sets:
        return []
    mine = sorted(max(sets.values(), key=len), key=kisbolygo.hours)
    t = np.array([kisbolygo.hours(r) for r in mine])
    at = np.minimum(((t - t[0]) / max(t[-1] - t[0], 1e-6) * STEPS).astype(int), STEPS - 1)
    return [[mine[i] for i in np.nonzero(at == n)[0]] for n in np.unique(at)]


class Scene:
    """Egy égitest környezete. grid: kisbolygo.Grid(..., step=1), fwhm: a csillagok mérete a nyers képen, képpontban."""

    def __init__(self, grid, q, fwhm):
        self.grid, self.mid = grid, q["ido"][1]
        x, y, _ = platesolve.to_pixel(grid.wcs, np.array([u[0] for u in q["ut"]]), np.array([u[1] for u in q["ut"]]))
        self.path = np.polyfit(np.array(q["ido"]) - self.mid, np.stack([x, y], 1), 2)
        side = min(max(50 * fwhm, 2.2 * float(np.hypot(x[-1] - x[0], y[-1] - y[0])) + 16 * fwhm, 100), *grid.size)
        self.f = min(1.0, CANVAS / side)
        self.n = int(round(side * self.f))
        self.corner = [float(np.clip((v.min() + v.max()) / 2 - side / 2, 0, size - side)) for v, size in zip((x, y), grid.size)]
        self.fwhm = float(np.sqrt((fwhm * self.f) ** 2 + .5))
        self.T = np.array([[self.f, 0, -self.corner[0] * self.f], [0, self.f, -self.corner[1] * self.f], [0, 0, 1]])
        self.buf, self.sum, self.light, self.weight, self.t = [], None, [], [], []

    def at(self, t):
        """Hol jár az égitest a kivágáson."""
        u = np.asarray(t, float) - self.mid
        x, y = (np.polyval(self.path[:, i], u) for i in (0, 1))
        return (x - self.corner[0]) * self.f, (y - self.corner[1]) * self.f

    def add(self, cfa, r):
        """Egy nyers kép ide eső része, színesben."""
        H = self.T @ self.grid.A @ np.asarray(json.loads(r["h"]), float)
        n, (h, w) = self.n, cfa.shape[:2]
        q = np.linalg.inv(H) @ np.array([[0, n, n, 0], [0, 0, n, n], [1, 1, 1, 1]], float)
        x, y = q[0] / q[2], q[1] / q[2]
        x0, y0 = (max(0, int(v.min()) // 2 * 2 - 12) for v in (x, y))
        x1, y1 = min(w, int(x.max()) // 2 * 2 + 14), min(h, int(y.max()) // 2 * 2 + 14)
        if x1 - x0 < 16 or y1 - y0 < 16:
            return
        cut = stars.cool(cfa[y0:y1, x0:x1])
        rgb = np.repeat(cut[:, :, None], 3, 2) if r["bayer"] == szurok.MONO else cv2.cvtColor(cut, stack.BAYER.get(r["bayer"], stack.BAYER["GRBG"]))
        k = 1 / (max(r["exp"] or 1, 1e-3) * max(r["atlatszo"] or 1, .05))
        good = np.zeros(cut.shape, np.float32)
        good[3 if y0 == 0 else 0:-3 if y1 == h else None, 3 if x0 == 0 else 0:-3 if x1 == w else None] = 1
        H = H @ np.array([[1, 0, x0], [0, 1, y0], [0, 0, 1]], float)
        out = cv2.warpPerspective(rgb.astype(np.float32), H, (n, n), flags=cv2.INTER_CUBIC, borderMode=cv2.BORDER_REPLICATE)
        ok = cv2.warpPerspective(good, H, (n, n), flags=cv2.INTER_LINEAR) > .999
        if ok.mean() < .02:
            return
        out = (out - np.median(out[ok], 0)) * np.float32(k)
        self.buf.append((np.where(ok[:, :, None], out, 0).astype(np.float32), np.repeat(ok[:, :, None] / np.float32((max(r["zaj"] or 1, 1e-6) * k) ** 2), 3, 2)))
        if len(self.buf) >= 24:
            self._flush()

    def _flush(self):
        a, w = kisbolygo.combine(self.buf)
        self.buf = []
        self.sum = (a * w, w) if self.sum is None else (self.sum[0] + a * w, self.sum[1] + w)

    def close(self, t):
        """Egy lépés vége; t: az ideje."""
        if self.buf:
            self._flush()
        if self.sum is not None:
            self.light.append(self.sum[0] / np.maximum(self.sum[1], 1e-20))
            self.weight.append(self.sum[1][:, :, 1])
            self.t.append(t)
        self.sum = None

    # ---- a lépések képe ----

    def frames(self):
        """(képek 0..255 RGB, átlagosan hány lépés adódott össze egy képhez)."""
        n, t = self.n, np.array(self.t)
        light, W = np.stack(self.light), np.stack(self.weight)
        ok = W > 0
        still = kisbolygo._middle(light, np.repeat(ok[:, :, :, None], 3, 3))
        star = cv2.GaussianBlur(np.maximum(still @ LUMA, 0), (0, 0), .7)
        D, V, base = np.zeros_like(light), np.zeros_like(W), np.zeros(len(t))
        for i in range(len(t)):
            m, d = ok[i].astype(np.float32), np.where(ok[i][:, :, None], light[i] - still, 0)
            calm = np.where(star < 8 * (_rob((d @ LUMA)[ok[i]]) + 1e-12), m, 0)  # a csillagok maradványa ne húzza el a hátteret
            soft = cv2.GaussianBlur(d * calm[:, :, None], (0, 0), n / 9) / np.maximum(cv2.GaussianBlur(calm, (0, 0), n / 9), .02)[:, :, None]
            D[i] = (d - soft) * m[:, :, None]
            base[i] = _rob((D[i] @ LUMA)[ok[i]]) + 1e-12
            V[i] = m / (base[i] ** 2 * np.clip(np.median(W[i][ok[i]]) / np.maximum(W[i], 1e-20), .5, 20) + (.15 * star) ** 2)
        x, y = self.at(t)
        one = self._strength(D, V, x, y) / base
        g = cv2.GaussianBlur(still @ LUMA, (0, 0), .42 * self.fwhm)  # az álló égen csak az marad, ami kilátszik a zajból; így a zaj nem nyomja el az égitestet
        sky = still * np.clip((g / (_rob(g[::2, ::2]) + 1e-12) - 2) / 3, 0, 1)[:, :, None]
        show, took = [], 0
        for i in range(len(t)):
            S, Q, sure = np.zeros((n, n, 3), np.float32), np.zeros((n, n), np.float32), 0.0
            for k, j in enumerate(np.argsort(np.abs(t - t[i]), kind="stable")):
                whole = k == 0 or sure < CLEAR ** 2
                if whole:
                    sure += one[j] ** 2
                    took += 1
                    full = .3 / base[j] ** 2
                elif not (need := Q < full).any():  # ami ebből a lépésből kimarad (a kép széle), azt a szomszédok pótolják
                    break
                M = np.float32([[1, 0, x[i] - x[j]], [0, 1, y[i] - y[j]]])
                v = cv2.warpAffine(V[j], M, (n, n), flags=cv2.INTER_LINEAR)
                d = cv2.warpAffine(D[j] * V[j][:, :, None], M, (n, n), flags=cv2.INTER_LINEAR)
                if not whole:
                    v, d = v * need, d * need[:, :, None]
                S, Q = S + d, Q + v
            show.append(sky + S / (Q + .06 * float(np.median(Q)) + 1e-20)[:, :, None])  # a kevés fényt kapott szél zaja halványabb
        took /= len(t)
        return self._look(np.stack(show), sky * (ok.mean(0) > .5)[:, :, None], self._balance(still, star, ok), x, y, .24 if took < 2 else .3 if took < 8 else .4), round(took)

    def _balance(self, still, star, ok):
        """Színszorzók: a környék csillagainak jellemző színe legyen fehér."""
        pick = ok.any(0) & (star > 12 * (_rob(star[::2, ::2]) + 1e-12)) & (still > 0).all(2)
        if pick.sum() < 20:
            return np.float32([1, 1, 1])
        c = np.median(still[pick] / still[pick][:, 1:2], 0)
        return np.float32(np.clip(1 / c, .3, 4))

    def _look(self, img, sky, gain, x, y, blur):
        """Nyújtás: az ég sötét, az égitest jól kivehető. A szín az álló égről jön, mert egy-egy lépés színe csak zaj volna."""
        img = np.stack([cv2.GaussianBlur(q, (0, 0), blur * self.fwhm) for q in img]) * gain
        img -= np.median(img[:, ::3, ::3], (0, 1, 2))
        L = img @ LUMA
        tint = cv2.GaussianBlur(sky, (0, 0), .6 * self.fwhm) * gain
        base = tint @ LUMA
        s = float(np.median([_rob(q[::2, ::2]) for q in L])) + 1e-12
        top = [q[max(0, int(b) - 1):int(b) + 3, max(0, int(a) - 1):int(a) + 3] for q, a, b in zip(L, x, y)]
        peak = max(float(np.median([q.max() for q in top if q.size] or [0])), 4 * s)
        k = max(1.3 * s, peak / 8)
        Y = (np.arcsinh(np.maximum(L + 1.5 * s, 0) / k) / np.arcsinh(20)) ** 1.7
        out = Y[..., None] * np.clip(1 + .6 * (tint - base[:, :, None]) / np.maximum(base, 6 * s)[:, :, None], 0, 2)
        return (np.clip(out, 0, 1) * 255 + .5).astype(np.uint8)

    def _strength(self, D, V, x, y):
        """Az égitest fénye egy lépésben, a lépés zajához mérhető egységben: fény / zaj a jel/zaj."""
        s, got = self.fwhm / 2.3548, []
        r = int(np.ceil(3 * s))
        yy, xx = np.mgrid[-r:r + 1, -r:r + 1]
        psf = np.exp(-(xx ** 2 + yy ** 2) / (2 * s * s)).astype(np.float32)
        psf /= psf.sum()
        for i in range(len(x)):
            a, b = int(round(x[i])), int(round(y[i]))
            if r <= a < self.n - r and r <= b < self.n - r and V[i, b, a] > 0:
                z = cv2.filter2D(D[i] @ LUMA, -1, psf)
                ok = V[i] > .3 * np.percentile(V[i], 80)
                got.append(float(z[b - 1:b + 2, a - 1:a + 2].mean()) / (_rob(z[ok]) + 1e-12) * (_rob((D[i] @ LUMA)[ok]) + 1e-12))
        return max(float(np.median(got)) if got else 0.0, 0.0) + 1e-12

    def save(self, path):
        """A kész lépések fájlba; visszaadja, amit a projekt megjegyez róla. None, ha túl kevés kép látja ezt a részt."""
        if len(self.t) < LEAST:
            return None
        img, took = self.frames()
        x, y = self.at(self.t)
        data = dict(kep=img, hely=np.stack([x, y], 1), ido=np.array(self.t), kor=np.array(2.6 * self.fwhm))
        tmp = path[:-4] + ".tmp.npz"
        np.savez_compressed(tmp, **data)
        fajlok.replace(tmp, path)
        small = cv2.resize(_draw(data, len(img) // 2), (360, 360), interpolation=cv2.INTER_AREA)
        return dict(fajl=os.path.basename(path), lepes=len(img), egyben=took,
                    boritek="data:image/jpeg;base64," + base64.b64encode(cv2.imencode(".jpg", small, [cv2.IMWRITE_JPEG_QUALITY, 88])[1]).decode())


# ---- a videó képei ----

def _draw(data, i):
    k = SIDE / data["kep"].shape[1]
    img = cv2.resize(data["kep"][i], (SIDE, SIDE), interpolation=cv2.INTER_CUBIC)[:, :, ::-1].copy()
    way = (data["hely"] + .5) * k - .5
    (x0, y0), (x, y), r = way[0], way[i], float(data["kor"]) * k
    far = float(np.hypot(x - x0, y - y0))
    if far > r + 4:  # a megtett út, a karikáig
        end, over = (x + (x0 - x) * r / far, y + (y0 - y) * r / far), img.copy()
        cv2.line(over, (round(x0 * 16), round(y0 * 16)), (round(end[0] * 16), round(end[1] * 16)), YELLOW, 2, cv2.LINE_AA, 4)
        img = cv2.addWeighted(over, .5, img, .5, 0)
    cv2.circle(img, (round(x * 16), round(y * 16)), round(r * 16), YELLOW, 2, cv2.LINE_AA, 4)
    return img


@functools.lru_cache(1)
def _font():
    return cv2.FontFace("sans")


def _text(img, text, xy, size):
    for d, c in ((2, (0, 0, 0)), (0, (255, 255, 255))):
        cv2.putText(img, text, (xy[0] + d, xy[1] + d), c, _font(), size, 600)


def film(source, path, title, lang="hu", minutes=0):
    """source: a save() fájlja; title: a bal felső felirat; minutes: a helyi idő eltérése a világidőtől."""
    with np.load(source) as f:
        data = {k: f[k] for k in f.files}
    n = len(data["kep"])
    each = max(2, round(4.6 * FPS / n))

    def play():
        for i in range(n):
            img = _draw(data, i)
            _text(img, title, (36, 66), 40)
            when = datetime.fromtimestamp(float(data["ido"][i]) * 3600, timezone.utc) + timedelta(minutes=minutes)
            _text(img, when.strftime(DATES[lang] + "  %H:%M"), (36, SIDE - 40), 34)
            yield img, each if i + 1 < n else FPS

    encode(path, play(), (SIDE, SIDE), loops=3)
