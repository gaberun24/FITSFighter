"""A keverő külön rétegeinek elkészítése. Honnan jöhet egy réteg:
- a projekt saját kétsávos (Hα + OIII) képéből a két színképvonal,
- fekete-fehér kameránál a szűrőnkénti stackekből (szuro-H.npy és társai, a feldolgozó teszi el őket),
- egy másik projektből ugyanarról az égitestről, a csillagok alapján illesztve,
- egy képfájlból.
Ha a fő kép rendes színes felvétel, a hidrogén- és oxigénképből előbb le kell vonni a galaxis rendes fényét (folytonos színképét): enélkül az egész
galaxis kivörösödne. Hogy mennyit, azt a csillagok mutatják meg, mert azoknak csak ilyen fényük van."""
import json
import os
import threading

import cv2
import numpy as np

from . import align, csillagfeny, fajlok, halo, kepfajl, kevero, lepes, platesolve, retegek, stars, szerkeszto as z

W = retegek.WEIGHTS
LINES = dict(ha=2, o3=3)  # a palette() kétsávos fajtái
FILTERS = dict(l="L", ha="H", o3="O", s2="S")
KINDS = dict(ha="Hidrogén (Hα)", o3="Oxigén (OIII)", kep="A kész képe, csillagok nélkül", csillag="A csillagai")
_lock = threading.RLock()


class LayerError(ValueError):
    """A felhasználónak szóló magyarázat, miért nem használható a réteg."""


# ---- nyilvántartás ----

def _place(folder, name):
    return os.path.join(folder, kevero.FOLDER, name)


def _stamp(folder):
    try:
        return os.stat(os.path.join(folder, "linearis.npy")).st_mtime_ns
    except OSError:
        return 0


def _write(folder, items):
    os.makedirs(_place(folder, ""), exist_ok=True)
    tmp = _place(folder, f"{kevero.LIST}.{os.getpid()}.tmp")
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(items, f, ensure_ascii=False)
    fajlok.replace(tmp, _place(folder, kevero.LIST))


def own(folder, two_band):
    """A projekt saját rétegei: {hely: bejegyzés}. two_band: kétsávos szűrővel készült-e."""
    out = {s: dict(nev=kevero.NAMES[s], forras="szuro") for s, k in FILTERS.items() if os.path.isfile(os.path.join(folder, f"szuro-{k}.npy"))}
    if two_band and not out:
        out = {s: dict(nev=kevero.NAMES[s], forras="savok") for s in LINES}
    return out


def items(folder, two_band=None):
    """Minden réteg, amit a keverő ehhez a projekthez mutathat. two_band=None: a legutóbb feljegyzett marad."""
    with _lock:
        have = kevero.read_list(folder)
        if two_band is None:
            return have
        new = {**own(folder, two_band), **{s: v for s, v in have.items() if s in kevero.FREE}}
        for s in new:
            if s in have and have[s].get("forras") == new[s]["forras"]:
                new[s] = have[s]
        if new != have and (new or have):
            _write(folder, new)
        return new


def _current(folder, item):
    other = item.get("mappa")
    return [_stamp(folder), _stamp(os.path.join(os.path.dirname(os.path.abspath(folder)), other)) if other else 0]


def ensure(folder, slot):
    """A réteg fájlja; ha még nincs meg, vagy új mesterkép készült azóta, most készíti el. None, ha nincs ilyen réteg, vagy már nem készíthető el."""
    with _lock:
        have = kevero.read_list(folder)
        item, path = have.get(slot), _place(folder, f"{slot}.npy")
        if not item:
            return None
        now = _current(folder, item)
        if item.get("ido") == now and os.path.isfile(path):
            return path
        try:
            made = make(folder, slot, item)
        except (LayerError, OSError) as e:
            have[slot] = {**item, "hiba": str(e)}
            _write(folder, have)
            return path if os.path.isfile(path) and item.get("ido", [0])[0] == now[0] else None
        for s, m in made.items():
            os.makedirs(_place(folder, ""), exist_ok=True)
            tmp = _place(folder, f"{s}.{os.getpid()}.tmp.npy")
            np.save(tmp, (np.clip(m, 0, 1) * 65535 + .5).astype(np.uint16))
            fajlok.replace(tmp, _place(folder, f"{s}.npy"))
            have[s] = {**{k: v for k, v in have.get(s, item).items() if k != "hiba"}, "ido": now}
        _write(folder, have)
        return path


def attach(folder, item):
    """Új, máshonnan hozott réteg az első szabad helyre; azonnal elkészíti. Visszaad: a helye."""
    with _lock:
        have = kevero.read_list(folder)
        slot = next((s for s in kevero.FREE if s not in have), None)
        if slot is None:
            raise LayerError("Egyszerre legfeljebb három réteg hozható máshonnan. Előbb vegyél ki egyet.")
        if "fajl" in item:
            name = f"forras-{slot}{os.path.splitext(item['fajl'])[1].lower()}"
            os.makedirs(_place(folder, ""), exist_ok=True)
            fajlok.replace(item["fajl"], _place(folder, name))
            item = {**item, "fajl": name}
        have[slot] = item
        _write(folder, have)
        if ensure(folder, slot) is None or kevero.read_list(folder)[slot].get("hiba"):
            why = kevero.read_list(folder)[slot].get("hiba") or "A réteg nem készült el"
            detach(folder, slot)
            raise LayerError(why)
        return slot


def change(folder, slot, **new):
    """Egy máshonnan hozott réteg beállításának módosítása; legközelebb ezzel készül el újra."""
    with _lock:
        have = kevero.read_list(folder)
        if slot in have and any(have[slot].get(k) != v for k, v in new.items()):
            have[slot] = {k: v for k, v in {**have[slot], **new}.items() if k != "ido"}
            _write(folder, have)


def detach(folder, slot):
    with _lock:
        have = kevero.read_list(folder)
        item = have.pop(slot, None)
        _write(folder, have)
        for name in (f"{slot}.npy", (item or {}).get("fajl") if (item or {}).get("forras") == "fajl" else None):
            if name and os.path.isfile(_place(folder, name)):
                fajlok.remove(_place(folder, name))


def make(folder, slot, item):
    """{hely: réteg (H, W) vagy (H, W, 3), 0..1}"""
    if item["forras"] == "savok":
        return _bands(folder)
    if item["forras"] == "szuro":
        return {slot: _filter(folder, slot)}
    if item["forras"] == "projekt":
        other = os.path.join(os.path.dirname(os.path.abspath(folder)), item["mappa"])
        return {slot: _project(folder, other, item["fajta"], item.get("wcs"), item.get("wcs2"), item.get("szerk"), item.get("levon"))}
    return {slot: _file(folder, _place(folder, item["fajl"]))}


# ---- közös lépések ----

def _sky(meta):
    return float(z.stretch(np.zeros((1, 1, 3), np.float32), meta)[0, 0, 0])


def _spread(a):
    """Képpontonkénti zaj a szomszédos pontok különbségéből: a köd és a galaxis nem számít bele."""
    def one(a):
        d = (a[1:, 1:] - a[:-1, 1:] - a[1:, :-1] + a[:-1, :-1])[::3, ::3]
        return 1.4826 * float(np.median(np.abs(d - np.median(d)))) / 2 + 1e-9
    half = cv2.resize(a, None, fx=.5, fy=.5, interpolation=cv2.INTER_AREA)  # átforgatás után a szomszédos pontok zaja hasonló, ott csak a kisebbített kép mutatja meg
    return max(one(a), 1.6 * one(half))


def glow(y, meta, gap=None):
    """Egyszínű, lineáris, csillagtalan fényből zajszűrt réteg fekete háttéren, 0..1. gap: ahol nincs adat."""
    st = z.stretch(np.repeat(y[:, :, None], 3, 2), meta)
    if halo.available("zaj"):
        n = z.net_noise(st, meta)[0]
    else:
        lv = z.bands(meta)
        n = z.noise_parts(st, z.measure(st, np.zeros(y.shape, bool), lv), lv)[0]
    s, v0 = st[:, :, 0] - n, _sky(meta)
    one = float(z.stretch(np.full((1, 1, 3), meta["zaj"], np.float32), meta)[0, 0, 0]) - v0  # egy zajegység a nyújtott képen
    dots = s - cv2.medianBlur(s.astype(np.float32), 5)  # csillagtalan képen a magányos halvány pont csak zajcsúcs lehet
    s = s - dots * np.clip(1.6 - dots / (5 * one), 0, 1) * (dots > 0)
    soft = cv2.GaussianBlur(s, (0, 0), 1.5 * meta["fwhm"])
    # a szélen kevesebb felvétel fedi egymást, ott zajosabb az ég: a küszöb a helyi zajjal együtt nő
    k = max(1, round(8 * meta["fwhm"]))
    local = cv2.medianBlur(np.sqrt(cv2.resize(n * n, (max(5, n.shape[1] // k), max(5, n.shape[0] // k)), interpolation=cv2.INTER_AREA)), 5)
    dark = cv2.resize(soft, local.shape[::-1], interpolation=cv2.INTER_AREA) < v0 + 2 * one
    if gap is not None:
        dark &= cv2.resize(gap.astype(np.float32), local.shape[::-1], interpolation=cv2.INTER_AREA) < .02
    usual = float(np.median(local[dark])) if dark.any() else float(np.median(local))
    more = cv2.resize(np.maximum(local / max(usual, 1e-9), 1), n.shape[::-1], interpolation=cv2.INTER_LINEAR)
    more = 1 + 4 * (more - 1)
    # mennyit ingadozik maga az ég ezen a simított képen: a medián alatti oldalából, mert oda köd nem eshet
    q = (soft if gap is None else soft[~gap])[..., ::7].ravel()
    mid = float(np.median(q)) if len(q) else v0
    low = q[q < mid]
    wave = 1.4826 * float(np.median(mid - low)) if len(low) else 0.0
    a, b = max(.12 * one, 2.2 * wave), max(1.02 * one, 7 * wave)
    t = np.clip((soft - v0 - a * more) / ((b - a) * more), 0, 1)  # ami az égből alig emelkedik ki, az folt, nem fény
    t = t * t * (3 - 2 * t)
    x = np.clip((soft + t * (s - soft) - v0) / (1 - v0), 0, 1) * t  # a halvány szegély sima marad, nem szemcsés
    return (x * (1.25 / (1 + .25 * x))).astype(np.float32) * np.float32(.92)


def _look(**k):
    """Csak a csillagok leválasztása és az egyenletes háttér; a többi lépés ki van kapcsolva, hogy ne számoljon fölöslegesen."""
    return {**z.DEFAULT, "kulon": 1, "hatter": 1, "halocs": int(halo.available("csillag")), **k}


def _starless(folder):
    """A projekt csillagtalan lineáris képe teljes méretben. Ez a leghosszabb számolás, ezért a lemezen marad a következő réteghez;
    a fájl ideje a mesterképé, így új mesterképnél magától elavul."""
    path, now = _place(folder, "alap.npy"), _stamp(folder)
    code, meta = z.load_linear(folder)
    try:
        if os.stat(path).st_mtime_ns == now:
            return z.decode(np.load(path), meta)[0]
    except (OSError, ValueError):
        pass
    out, empty = z.develop(code, meta, _look(), lambda c: z.unstretch(c["a"], meta))
    keep = np.clip((out - meta["lo"]) / (meta["top"] - meta["lo"]) * 65534 + 1.5, 1, 65535).astype(np.uint16)
    keep[empty] = 0
    os.makedirs(_place(folder, ""), exist_ok=True)
    tmp = _place(folder, f"alap.{os.getpid()}.tmp.npy")
    np.save(tmp, keep)
    os.utime(tmp, ns=(now, now))
    fajlok.replace(tmp, path)
    return z.decode(keep, meta)[0]


def _flat(folder):
    """A lineáris kép csillagokkal, a háttér átmenetei nélkül: (kép, üres, meta)."""
    code, meta = z.load_linear(folder)
    img, empty = z.decode(np.asarray(code), meta)
    k = z.background(img, empty, meta)
    if k is not None:
        z.flatten(img, k, 0, img.shape[0])
    return img, empty, meta


def _leak(folder):
    """Mennyi hidrogénfény szivárog a zöldbe és a kékbe; kis képből is pontosan mérhető."""
    code, meta = z.load_linear(folder)
    code, m, _ = z.small(code, meta, 1100)
    img, empty = z.decode(np.asarray(code), m)
    k = z.background(img, empty, m)
    if k is not None:
        z.flatten(img, k, 0, img.shape[0])
    return z.leak(retegek.split(img, m)[0], m["zaj"])


# ---- a saját képből ----

def _bands(folder):
    lepes.tell("Hidrogén és oxigén szétválasztása")
    leak = _leak(folder)

    def lines(c):
        base = z.unstretch(c["a"], meta)
        out = []
        for kind in LINES.values():
            y = z.palette(base, kind, leak, meta["zaj"])[:, :, 0]
            out.append(glow(y, {**meta, "zaj": meta["zaj"] * (leak[2] if kind == 3 else 1)}, c["empty"]))
        return np.dstack(out)
    meta = z.load_linear(folder)[1]
    out, empty = z.develop(z.load_linear(folder)[0], meta, _look(), lines)
    out[empty] = 0
    return {s: out[:, :, i] for i, s in enumerate(LINES)}


def _single(path):
    """Egy szűrő stackje: (lineáris kép nulla háttérrel, meta a nyújtáshoz)."""
    y = np.load(path).astype(np.float32)
    k = max(1, max(y.shape) // 1200)
    small = y[::k, ::k]
    y -= float(np.median(small))
    noise = _spread(y) * 1.3
    return y, dict(zaj=noise, top=max(60 * noise, float(np.percentile(y[::2, ::2], 99.99))), lo=-12 * noise, fwhm=3.0)


def _no_stars(y, meta):
    """Egyszínű lineáris kép csillagok nélkül."""
    img = np.repeat(y[:, :, None], 3, 2)
    base = z.starless(img, meta)[0] if halo.available("csillag") else retegek.split(img, meta)[0]
    return base[:, :, 0]


def _filter(folder, slot):
    lepes.tell("Szűrő rétegének elkészítése")
    y, meta = _single(os.path.join(folder, f"szuro-{FILTERS[slot]}.npy"))
    meta["fwhm"] = z.load_linear(folder)[1]["fwhm"]
    flat = _no_stars(y, meta)
    wide = {"ha": "R", "s2": "R", "o3": "G"}.get(slot)
    path = os.path.join(folder, f"szuro-{wide}.npy")
    if wide and os.path.isfile(path):  # rendes színszűrővel is készült kép: a folytonos fény levonható
        c, m = _single(path)
        m["fwhm"] = meta["fwhm"]
        other = _no_stars(c, m)
        k = _share(y, flat, c, other, meta, m)
        if slot != "o3" and is_nebula(flat, other, k):
            k = 0
        flat, meta = _emission(flat, other, k, meta, m, np.zeros(flat.shape, bool))
    return glow(flat, meta)


# ---- másik projektből ----

def _stars(img, meta, limit=400):
    """A legfényesebb csillagok: [x, y, sugár], fényesség szerint."""
    s = retegek.find_stars(img @ W if img.ndim == 3 else img, meta["zaj"] * (.62 if img.ndim == 3 else 1), meta["fwhm"], meta["top"])
    return s[np.argsort(-s[:, 2])][:limit]


def _triangles(p):
    """A legfényesebb csillagok háromszögei: (rövid/hosszú és középső/hosszú oldal aránya, csúcsok a leghosszabb oldallal kezdve)."""
    n = len(p)
    i, j, k = (q.ravel() for q in np.meshgrid(*[np.arange(n)] * 3, indexing="ij"))
    ok = (i < j) & (j < k)
    v = np.stack([i[ok], j[ok], k[ok]], 1)
    d = np.stack([np.hypot(*(p[v[:, (c + 1) % 3]] - p[v[:, (c + 2) % 3]]).T) for c in range(3)], 1)  # a c. csúccsal szemközti oldal
    order = np.argsort(d, 1)
    v, d = np.take_along_axis(v, order, 1), np.take_along_axis(d, order, 1)
    ok = (d[:, 2] > 40) & (d[:, 0] > .25 * d[:, 2]) & (d[:, 0] < .97 * d[:, 1]) & (d[:, 1] < .97 * d[:, 2])  # szinte egyenlő oldalaknál nem egyértelmű a párosítás
    return (d[ok, :2] / d[ok, 2:]).astype(np.float32), v[ok], d[ok, 2]


def _guesses(a, b, count=48, best=6):
    """Lehetséges hasonlósági leképezések b-ről a-ra ismeretlen léptékkel és forgatással: a hasonló háromszögek szavaznak."""
    a, b = np.asarray(a[:count, :2], np.float64), np.asarray(b[:count, :2], np.float64)
    (da, va, la), (db, vb, lb) = _triangles(a), _triangles(b)
    if len(da) < 10 or len(db) < 10:
        return []
    pairs = [(m.trainIdx, m.queryIdx) for row in cv2.BFMatcher(cv2.NORM_L2).knnMatch(db, da, k=min(6, len(da))) for m in row if m.distance < .012]
    if not pairs:
        return []
    i, j = np.array(pairs).T
    ea, eb = a[va[i, 1]] - a[va[i, 0]], b[vb[j, 1]] - b[vb[j, 0]]
    size = np.log(la[i] / lb[j])
    turn = np.mod(np.arctan2(ea[:, 1], ea[:, 0]) - np.arctan2(eb[:, 1], eb[:, 0]), 2 * np.pi)
    out = []
    for shift in (0, .5):
        cell = np.stack([np.floor(size / .03 + shift), np.floor(turn / .04 + shift)], 1)
        uniq, inv, num = np.unique(cell, axis=0, return_inverse=True, return_counts=True)
        for u in np.argsort(-num)[:best]:
            sel = np.flatnonzero(inv.ravel() == u)
            src, dst = b[vb[j[sel]]].reshape(-1, 2), a[va[i[sel]]].reshape(-1, 2)
            M, inl = cv2.estimateAffinePartial2D(src, dst, method=cv2.RANSAC, ransacReprojThreshold=4.0, maxIters=500)
            if M is not None:
                out.append((int(inl.sum()), np.vstack([M, [0, 0, 1]])))
    return [M for _, M in sorted(out, key=lambda q: -q[0])][:best]


def match(a, b, wcs=None, wcs2=None):
    """A b kép pontjait az a kép rácsára vivő 3×3-as mátrix. a, b: csillagok [x, y, …] fényesség szerint. Égi koordinátákkal ismert a kezdeti
    helyzet; nélkülük a léptéket is keresni kell, mert a két távcső vagy a kétszeres felbontás miatt más lehet."""
    def finish(S, radii):
        got = align.refine(a, np.c_[align.apply(S, b), b[:, 2:]], np.eye(3), radii)
        return (len(got[1][0]), got[0] @ S) if got else (0, None)
    if len(a) < 10 or len(b) < 10:
        raise LayerError("Túl kevés csillag van a képen az illesztéshez.")
    if wcs and wcs2:
        lo, hi = b[:, :2].min(0), b[:, :2].max(0)
        gx, gy = (q.ravel() for q in np.meshgrid(np.linspace(lo[0], hi[0], 7), np.linspace(lo[1], hi[1], 7)))
        x, y, ok = platesolve.to_pixel(wcs, *platesolve.to_sky(wcs2, gx, gy))
        if np.count_nonzero(ok) >= 8:
            S, _ = cv2.findHomography(np.c_[gx, gy][ok].astype(np.float64), np.c_[x, y][ok].astype(np.float64), 0)
            n, H = finish(S, (25.0, 6.0, 2.5))
            if n >= 10:
                return H
    best = max([finish(S, (8.0, 4.0, 2.5)) for S in _guesses(a, b)], key=lambda q: q[0], default=(0, None))
    if best[0] < max(10, .08 * min(len(a), len(b))):
        raise LayerError("A két kép csillagai nem illenek össze. Biztosan ugyanaz az égitest van rajtuk?")
    return best[1]


def warp(img, H, size):
    """A másik kép ezen a rácson. Kicsinyítésnél előbb simít, hogy a zaj és a csillagok ne törjenek meg."""
    scale = float(np.sqrt(abs(np.linalg.det(H[:2, :2]))))
    if scale < .8:
        img = cv2.GaussianBlur(img, (0, 0), .45 / scale)
    return cv2.warpPerspective(img, H, size, flags=cv2.INTER_LINEAR if scale < .8 else cv2.INTER_CUBIC, borderMode=cv2.BORDER_CONSTANT, borderValue=0), scale


def _flux(img, stars, r):
    """Csillagok fénye kör alakú mérőnyílásban, a környezetük nélkül."""
    out = np.full(len(stars), np.nan)
    n = int(2.2 * r) + 2
    gy, gx = np.mgrid[-n:n + 1, -n:n + 1]
    d = np.hypot(gx, gy)
    inside, ring = d <= r, (d > 1.5 * r) & (d <= 2.2 * r)
    for i, (x, y) in enumerate(stars[:, :2].round().astype(int)):
        if n <= x < img.shape[1] - n and n <= y < img.shape[0] - n:
            q = img[y - n:y + n + 1, x - n:x + n + 1]
            out[i] = (q[inside] - np.median(q[ring])).sum()
    return out


def _share(line, line_flat, wide, wide_flat, meta, wmeta):
    """A folytonos fény hányada a vonalas képen a rendes színes képéhez képest. A magányos csillagokból, mert azoknak csak ilyen fényük van."""
    s = _stars(wide, wmeta, 300)
    near = np.array([np.sort(np.hypot(*(s[:, :2] - q[:2]).T))[1] if len(s) > 1 else 99 for q in s]) if len(s) else np.zeros(0)
    r = 1.6 * max(meta["fwhm"], wmeta["fwhm"])
    alone = s[near > 2.6 * r] if len(s) else s
    if len(alone) >= 8:
        fl, fw = _flux(line, alone, r), _flux(wide, alone, r)
        peak = np.array([wide[max(0, int(y) - 1):int(y) + 2, max(0, int(x) - 1):int(x) + 2].max() for x, y in alone[:, :2]])
        ok = np.isfinite(fl) & np.isfinite(fw) & (fw > 12 * wmeta["zaj"] * r) & (fl > 0) & (peak < .6 * wmeta["top"])
        if ok.sum() >= 8:
            q = np.log(fl[ok] / fw[ok])
            for _ in range(4):
                m, d = np.median(q), 1.4826 * np.median(np.abs(q - np.median(q))) + 1e-6
                q = q[np.abs(q - m) < 2.5 * d]
            return float(np.exp(np.median(q)))
    # kevés jó csillag: a tárgyak fényes részének jellemző aránya; a vonalas fény ennél csak erősebb lehet, ezért az alsó széle számít
    hot = wide_flat > np.percentile(wide_flat[::3, ::3], 97)
    return max(0.0, float(np.percentile(line_flat[hot] / np.maximum(wide_flat[hot], 1e-9), 15))) if hot.any() else 0.0


def is_nebula(line_flat, wide_flat, k):
    """Köd-e, ami világít: ahol a rendes színes kép a legfényesebb, ott a vonalas fény sokszorosa annak, amit a folytonos fény adna.
    Galaxisnál ez a hely a mag, és ott az arány 1 körül van, akármilyen fényesek a karok csillagbölcsői. Ködnél a rendes színes kép is
    főleg vonalas fényből áll, ezért azzal nem szabad levonni."""
    soft = cv2.GaussianBlur(wide_flat, (0, 0), 2)
    hot = soft > np.percentile(soft[::3, ::3], 99)
    return bool(hot.any() and np.median(line_flat[hot] / np.maximum(k * wide_flat[hot], 1e-9)) > 2)


def _clean(y, meta, gap):
    """Egyenletes, nulla körüli háttér, és a hozzá mért adatok."""
    img = np.repeat(y[:, :, None], 3, 2)
    c = z.background(img, gap, meta)
    if c is not None:
        z.flatten(img, c, 0, img.shape[0])
    y = img[:, :, 0]
    y = y - np.float32(np.median(y[~gap][::5]) if (~gap).any() else 0)
    y[gap] = 0
    noise = _spread(y) * 1.3 + 1e-9
    return y, dict(meta, zaj=noise, lo=-12 * noise, top=max(60 * noise, float(np.percentile(y[::2, ::2], 99.98))))


def _emission(line_flat, wide_flat, k, meta, wmeta, gap):
    """A színképvonal fénye a folytonos fény nélkül: (kép, meta). *_flat: csillagtalan képek ugyanazon a rácson, k: a folytonos fény hányada."""
    a, b = meta["fwhm"], wmeta["fwhm"]
    if k > 0:
        blur = lambda q, s: cv2.GaussianBlur(q, (0, 0), s) if s > .35 else q
        sa, sb = (np.sqrt(max(0.0, q * q - w * w)) / 2.3548 for q, w in ((b, a), (a, b)))  # az élesebb kép a másikhoz lágyul
        line_flat, a = blur(line_flat, sa) - np.float32(k) * blur(wide_flat, sb), max(a, b)
    return _clean(line_flat, dict(meta, fwhm=a), gap)


def _project(folder, other, kind, wcs=None, wcs2=None, edit=None, minus=None):
    """Egy másik projekt rétege ezen a rácson. minus: levonja-e a galaxis rendes fényét; None: a program dönt."""
    if not os.path.isfile(os.path.join(other, "linearis.npy")):
        raise LayerError("A másik projektnek még nincs kész képe.")
    lepes.tell("A két kép csillagainak egyeztetése")
    img, empty, meta = _flat(folder)
    size = img.shape[1], img.shape[0]
    img2, _, meta2 = _flat(other)
    H = match(_stars(img, meta), _stars(img2, meta2), wcs, wcs2)
    if kind in ("kep", "csillag"):
        del img, img2
        lepes.tell("A másik projekt képének elkészítése")
        code, m = z.load_linear(other)
        p = {**_look(zaj=1.0, szin=1.0, halo=int(halo.available("zaj")), eles=.5, valodi=1.0, telit=1.2, kiemel=.3, fekete=.13), **({**z.DEFAULT, **edit} if edit else {}), "kulon": 1, **{k: kevero.DEFAULT[k] for k in kevero.DEFAULT}}
        done = (lambda c: z.tone(z.mix(c, p, stars=False), p)) if kind == "kep" else (lambda c: csillagfeny.shine(z.star_light(c, p), c["cs"][1], p))
        out, gap = z.develop(code, m, p, done)
        out[gap] = 0
        if kind == "kep":
            out = black_sky(out, gap)
        return np.clip(warp(out.astype(np.float32), H, size)[0], 0, 1)
    lepes.tell("A másik projekt képének illesztése")
    leak = _leak(other)
    pick = lambda q, kind: z.palette(q, LINES[kind], leak, meta2["zaj"])[:, :, 0]
    bare = _starless(other)
    gap = warp(np.ones(bare.shape[:2], np.float32), H, size)[0] < .99
    gap = cv2.dilate((gap | empty).astype(np.uint8), np.ones((9, 9), np.uint8)) > 0
    flat, scale = warp(pick(bare, kind), H, size)
    m = dict(fwhm=max(1.4, meta2["fwhm"] * scale), zaj=_spread(flat) * 1.3, top=meta2["top"])
    k = 0.0
    if minus is not False:
        lepes.tell("A rendes csillagfény levonása")
        bands = dict(ha=lambda q: q[:, :, 0], o3=lambda q: .5 * q[:, :, 1] + .5 * q[:, :, 2])
        own = _starless(folder)
        find = lambda kind, q: _share(warp(pick(img2, kind), H, size)[0], q, bands[kind](img).astype(np.float32), bands[kind](own).astype(np.float32), m, meta)
        ha = flat if kind == "ha" else warp(pick(bare, "ha"), H, size)[0]  # a köd mindig a hidrogénjéről ismerhető fel
        kh = find("ha", ha)
        if minus or not is_nebula(np.where(gap, 0, ha), own[:, :, 0], kh):
            k = kh if kind == "ha" else find(kind, flat)
    flat, m = _emission(flat, bands[kind](own).astype(np.float32) if k > 0 else None, k, m, dict(meta), gap)
    out = glow(flat, m, gap)
    out[gap] = 0
    return out


# ---- képfájlból ----

def black_sky(img, empty=None):
    """Kidolgozott kép fekete égre húzva, hogy fényként hozzá lehessen adni."""
    k = max(1, max(img.shape[:2]) // 900)
    small = cv2.blur(img[::k, ::k], (5, 5)).reshape(-1, 3)
    if empty is not None and (~empty).any():
        small = small[~empty[::k, ::k].ravel()]
    sky = np.percentile(small, 25, axis=0).astype(np.float32)
    return np.clip((img - sky) / np.maximum(1 - sky, .05), 0, 1).astype(np.float32)


def read_image(path):
    """Képfájl (H, W, 3) lebegőpontosan, 0..1; a lineáris FITS nyújtva."""
    if os.path.splitext(path)[1].lower() in (".fit", ".fits", ".fts"):
        try:
            _, a = kepfajl.read(path)
        except (kepfajl.FitsError, OSError, ValueError) as e:
            raise LayerError(f"Ezt a fájlt nem tudom beolvasni: {e}") from e
        a = np.nan_to_num(np.asarray(a, np.float32))
        a = np.moveaxis(a, 0, 2) if a.ndim == 3 else np.repeat(a[:, :, None], 3, 2)
        a = a - np.median(a[::4, ::4], axis=(0, 1)).astype(np.float32)
        noise = float(np.median([_spread(a[:, :, c]) for c in range(3)])) * 1.3
        return z.stretch(a, dict(zaj=noise, top=max(60 * noise, float(np.percentile(a[::2, ::2], 99.98)))))
    a = cv2.imdecode(np.fromfile(path, np.uint8), cv2.IMREAD_UNCHANGED)
    if a is None:
        raise LayerError("Ezt a fájlt nem tudom beolvasni. TIFF, FITS, PNG vagy JPG legyen.")
    top = {np.dtype(np.uint8): 255.0, np.dtype(np.uint16): 65535.0}.get(a.dtype, 1.0)
    a = np.repeat(a[:, :, None], 3, 2) if a.ndim == 2 else a[:, :, 2::-1]
    a = np.nan_to_num(a.astype(np.float32)) / top
    return np.clip(a, 0, 1)


def _file(folder, path):
    lepes.tell("A képfájl beolvasása")
    a = read_image(path)
    code, meta = z.load_linear(folder)
    h, w = code.shape[:2]
    if abs(a.shape[1] / a.shape[0] - w / h) < .004 * w / h:  # ugyanaz a kép más méretben
        a = cv2.resize(a, (w, h), interpolation=cv2.INTER_AREA if a.shape[0] > h else cv2.INTER_CUBIC) if a.shape[:2] != (h, w) else a
        return black_sky(np.clip(a, 0, 1))
    y = (np.clip(a, 0, 1) @ W).astype(np.float32)
    y -= cv2.medianBlur((y * 255).astype(np.uint8), 21).astype(np.float32) / 255  # a köd és a galaxis nélkül csak a csillagok maradnak
    s = stars._find(y, 400)[0]
    s = s[np.argsort(-s[:, 2])] if len(s) else np.zeros((0, 4))
    try:
        H = match(_stars(_flat(folder)[0], meta), s)
    except LayerError as e:
        raise LayerError(f"A kép mérete ({a.shape[1]} × {a.shape[0]}) más, mint a projekté ({w} × {h}), és a csillagai alapján sem illik rá.") from e
    return np.clip(warp(black_sky(a), H, (w, h))[0], 0, 1)
