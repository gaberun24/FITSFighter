"""Külön csillagréteg: a csillagok a nyújtás előtti képből, kivonással válnak le, saját nyújtást kapnak, és a kész ködre
képernyős keveréssel kerülnek vissza. Így a köd fényei és színei nem hizlalják a csillagokat. Kérésre a csillagok
újra is rajzolhatók, kereken: a bemozdult, kómás vagy hibásan vezetett képek is rendbe jönnek tőle."""
import cv2
import numpy as np

from . import retegek

W = retegek.WEIGHTS
BETA = 3.0  # a rajzolt csillagok Moffat-profiljának kitevője


def _moffat(size, fwhm, cx=0.0, cy=0.0):
    a = fwhm / (2 * np.sqrt(2 ** (1 / BETA) - 1))
    y, x = np.mgrid[-size:size + 1, -size:size + 1].astype(np.float32)
    return (1 + ((x - cx) ** 2 + (y - cy) ** 2) / a ** 2) ** -BETA


def _at(img, xy):
    """Az értékek törtpixeles helyeken; img (H, W) vagy (H, W, 3)."""
    return cv2.remap(img, xy[:, 0].astype(np.float32).reshape(-1, 1), xy[:, 1].astype(np.float32).reshape(-1, 1), cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)[:, 0]


def shape(img, base, meta):
    """A csillagok mért alakja: dict(minta=összege 1, rovid, hosszu, szog). Sok magányos, ki nem égett csillag képének mediánja, ezért
    a bemozdulás és a kóma is benne van. Ha kevés a csillag, szabályos kör."""
    fwhm, noise = meta["fwhm"], meta["zaj"] * .62
    light = (img - base) @ W
    stars = retegek.find_stars(img @ W, noise, fwhm, meta["top"])
    half = int(np.ceil(3.2 * fwhm)) + 1
    h, w = light.shape
    stamps = []
    if len(stars) > 5:
        xy = stars[:, :2].astype(int)
        peak, hot = light[xy[:, 1], xy[:, 0]], img.max(2)[xy[:, 1], xy[:, 0]]
        good = (hot < .6 * meta["top"]) & (peak > 25 * noise) & (xy[:, 0] > half + 1) & (xy[:, 0] < w - half - 2) & (xy[:, 1] > half + 1) & (xy[:, 1] < h - half - 2)
        for i in np.nonzero(good)[0][np.argsort(-peak[good])][:400]:
            x, y = xy[i]
            d = np.hypot(*(xy - (x, y)).T)
            if ((d > 0) & (d < 2 * half) & (peak > .05 * peak[i])).any():
                continue
            s = light[y - half:y + half + 1, x - half:x + half + 1]
            q = np.maximum(s, 0) * (s > .5 * s.max())
            gy, gx = np.mgrid[-half:half + 1, -half:half + 1]
            cx, cy = float((q * gx).sum() / q.sum()), float((q * gy).sum() / q.sum())
            if max(abs(cx), abs(cy)) > fwhm:
                continue
            s = cv2.warpAffine(s, np.float32([[1, 0, -cx], [0, 1, -cy]]), s.shape[::-1], flags=cv2.INTER_CUBIC)
            stamps.append(s / s.sum())
            if len(stamps) >= 80:
                break
    if len(stamps) >= 5:
        p = np.maximum(np.median(stamps, 0), 0).astype(np.float32)
        y, x = np.mgrid[-half:half + 1, -half:half + 1]
        p *= np.clip((half - np.hypot(x, y)) / 2, 0, 1)
    else:
        p = _moffat(half, fwhm)
    p /= p.sum()
    big = cv2.resize(p, None, fx=6, fy=6, interpolation=cv2.INTER_CUBIC)
    y, x = np.nonzero(big > .5 * big.max())
    val, vec = np.linalg.eigh(np.cov(np.stack([x, y]) / 6))
    short, long = (4 * np.sqrt(max(v, .05)) for v in val)
    return dict(minta=p.astype(np.float32), rovid=float(short), hosszu=float(max(long, short)), szog=float(np.degrees(np.arctan2(vec[1, 1], vec[0, 1]))))


def _ellipse(a, b, angle):
    """Elforgatott ellipszis félig-tengelyekkel, maszknak."""
    n = int(np.ceil(max(a, b))) + 1
    m = np.zeros((2 * n + 1, 2 * n + 1), np.uint8)
    cv2.ellipse(m, (n, n), (max(1, round(a)), max(1, round(b))), angle, 0, 360, 1, -1)
    return m


def faint(base, empty, psf):
    """A csillagtalan képen maradt halvány csillagok közepe (H, W), 1 a csúcsuknál. A mért csillagalakot keresi; ahol a környék maga is
    egyenetlen (galaxiskar, ködszál), ott csak az számít csillagnak, ami onnan is kiugrik."""
    lum = base @ W
    lum = np.where(empty, np.float32(np.median(lum[~empty][::7])) if (~empty).any() else 0, lum).astype(np.float32)
    p, n = psf["minta"], psf["minta"].shape[0] // 2
    k = min(n, int(np.ceil(1.4 * psf["hosszu"])) + 1)
    y, x = np.mgrid[-k:k + 1, -k:k + 1]
    disc = np.hypot(x, y) <= k + .3

    def kernel(q):
        q = np.where(disc, q - q[disc].mean(), 0)
        return (q / np.sqrt((q ** 2).sum())).astype(np.float32)

    point = p[n - k:n + k + 1, n - k:n + k + 1]
    wide = cv2.warpAffine(p, np.float32([[1.9, 0, -.9 * n], [0, 1.9, -.9 * n]]), p.shape[::-1], flags=cv2.INTER_LINEAR)[n - k:n + k + 1, n - k:n + k + 1]
    a, b = kernel(point), kernel(wide)
    d = cv2.filter2D(lum, -1, a, borderType=cv2.BORDER_REFLECT_101)
    ok = cv2.erode((~empty).astype(np.uint8), np.ones((2 * k + 1, 2 * k + 1), np.uint8)) > 0
    if not ok.any():
        return np.zeros(lum.shape, np.uint8)
    s = 1.4826 * float(np.median(np.abs(d[ok][::5]))) + 1e-12
    near = np.sqrt(cv2.GaussianBlur(np.minimum(np.abs(d), 40 * s) ** 2, (0, 0), 3 * psf["hosszu"]))
    foot = (point > .4 * point.max()).astype(np.uint8)
    hit = ok & (d > 4 * np.maximum(near, .8 * s)) & (d >= cv2.dilate(d, cv2.dilate(foot, np.ones((3, 3), np.uint8))))
    # a csomó szélesebb a csillagnál: a szélesebb mintára aránylag erősebben felel
    e = cv2.filter2D(lum, -1, b, borderType=cv2.BORDER_REFLECT_101)
    hit &= e < (float((point * b).sum() / (point * a).sum()) + .12) * d + 1.5 * s
    return hit.astype(np.uint8)


RINGS = 14  # ennyi gyűrűben méri az udvart


def starlike(light, fwhm, zaj, bright=np.inf, widest=.95, longest=1.35):
    """Csillag-e, amit a háló levett: képpontonként (csillag, csomó) arány, 0..1. light: a levett fény, lineáris fényesség.
    A csúcsok alakja dönt. A levett csillag szélessége a mért csillagméret 0,76-1,0-szerese, a galaxisok csillagbölcsőié szinte mindig több.
    bright: ami ennél fényesebb, az mindenképp csillag, mert a kiégett mag lapos és széles."""
    r = int(2.2 * fwhm) + 2
    u = np.arange(-r, r + 1, dtype=np.float32)
    g = np.exp(-u * u / (2 * (.75 * fwhm) ** 2))
    d = np.maximum(light, 0).astype(np.float32)
    c = lambda a, b: cv2.sepFilter2D(d, cv2.CV_32F, a, b, borderType=cv2.BORDER_CONSTANT)
    t = c(g, g) + np.float32(1e-9)  # a súlyozott nyomatékok minden képpont körül
    mx, my = c(u * g, g) / t, c(g, u * g) / t
    a, b, k = c(u * u * g, g) / t - mx * mx, c(g, u * u * g) / t - my * my, c(u * g, u * g) / t - mx * my
    mean, dev = (a + b) / 2, np.sqrt(np.maximum(((a - b) / 2) ** 2 + k * k, 0))
    wide, long = 2.3548 * np.sqrt(np.maximum(mean, 0)) / fwhm, np.sqrt((mean + dev) / np.maximum(mean - dev, 1e-3))
    y = cv2.GaussianBlur(d, (0, 0), max(.6, .3 * fwhm))
    n = 2 * round(.6 * fwhm) + 1
    top = (y >= cv2.dilate(y, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (n, n)))) & (y > .7 * zaj)
    loose = .15 * zaj / np.maximum(y, .5 * zaj)  # a halvány csillagot a zaj szélesebbnek és elnyúltabbnak mutatja
    good = top & ((wide < widest + loose) & (long < longest + loose) | (y > bright))
    reach = lambda q: cv2.GaussianBlur(np.where(q, y, 0).astype(np.float32), (0, 0), fwhm) + .03 * cv2.GaussianBlur(np.where(q, y, 0).astype(np.float32), (0, 0), 3 * fwhm)
    star, knot = reach(good), reach(top & ~good)
    total = star + knot
    ok = total > 1e-5 * zaj
    return np.where(ok, star / (total + 1e-9), 0).astype(np.float32), np.where(ok, knot / (total + 1e-9), 0).astype(np.float32)


def steep(img, disc, fwhm, share=.08):
    """Csillag módjára, gyorsan fogy-e a fény a korong csúcsától kifelé: négy csillagméretnyire már alig marad belőle."""
    ys, xs = np.nonzero(disc)
    m = int(5 * fwhm) + 2
    a, b, c, d = max(0, ys.min() - m), ys.max() + m, max(0, xs.min() - m), xs.max() + m
    y = cv2.GaussianBlur((img[a:b, c:d] @ W).astype(np.float32), (0, 0), 1.0)
    v, u = np.unravel_index(np.where(disc[a:b, c:d], y, -np.inf).argmax(), y.shape)
    r = np.hypot(np.arange(y.shape[0])[:, None] - v, np.arange(y.shape[1])[None] - u)
    ring = y[(r > 3.5 * fwhm) & (r < 4.5 * fwhm)]
    return bool(len(ring) and np.median(ring) < share * y[v, u])


def glare(light, fwhm, bright):
    """A nagyon fényes csillagok udvarának helye, 0..1: minél nagyobb a kiégett mag, annál messzebbre ér."""
    h, w = light.shape
    out = np.zeros((h, w), np.float32)
    n, _, box, mid = cv2.connectedComponentsWithStats((light > bright).astype(np.uint8))
    for i in range(1, n):
        x, y = mid[i]
        far = max(9 * fwhm, 4 * np.sqrt(box[i, cv2.CC_STAT_AREA] / np.pi) + 5 * fwhm)
        a, b, c, d = max(0, int(y - far)), min(h, int(y + far) + 2), max(0, int(x - far)), min(w, int(x + far) + 2)
        r = np.hypot(np.arange(a, b, dtype=np.float32)[:, None] - np.float32(y), np.arange(c, d, dtype=np.float32)[None] - np.float32(x))
        out[a:b, c:d] = np.maximum(out[a:b, c:d], np.clip((far - r) / (.35 * far), 0, 1))
    return out


def glows(pick, stars, meta, size):
    """A fényes csillagok fényudvara, ami a csillag levétele után is ott maradna: (n, 2 + 13·RINGS) tömb: x, y, majd gyűrűnként a sugár és
    negyedenként a három szín fénye. Az udvar sokkal halványabb a zajnál, de a nyújtás és a háttér simítása karikát csinálna belőle. Negyedenként mér, és a
    két sötétebbhez igazodik: az udvar körben ott van, egy galaxiskar vagy ködszál nem. A reflexiós köd viszont ugyanilyen: ott ki kell kapcsolni.
    pick(a, b, c, d): (kép, üres) a teljes méretű kép a:b soraiból és c:d oszlopaiból; stars: (x, y) ugyanezen; size: (magasság, szélesség)."""
    h, w = size
    out = []
    for x, y in stars:
        half = int(min(40 * meta["fwhm"], 420))
        a, b, c, d = max(0, int(y) - half), min(h, int(y) + half + 1), max(0, int(x) - half), min(w, int(x) + half + 1)
        img, empty = pick(a, b, c, d)
        lum = img @ W
        near = retegek.find_stars(lum, meta["zaj"] * .62, meta["fwhm"], meta["top"])
        off = np.hypot(near[:, 0] + c - x, near[:, 1] + a - y) if len(near) else np.array([99.])
        if off.min() > 3 * meta["fwhm"]:
            continue
        u, v, r = near[off.argmin()]
        far = min(9 * r, half)
        base, mask = retegek.split(img, meta)
        dim(base, [s for s in out if np.hypot(s[0] - x, s[1] - y) < half + s[-13] * 1.2], a, c)  # a szomszédok udvara már megvan, ne számítson kétszer
        gy, gx = np.ogrid[:b - a, :d - c]
        gy, gx = gy - v, gx - u
        dist = np.hypot(gy, gx)
        use = (mask == 0) & ~empty & (dist >= r) & (dist < far)
        if use.sum() < 200:
            continue
        edges = np.geomspace(r, far, RINGS + 1)
        cut, ring = base[use], np.digitize(dist[use], edges) - 1
        part = (np.broadcast_to(gx > 0, dist.shape) * 2 + np.broadcast_to(gy > 0, dist.shape))[use]
        seen = np.full((RINGS, 4, 3), np.nan, np.float32)
        for i in range(RINGS):
            for q in range(4):
                s = cut[(ring == i) & (part == q)]
                if len(s) >= 25:
                    seen[i, q] = np.median(s, 0)
        sides = [q for q in range(4) if np.isfinite(seen[:, q, 0]).sum() > .6 * RINGS and np.isfinite(seen[-2:, q, 0]).any()]
        if len(sides) < 2:
            continue
        light = np.stack([seen[:, q] - np.nanmean(seen[-2:, q], 0) for q in sides], 1)  # minden negyed a saját hátteréhez mérve
        tone = np.nan_to_num(light @ W, nan=np.inf)
        known = np.isfinite(tone).sum(1) >= 2
        if known.sum() < .6 * RINGS:
            continue
        low = np.take_along_axis(light, np.argsort(tone, 1)[:, :2, None], 1)[known].mean(1)
        fill = lambda v, ok: np.stack([np.interp(np.arange(RINGS), np.nonzero(ok)[0], v[:, k]) for k in range(3)], 1)  # a korong alatti gyűrűk a legbelső mértet kapják
        fall = lambda v: np.minimum.accumulate(np.maximum(v, 0), 0)  # kifelé csak halványodhat
        level = fall(fill(low, known))
        t, first = level @ W, int(np.nonzero(known)[0][0])
        if t[min(first + 3, RINGS - 1)] > .62 * t[0]:  # az udvar kifelé gyorsan fogy; ami nem, az köd vagy galaxis
            continue
        if t[0] < .1 * meta["zaj"] or (t[:5] > .05 * meta["zaj"]).sum() < 3:
            continue
        # a galaxis magja körül a korong fénye sokkal erősebb a csillag udvaránál; a kiégett csillagnál ezt nem lehet tudni
        peak = float(lum[max(0, int(v) - 2):int(v) + 3, max(0, int(u) - 2):int(u) + 3].max() - np.median(cut @ W))
        if img[max(0, int(v) - 2):int(v) + 3, max(0, int(u) - 2):int(u) + 3].max() < .8 * meta["top"] and t[0] > .012 * peak:
            continue
        mids = np.sqrt(edges[1:] * edges[:-1])
        around = np.repeat(level[:, None], 4, 1)
        for i, q in enumerate(sides):  # az udvar lehet féloldalas, de legfeljebb ennyivel erősebb a sötétebb oldalaknál
            ok = np.isfinite(light[:, i, 0])
            around[:, q] = np.minimum(fall(fill(light[ok, i], ok)), 2 * level)
        around *= np.clip(1.25 - mids / far, 0, 1)[:, None, None]
        out.append(np.r_[u + c, v + a, np.c_[mids, around.reshape(RINGS, 12)].ravel()])
    return np.array(out).reshape(-1, 2 + 13 * RINGS)


def dim(base, spots, top=0, left=0):
    """Az udvarok levonása helyben. top, left: a kivágás kezdete a teljes képen."""
    h, w = base.shape[:2]
    for s in spots:
        x, y, p = s[0] - left, s[1] - top, s[2:].reshape(RINGS, 13)
        far = int(np.ceil(p[-1, 0] * 1.15))
        a, b, c, d = max(0, int(y) - far), min(h, int(y) + far + 1), max(0, int(x) - far), min(w, int(x) + far + 1)
        if a >= b or c >= d:
            continue
        gy, gx = np.arange(a, b)[:, None] - y, np.arange(c, d)[None] - x
        dist = np.hypot(gy, gx)
        right, down = (np.clip(.5 + .8 * g / np.maximum(dist, 1e-6), 0, 1) for g in (gx, gy))  # a negyedek között simán vált
        for q in range(4):
            part = (right if q > 1 else 1 - right) * (down if q % 2 else 1 - down)
            for k in range(3):
                base[a:b, c:d, k] -= (part * np.interp(dist, np.r_[p[:, 0], far], np.r_[p[:, 1 + 3 * q + k], 0])).astype(np.float32)
    return base


def clean(img, base, mask, empty, meta, psf, top=0, spare=None):
    """A csillagtalan kép a halvány csillagok nélkül is, és a helyük. mask: a már levett csillagok korongjai; ezeket is újratölti, mert a
    zaj sötét pontjai ott maradtak. None: a korongokhoz nem nyúl (a háló rajzolta meg őket). spare: itt galaxiscsomó van, nem halvány csillag."""
    hit = faint(base, empty, psf)
    if spare is not None:
        hit = np.where(spare, 0, hit).astype(hit.dtype)
    spot = cv2.dilate(hit, _ellipse(.5 * psf["hosszu"] + .9 * psf["rovid"], 1.3 * psf["rovid"], psf["szog"]))
    if mask is not None:
        spot |= mask
    if not spot.any():
        return base, hit
    new = retegek.fill(base, spot)
    # ahol a simított kép is sötétebb a kitöltésnél, ott valódi sötét sáv van, nem zaj
    low = cv2.GaussianBlur(img if mask is not None else base, (0, 0), max(1.0, .8 * psf["rovid"]))
    new = np.minimum(new, low + np.float32(.7 * meta["zaj"])) + retegek._grain(img.shape, top) * np.float32(meta["zaj"] * .75)
    return np.where(spot[:, :, None] > 0, new, base).astype(np.float32), hit


# ---- a csillagréteg fénye: lineáris, a kép legfényesebb pontja az 1 ----

def _cap(x):
    """Ami 1 fölé megy, az minél fényesebb, annál inkább fehér: a fényes csillagnak fehér magja és színes széle lesz."""
    m = np.maximum(x.max(2, keepdims=True), 1)
    return x / m + (1 - x / m) * (1 - 1 / m)


def layer(full, base, meta, psf):
    """A csillagok fénye (H, W, 3), saját zajszűréssel. A korongokban ott a nyers zaj is, és a kisimított háttéren karikának látszana:
    ami nem emelkedik ki belőle, az kimarad, a csillag halvány széle pedig a környezetéből kap sima fényt és színt. A fényes részéhez nem nyúl."""
    s = ((full - base) / np.float32(meta["top"])).astype(np.float32)
    noise = meta["zaj"] * .62 / meta["top"]
    lum = s @ W
    soft = cv2.GaussianBlur(lum, (0, 0), max(.5, psf["rovid"] * .26))
    ramp = lambda a, b: np.clip((soft / noise - a) / (b - a), 0, 1)
    light = soft + (lum - soft) * ramp(5, 20)
    wide = cv2.GaussianBlur(s, (0, 0), max(.8, .8 * psf["rovid"]))
    color = np.clip(wide / np.maximum(wide @ W, .3 * noise)[:, :, None], 0, 3)
    own = np.clip(s / np.maximum(lum, .3 * noise)[:, :, None], 0, 3)
    color += (own - color) * ramp(20, 80)[:, :, None]
    color /= np.maximum(color @ W, .2)[:, :, None]
    t = ramp(.7, 2)
    return _cap(np.maximum(light * t * t * (3 - 2 * t), 0)[:, :, None] * color).astype(np.float32)


def feather(x, width, amount):
    """A csillagok szélének elmosása: a magjuk éles marad, kifelé lágyan olvadnak a háttérbe. width: a csillagok mért szélessége."""
    if amount <= 0:
        return x
    y = x @ W
    n = 2 * max(1, round(1.1 * width)) + 1
    peak = cv2.dilate(y, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (n, n)))
    keep = np.clip((y / np.maximum(peak, 1e-9) - .15) / .55, 0, 1)
    keep = keep * keep * (3 - 2 * keep)
    soft = cv2.GaussianBlur(x, (0, 0), max(.3, 1.3 * width * amount))
    return soft + (x - soft) * keep[:, :, None]


def shrink(x, width, noise, size, far=110):
    """A felvett csillagok kisebbre véve: mindegyik helyére a saját kicsinyített mása kerül, ezért a kiégett magja, a színes széle és az alakja is
    arányosan kisebb lesz, a közepe ugyanolyan fényes marad. A halvány csillagoknál ugyanezt a csúcshoz mért fény hatványa adja.
    width: a csillagok mért szélessége, noise: a zaj a réteg egységében, size: a méret szorzója, 1 alatt."""
    if size >= 1:
        return x
    y = cv2.GaussianBlur(x @ W, (0, 0), max(.5, .25 * width))
    n = 2 * max(1, round(.6 * width)) + 1
    ys, xs = np.nonzero((y >= cv2.dilate(y, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (n, n)))) & (y > 40 * noise))
    h, w = y.shape
    rest, light, out = y.copy(), x.copy(), np.zeros_like(x)  # rest és light: ami még egy csillaghoz sem tartozik
    for i in np.argsort(-y[ys, xs]):
        v, u = ys[i], xs[i]
        if rest[v, u] < .6 * y[v, u]:
            continue  # egy fényesebb csillag oldalán lévő egyenetlenség
        for r in (int(6 * width) + 4, far):  # a legtöbb csillaghoz elég a kis kör
            a, b, c, d = max(0, v - r), min(h, v + r + 1), max(0, u - r), min(w, u + r + 1)
            q = rest[a:b, c:d]
            dist = np.hypot(np.arange(a, b, dtype=np.float32)[:, None] - v, np.arange(c, d, dtype=np.float32)[None] - u)
            ring = np.minimum(dist + .5, r + 1).astype(np.int32).ravel()
            order, count = np.lexsort((q.ravel(), ring)), np.bincount(ring, minlength=r + 2)[:r + 1]
            mid = np.minimum(np.cumsum(count) - count + count // 2, q.size - 1)
            level = np.minimum.accumulate(np.where(count > 0, q.ravel()[order][mid], 0))  # gyűrűnként a középső érték, kifelé fogyva
            if level[r] <= .5 * noise:
                break
        m = np.interp(dist, np.arange(r + 1), level).astype(np.float32)
        # ami jóval fényesebb a gyűrűjénél, az másik csillag; egészen közel viszont minden fény ezé, a bemozdult csillagé is
        part = np.where(dist < 1.4 * width, 1, np.clip(3 * m / np.maximum(q, 1e-12), 0, 1)).astype(np.float32) * (dist <= r)
        own = light[a:b, c:d] * part[:, :, None]
        light[a:b, c:d] -= own
        q *= 1 - part
        own = cv2.GaussianBlur(own, (0, 0), .45 * np.sqrt(1 / size ** 2 - 1))  # kicsinyítés előtt, hogy ne legyen szemcsés
        M = np.float32([[1 / size, 0, (u - c) * (1 - 1 / size)], [0, 1 / size, (v - a) * (1 - 1 / size)]])
        new = cv2.warpAffine(own, M, (d - c, b - a), flags=cv2.INTER_LINEAR | cv2.WARP_INVERSE_MAP, borderMode=cv2.BORDER_CONSTANT)
        out[a:b, c:d] += new
    n = 2 * max(1, round(1.1 * width)) + 1
    peak = cv2.dilate(rest, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (n, n)))
    keep = np.clip(rest / np.maximum(peak, 1e-12), 0, 1) ** np.float32(1 / size ** 2 - 1)
    return out + light * keep[:, :, None]


def strength(amount, natural):
    """A „Csillagok ereje” csúszka nyújtássá alakítva. 1: akkora, mint a ködé; minden 1/6 rész felezi."""
    return natural * 2.0 ** (6 * (amount - 1))


def natural(meta, mtf):
    """A köd nyújtásának meredeksége az f·x / ((f − 1)·x + 1) alakban."""
    lo, top = -2.8 * meta["zaj"], meta["top"]
    m = mtf(.2, -lo / (top - lo))
    return float((1 - m) / m)


def shine(x, f, p):
    """A csillagréteg saját nyújtással, színnel, 0..1. A színhőmérséklet ezekre is hat, a köd többi csúszkája nem."""
    if p["hofok"] or p["arny"]:
        warm, tint = p["hofok"], p["arny"]
        x = x * np.float32([2 ** (.8 * warm + .25 * tint), 2 ** (-.5 * tint), 2 ** (-.8 * warm + .25 * tint)])
    y = x @ W
    k = np.float32(strength(p["csero"], f))
    v = np.minimum(k * y / ((k - 1) * y + 1), 1) * np.float32(min(1.0, p["csero"] / .1))  # a csúszka alján a csillagok eltűnnek
    out = np.maximum(v[:, :, None] * (1 + (x / np.maximum(y, 1e-9)[:, :, None] - 1) * np.float32(p["cstelit"])), 0)
    top = out.max(2)
    over = np.where(top > 1, (1 - v) / np.maximum(top - v, 1e-6), 1)  # a túlcsorduló szín a saját fényességéhez simul
    return np.clip(v[:, :, None] + (out - v[:, :, None]) * over[:, :, None], 0, 1)


# ---- kerek csillagok ----

def _single(stars, lum):
    """A kiégett vagy bemozdult csillag közepe lapos, ezért több csúcsot is talál rajta a kereső. Ha két csúcs között nincs mélyedés,
    az egy csillag: a közepükön marad egy. A valódi kettőscsillag tagjai között van."""
    if len(stars) < 2:
        return stars
    stars = stars[np.argsort(stars[:, 0])]
    xy, r = stars[:, :2], stars[:, 2]
    peak, first = _at(lum, xy), np.arange(len(stars))
    step = np.linspace(0, 1, 9)[:, None]
    for i in range(len(stars)):
        j = i + 1
        while j < len(stars) and xy[j, 0] - xy[i, 0] < max(r[i], r[j]):
            if np.hypot(*(xy[j] - xy[i])) < max(r[i], r[j]) and _at(lum, xy[i] * (1 - step) + xy[j] * step).min() > .93 * min(peak[i], peak[j]):
                first[first == first[j]] = first[i]
            j += 1
    out = []
    for k in np.unique(first):
        g = np.nonzero(first == k)[0]
        w = peak[g] / peak[g].sum()
        out.append([*(xy[g] * w[:, None]).sum(0), r[g].max()] if peak[g].min() > .5 * peak[g].max() else stars[g[peak[g].argmax()]])
    return np.array(out, float)


def measure(full, base, hit, meta, psf):
    """A csillagok listája a mért fényükkel: (n, 5) tömb: x, y, és a három szín teljes fénye. A kiégett csillagét az ép széléből becsli.
    Az egymásba érő csillagok fényét a mért csillagalak választja szét. hit: a halvány csillagok helye (clean).
    Visszaad: (lista, derengés). A derengés a gömbhalmazok közepén a külön nem látszó csillagok közös fénye, máshol nincs: (1, 1, 3)."""
    h, w = hit.shape
    bright = (full @ W).astype(np.float32)
    big = _single(retegek.find_stars(bright, meta["zaj"] * .62, meta["fwhm"], meta["top"]), cv2.GaussianBlur(bright - (base @ W), (0, 0), max(.6, psf["rovid"] * .3)))
    free = retegek.star_mask((h, w), big) == 0  # a fényes csillag szélén talált pont a csillagé, nem külön csillag
    ys, xs = np.nonzero((hit > 0) & free)
    xy = np.r_[big[:, :2], np.stack([xs, ys], 1)].astype(np.float64).reshape(-1, 2)
    if not len(xy):
        return np.zeros((0, 5)), np.zeros((1, 1, 3), np.float32)
    light = np.maximum(full - base, 0) / np.float32(meta["top"])
    lum = (light @ W).astype(np.float32)
    good = (full.max(2) < .9 * meta["top"]).astype(np.float32)  # a kiégett közép mindhárom színből kimarad, különben elcsúszna a csillag színe
    p = psf["minta"]
    like = lambda a: cv2.filter2D(a, -1, p, borderType=cv2.BORDER_CONSTANT)
    spread = lambda a: cv2.filter2D(a, -1, p[::-1, ::-1], borderType=cv2.BORDER_CONSTANT)
    # a csillag közepe: ahol a mért alak a legjobban illik rá, törtpixelesen
    fit = like(lum)
    n = max(1, round(.4 * psf["hosszu"])) + 1
    real = np.ones(len(xy), bool)
    for i, (x, y) in enumerate(xy.astype(int)):
        a, b = max(1, y - n), max(1, x - n)
        q = fit[a:min(h - 1, y + n + 1), b:min(w - 1, x + n + 1)]
        if not q.size:
            continue
        j, k = np.unravel_index(int(q.argmax()), q.shape)
        if i >= len(big) and max(abs(a + j - y), abs(b + k - x)) >= n:
            real[i] = False  # nem csúcs, hanem egy fényes csillag lejtője
            continue
        y, x = a + j, b + k
        side = lambda u, v, m: float(np.clip(.5 * (u - v) / min(u + v - 2 * m, -1e-12), -.5, .5))
        xy[i] = x + side(fit[y, x - 1], fit[y, x + 1], fit[y, x]), y + side(fit[y - 1, x], fit[y + 1, x], fit[y, x])
    xy = xy[real]
    x0, y0 = np.floor(xy).astype(int).T
    fx, fy = (xy - np.floor(xy)).T
    want = np.maximum(_at(like(lum * good), xy), 0)
    flux = np.maximum(_at(fit, xy), 0) / float((p ** 2).sum())
    unit = meta["zaj"] * .62 / meta["top"]
    # ahol a csillagból alig maradt ép rész, ott nincs miből becsülni: marad, amennyi látszik
    known = want > 4 * unit * np.sqrt(np.maximum(_at(cv2.filter2D(good, -1, p * p, borderType=cv2.BORDER_CONSTANT), xy), 1e-12))
    most = 60 * np.maximum(flux, 1e-12)
    for _ in range(12):
        dots = np.zeros_like(lum)
        for dx, dy, part in ((0, 0, (1 - fx) * (1 - fy)), (1, 0, fx * (1 - fy)), (0, 1, (1 - fx) * fy), (1, 1, fx * fy)):
            np.add.at(dots, (np.clip(y0 + dy, 0, h - 1), np.clip(x0 + dx, 0, w - 1)), (flux * part).astype(np.float32))
        got = _at(like(spread(dots) * good), xy)
        flux = np.minimum(flux * np.where(known, np.clip(want / np.maximum(got, 1e-12), .3, 3), 1), most)
    # a szín a csillag egész fényéből, nem csak a közepéből: a három szín élessége más
    wide = max(1.0, psf["hosszu"])
    total = lambda a: _at(cv2.GaussianBlur(a, (0, 0), wide), xy)
    color = np.maximum(total(light * good[:, :, None]), 0) / np.maximum(total(lum * good), 1e-12)[:, None]
    sure = want / (unit * float(np.sqrt((p ** 2).sum())))  # jel/zaj
    usual = np.median(color[sure > 20], 0) if (sure > 20).sum() > 10 else np.ones(3)
    share = (sure / (sure + 8))[:, None]  # a halvány csillag színe főleg zaj, ezért a szokásoshoz közelít
    color = np.where(total(good)[:, None] > .05, color, usual) * share + usual * (1 - share)
    color /= np.maximum(color @ W, 1e-6)[:, None]
    stars, glow = np.c_[xy, np.maximum(flux, 0)[:, None] * color], np.zeros((1, 1, 3), np.float32)
    crowd = np.clip((cv2.GaussianBlur(1 - free.astype(np.float32), (0, 0), 3 * psf["hosszu"]) - .6) / .25, 0, 1)
    if crowd.max() > .5:
        rest = light - draw(stars, 1.0, (h, w), psf["rovid"], unit)
        glow = (cv2.GaussianBlur(rest, (0, 0), psf["hosszu"]) * crowd[:, :, None]).clip(0).astype(np.float32)
    return stars, glow


def draw(stars, size, shape, width, noise, glow=None):
    """Kerek csillagok (H, W, 3): szabályos Moffat-profil a mért fénnyel. width: a csillagok rövidebb mért szélessége, size: ennek a szorzója."""
    h, w = shape
    out = np.zeros((h, w, 3), np.float32)
    a = max(.9, width * size) / (2 * np.sqrt(2 ** (1 / BETA) - 1))
    peak = stars[:, 2:] * (BETA - 1) / (np.pi * a * a)
    reach = a * np.sqrt(np.maximum((np.maximum(peak.max(1), 1e-12) / (.3 * noise)) ** (1 / BETA) - 1, 1))
    for (x, y), c, r in zip(stars[:, :2], peak.astype(np.float32), np.minimum(np.ceil(reach), 25 * a).astype(int)):
        u, v = int(round(x)), int(round(y))
        y0, y1, x0, x1 = max(0, v - r), min(h, v + r + 1), max(0, u - r), min(w, u + r + 1)
        if y0 >= y1 or x0 >= x1:
            continue
        gy, gx = ((np.arange(y0, y1) - y) / a) ** 2, ((np.arange(x0, x1) - x) / a) ** 2
        out[y0:y1, x0:x1] += ((1 + gy[:, None] + gx[None]) ** -BETA).astype(np.float32)[:, :, None] * c
    return _cap(out if glow is None or glow.shape[:2] != (h, w) else out + glow)
