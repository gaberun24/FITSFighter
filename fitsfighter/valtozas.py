"""Változásfigyelő: mi jelent meg vagy lett fényesebb az egyik éjszakán a többihez képest (szupernóva, változócsillag),
és mi mozdult el az adagok között (lassú kisbolygó, üstökös)."""
import base64
import json
import os

import cv2
import numpy as np

from . import fajlok, platesolve, retegek, stack
from .meresek import _rob, aperture

VERSION = 1


def _picture(parts, box):
    """Részstackek összege egy kivágáson, fényességként, eredeti képpontméretben: (kép, súly)."""
    x0, y0, w, h, z = box
    S, W = np.zeros((h, w), np.float32), np.zeros((h, w), np.float32)
    for f in parts:
        p = stack.load_part(f)
        a, b = max(0, p["x0"] - x0), max(0, p["y0"] - y0)
        c, d = min(w, p["x0"] + p["S"].shape[1] - x0), min(h, p["y0"] + p["S"].shape[0] - y0)
        if c <= a or d <= b:
            continue
        cut = np.s_[b + y0 - p["y0"]:d + y0 - p["y0"], a + x0 - p["x0"]:c + x0 - p["x0"]]
        grey = lambda q: q[:, :, 0] if q.shape[2] == 1 else q @ retegek.WEIGHTS
        S[b:d, a:c] += grey(p["S"][cut])
        W[b:d, a:c] += grey(np.maximum(p["W"][cut], 0))
    if z > 1:
        S, W = (cv2.resize(q, (w // z, h // z), interpolation=cv2.INTER_AREA) for q in (S, W))
    return S, W


def _ready(S, W):
    top = float(np.percentile(W, 95)) or 1.0
    ok = W > .3 * top
    img = np.where(W > .02 * top, S / np.maximum(W, 1e-12), 0).astype(np.float32)
    med = float(np.median(img[ok])) if ok.any() else 0.0
    img = np.where(ok, img - med, 0)
    # a háttér lassú változása: a fényes részek levágva
    s = _rob(img[ok][::7]) if ok.any() else 1.0
    low = cv2.GaussianBlur(np.clip(img, -4 * s, 4 * s), (0, 0), 24) / np.maximum(cv2.GaussianBlur(ok.astype(np.float32), (0, 0), 24), .05)
    return np.where(ok, img - low, 0).astype(np.float32), ok, np.clip(W / top, 0, 1)


def _fwhm(img, xy):
    out = []
    for x, y in np.round(xy).astype(int):
        c = img[y - 7:y + 8, x - 7:x + 8]
        if c.shape != (15, 15) or c[7, 7] <= 0:
            continue
        c = cv2.resize(c - np.median(np.r_[c[0], c[-1], c[:, 0], c[:, -1]]), None, fx=5, fy=5, interpolation=cv2.INTER_CUBIC)
        n, lab = cv2.connectedComponents((c > c.max() / 2).astype(np.uint8))
        out.append(2 * np.sqrt((lab == lab[37, 37]).sum() / np.pi) / 5)
    return float(np.median(out)) if out else 3.0


def difference(a, b, xy, fwhm):
    """a - b egyforma fényességre és élességre hozva. Visszaad: (különbség, zajtérkép, közös rész, a fényszorzója)."""
    (A, oa, ca), (B, ob, cb) = a, b
    ok = cv2.erode((oa & ob).astype(np.uint8), np.ones((9, 9), np.uint8)) > 0
    r = 1.3 * fwhm
    fa, fb = aperture(A, xy, r), aperture(B, xy, r)
    good = np.isfinite(fa) & np.isfinite(fb) & (fa > 0) & (fb > 0)
    if good.sum() < 8:
        return None
    ratio = fb[good] / fa[good]
    k = float(np.median(ratio[np.abs(ratio / np.median(ratio) - 1) < .3]))
    A = A * k
    wa, wb = _fwhm(A, xy), _fwhm(B, xy)
    s = np.sqrt(abs(wa ** 2 - wb ** 2)) / 2.3548
    if s > .25:
        if wa < wb:
            A = cv2.GaussianBlur(A, (0, 0), s)
        else:
            B = cv2.GaussianBlur(B, (0, 0), s)
    D = A - B
    light = cv2.GaussianBlur(np.maximum(B, 0), (0, 0), 1.5)
    dark = ok & (light < 3 * _rob(B[ok][::5]))
    base = _rob(D[dark][::3]) if dark.sum() > 500 else _rob(D[ok])
    # a fényes helyeken az igazítás kis hibája is nagy különbség, ezért ott arányosan több kell
    slope = np.maximum(cv2.dilate(light, np.ones((5, 5), np.uint8)) - cv2.erode(light, np.ones((5, 5), np.uint8)), 0)
    noise = np.sqrt(base ** 2 * (.5 / np.clip(ca, .1, 1) + .5 / np.clip(cb, .1, 1)) + (.05 * light) ** 2 + (.12 * slope) ** 2)
    # a kiégett vagy majdnem kiégett csillagok fényessége és alakja nem mérhető
    burnt = cv2.dilate((np.maximum(A, B) > .25 * max(float(A[ok].max()), float(B[ok].max()), 1e-9)).astype(np.uint8), retegek._ellipse(5 * fwhm)) > 0
    return D, noise.astype(np.float32), ok & ~burnt, k


def detect(D, noise, ok, fwhm, limit=6.0, most=60):
    """Csillag alakú többletfények: [(x, y, jel/zaj)]. Az illesztési hiba kettős (világos és sötét) nyoma kiesik."""
    s = fwhm / 2.3548
    q = cv2.GaussianBlur(D / noise, (0, 0), s)
    unit = _rob(q[ok][::3]) or 1.0
    q = np.where(ok, q / unit, 0)
    peak = (q > limit) & (q >= cv2.dilate(q, retegek._ellipse(2 * fwhm)))
    ys, xs = np.nonzero(peak)
    out = []
    n = int(np.ceil(1.6 * fwhm))
    for i in np.argsort(-q[ys, xs])[:most * 3]:
        x, y = int(xs[i]), int(ys[i])
        c, d = q[y - n:y + n + 1, x - n:x + n + 1], D[y - n:y + n + 1, x - n:x + n + 1]
        if c.shape != (2 * n + 1, 2 * n + 1) or c.min() < -.45 * c.max():
            continue
        top = cv2.GaussianBlur(d, (0, 0), .7)
        half = top > .5 * top[n - 1:n + 2, n - 1:n + 2].max()
        m, lab = cv2.connectedComponents(half.astype(np.uint8))
        size = 2 * np.sqrt((lab == lab[n, n]).sum() / np.pi) if half[n, n] else 0
        if .55 * fwhm < size < 2.1 * fwhm:
            w = np.maximum(d, 0) * (np.hypot(*np.mgrid[-n:n + 1, -n:n + 1]) < fwhm)
            gy, gx = np.mgrid[-n:n + 1, -n:n + 1]
            out.append((x + float((w * gx).sum() / max(w.sum(), 1e-9)), y + float((w * gy).sum() / max(w.sum(), 1e-9)), float(q[y, x])))
        if len(out) >= most:
            break
    return out


def link(found, times, fwhm, least=4):
    """Egyenes mentén, egyenletesen mozgó pontok az adagok között. found: adagonként [(x, y, jel/zaj)]."""
    tracks, used = [], set()
    n = len(found)
    for i in range(n):
        for j in range(i + 2, n):
            for a, p in enumerate(found[i]):
                for b, q in enumerate(found[j]):
                    if (i, a) in used or (j, b) in used:
                        continue
                    v = np.array([q[0] - p[0], q[1] - p[1]]) / (times[j] - times[i])
                    if np.hypot(*v) * (times[-1] - times[0]) < 2.5 * fwhm:
                        continue
                    hit = []
                    for k in range(n):
                        at = np.array(p[:2]) + v * (times[k] - times[i])
                        near = [(np.hypot(c[0] - at[0], c[1] - at[1]), m) for m, c in enumerate(found[k]) if (k, m) not in used]
                        if near and min(near)[0] < .7 * fwhm:
                            hit.append((k, min(near)[1]))
                    if len(hit) >= max(least, .6 * n):
                        used.update(hit)
                        tracks.append(dict(hol=[[times[k], *found[k][m][:2]] for k, m in hit], jel=float(np.mean([found[k][m][2] for k, m in hit])), v=v.tolist()))
    return tracks


def _stamp(pics, x, y, side=22, zoom=5):
    """Három kis kép egymás mellett: az éjszaka, a többi, és a különbségük."""
    out = []
    for img, s in pics:
        c = cv2.getRectSubPix(img, (2 * side + 1, 2 * side + 1), (float(x), float(y)))
        out.append(cv2.resize(np.clip((np.arcsinh(c / (2.5 * s)) + 1) / 5, 0, 1), None, fx=zoom, fy=zoom, interpolation=cv2.INTER_CUBIC))
    row = (np.clip(np.hstack([np.pad(q, ((0, 0), (0, 6)), constant_values=1) for q in out])[:, :-6], 0, 1) * 255).astype(np.uint8)
    return "data:image/jpeg;base64," + base64.b64encode(cv2.imencode(".jpg", row, [cv2.IMWRITE_JPEG_QUALITY, 88])[1]).decode()


def _strip(pics, x, y, s, side, most=6):
    """Ugyanaz a hely egymás utáni adagokon: a mozgó pont vándorlása a csillagok között."""
    out = []
    for img in pics[::max(1, -(-len(pics) // most))]:
        c = cv2.GaussianBlur(cv2.getRectSubPix(img, (2 * side + 1, 2 * side + 1), (float(x), float(y))), (0, 0), .7)
        out.append(np.pad(cv2.resize(np.clip((np.arcsinh(c / (4 * s)) + 1) / 4.5, 0, 1), (190, 190), interpolation=cv2.INTER_CUBIC), ((0, 0), (0, 5)), constant_values=1))
    row = (np.clip(np.hstack(out)[:, :-5], 0, 1) * 255).astype(np.uint8)
    return "data:image/jpeg;base64," + base64.b64encode(cv2.imencode(".jpg", row, [cv2.IMWRITE_JPEG_QUALITY, 88])[1]).decode()


def analyse(folder, parts, box, fwhm, wcs=None, cat=None, zero=None, tick=None):
    """parts: [(fájl, másodperc fény, éjszaka, időpont napokban)] időrendben; box: (x0, y0, szélesség, magasság, lépték)
    a közös rácson; wcs a kivágásé, eredeti képpontokban. Eredmény: valtozas.json."""
    tick = tick or (lambda *_: None)
    z = box[4]
    nights = sorted({p[2] for p in parts})
    tick("változások keresése", 0, len(parts))
    single = [_picture([p[0]], box) for p in parts]
    S, W = sum(s for s, _ in single), sum(w for _, w in single)
    whole = _ready(S, W)
    fwhm = fwhm / z if z > 1 else fwhm
    noise = _rob(whole[0][whole[1]][::5])
    seen = retegek.find_stars(whole[0], noise, fwhm)
    xy = seen[np.argsort(-seen[:, 2])][5:200, :2] if len(seen) else np.zeros((0, 2))
    out = dict(verzio=VERSION, ejszakak=len(nights), uj=[], mozog=[], osszevetheto=False)
    h, w = whole[0].shape

    def place(x, y):
        spot = dict(x=round((x + .5) * z - .5, 1), y=round((y + .5) * z - .5, 1))
        if wcs:
            ra, dec = platesolve.to_sky(wcs, spot["x"], spot["y"])
            spot.update(ra=float(ra), dec=float(dec))
            if cat is not None and len(cat):
                d = np.hypot((cat[:, 0] - spot["ra"]) * np.cos(np.radians(spot["dec"])), cat[:, 1] - spot["dec"]) * 3600
                if d.min() < 8:
                    spot["csillag"] = round(float(cat[d.argmin(), 2]), 1)
        return spot

    if len(nights) > 1 and len(xy) >= 8:
        out["osszevetheto"] = True
        for night in nights:
            tick("változások keresése", 0, 0)
            mine = [i for i, p in enumerate(parts) if p[2] == night]
            a = _ready(sum(single[i][0] for i in mine), sum(single[i][1] for i in mine))
            rest = [i for i in range(len(parts)) if i not in mine]
            b = _ready(sum(single[i][0] for i in rest), sum(single[i][1] for i in rest))
            got = difference(a, b, xy, fwhm)
            if got is None:
                continue
            D, sig, ok, k = got
            halves = []
            if len(mine) >= 2:  # valódi forrás az éjszaka mindkét felében ott van
                for part in (mine[:len(mine) // 2], mine[len(mine) // 2:]):
                    q = difference(_ready(sum(single[i][0] for i in part), sum(single[i][1] for i in part)), b, xy, fwhm)
                    halves.append(None if q is None else cv2.GaussianBlur(q[0] / q[1], (0, 0), fwhm / 2.3548) / (_rob(cv2.GaussianBlur(q[0] / q[1], (0, 0), fwhm / 2.3548)[q[2]][::3]) or 1))
            for x, y, snr in detect(D, sig, ok, fwhm):
                if place(x, y).get("csillag", 99) < 10:  # a nagyon fényes csillagok sosem mérhetők jól
                    continue
                if any(q is not None and q[int(round(y)), int(round(x))] < 2.5 for q in halves):
                    continue
                f = aperture(D, np.array([[x, y]]), 1.1 * fwhm)[0]
                item = dict(place(x, y), nap=night, jel=round(snr, 1), kep=_stamp([(a[0] * k, noise * 2), (b[0], noise * 2), (D, noise * 2)], x, y))
                if zero and f > 0:
                    item["mag"] = round(zero - 2.5 * float(np.log10(f)), 1)
                out["uj"].append(item)
        out["uj"] = sorted(out["uj"], key=lambda q: -q["jel"])[:20]

    for night in nights:  # mozgás egy éjszakán belül, az adagok között
        mine = [i for i, p in enumerate(parts) if p[2] == night]
        if len(mine) < 4 or len(xy) < 8:
            continue
        found = []
        for n, i in enumerate(mine):
            tick("mozgó égitestek keresése", n, len(mine))
            got = difference(_ready(*single[i]), _ready(S - single[i][0], W - single[i][1]), xy, fwhm)
            found.append([] if got is None else detect(*got[:3], fwhm, limit=4.5, most=40))
        t = [parts[i][3] for i in mine]
        for m in link(found, t, fwhm):
            first, last = m["hol"][0], m["hol"][-1]
            f = [v for v in (aperture(_ready(*single[mine[t.index(q[0])]])[0], np.array([q[1:]]), 1.1 * fwhm)[0] for q in m["hol"]) if np.isfinite(v) and v > 0]
            speed = float(np.hypot(*m["v"])) * z * (platesolve.pixel_scale(wcs) if wcs else 1) / 1440
            mid = np.mean([q[1:] for q in m["hol"]], 0)
            side = int(np.clip(np.hypot(last[1] - first[1], last[2] - first[2]) * .75 + 10, 22, 70))
            out["mozog"].append(dict(place(first[1], first[2]), nap=night, kep=_strip([_ready(*single[i])[0] for i in mine], *mid, noise * np.sqrt(len(parts)) * .5, side), jel=round(m["jel"], 1), db=len(m["hol"]), sebesseg=round(speed, 3),
                                     ut=[[round((a + .5) * z - .5, 1) for a in q[1:]] for q in m["hol"]],
                                     idok=[round(q[0], 5) for q in m["hol"]], **({"mag": round(zero - 2.5 * float(np.log10(np.median(f))), 1)} if zero and f else {})))
    tmp = os.path.join(folder, "valtozas.json.tmp")
    with open(tmp, "w") as f:
        json.dump(out, f)
    fajlok.replace(tmp, os.path.join(folder, "valtozas.json"))
    return out
