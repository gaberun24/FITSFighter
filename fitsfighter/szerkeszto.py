"""Szerkesztő: élesítés, zajszűrés és tónusok az előnézethez. A mesterképhez és a FITS-hez nem nyúl.

Sorrend: háttér -> paletta -> csillagok leválasztása -> a csillagtalan rétegen élesítés, nyújtás, zajszűrés és HDR
-> csillagok vissza -> szintek -> telítettség -> keverő.
Külön nyújtott csillagoknál (kulon) a szintek és a színek csak a ködre hatnak, és a csillagok a legvégén, saját nyújtással kerülnek vissza.
Az utolsó kettőt szerkesztés közben a böngésző számolja, ugyanezekkel a képletekkel."""
import json
import os
import threading
import time

import cv2
import numpy as np

from . import csillagfeny, fajlok, felmeres, halo, kevero, lepes, retegek, retegfajl, tarolo, vagas

DEFAULT = dict(fekete=0.0, kozep=1.0, feher=1.0, zaj=0.0, szin=0.0, eles=0.0, telit=1.0, hatter=0,
               hdr=0.0, csillag=0.0, csszin=0.0, paletta=0, halo=0, sima=0.0, vilag=0.05, valodi=0.0, kiemel=0.0,
               hofok=0.0, arny=0.0, zoldki=0.0, voros=0.0, sarga=0.0, zold=0.0, cian=0.0, kek=0.0, bibor=0.0, porsav=0.0, haloe=0, halocs=0,
               halk=0.0, folt=0.0, kulon=0, csero=.7, cstelit=1.3, kerek=0, csmeret=1.0, cslagy=0.0, udvar=1, **kevero.DEFAULT, vbal=0.0, vfel=0.0, vjobb=1.0, valul=1.0)  # az utolsó négy a vágókeret, a kép arányában
SPLIT = ("zaj", "szin", "halk", "folt", "eles", "hdr", "csillag", "csszin", "sima", "porsav", "kulon")  # ha ezek közül bármelyik megy, a csillagok külön rétegre kerülnek
HUES = ("voros", "sarga", "zold", "cian", "kek", "bibor")  # a színkör hat pontja, 60 fokonként
# A kidolgozás lépései sorrendben, a hozzájuk tartozó beállításokkal. A felület (szerkeszto.js) ugyanezt a sort mutatja.
STEPS = (("hatter", "sima"), ("zaj", "szin", "halk"), ("eles", "porsav"), ("csillag", "csszin", "csero", "cstelit", "csmeret", "cslagy"), ("fekete", "kozep", "feher", "kiemel", "hdr", "vilag"),
         ("telit", "hofok", "arny", "valodi", "zoldki", "folt", *HUES), tuple(kevero.DEFAULT))
STAR_CODE = 300.0  # ezzel a nyújtással utazik a csillagréteg a böngészőhöz (szerkeszto.js CSKOD)
FLAT = 0.16  # ide kerül a sima háttér a nyújtott képen
# Kiindulásnak kínált stílusok. Az Ajánlott kinézete nem változhat (a felhasználó ezt kérte), ezért az a közös nyújtással megy; a többinél
# a csillagok külön rétegen vannak, így a zajszűrt háttéren nem marad körülöttük szemcsés karika. A HDR és a háttér kiegyenlítése a képtől függ, azt a stilus() teszi hozzá.
STYLES = {
    "Ajánlott": dict(zaj=.4, szin=.9, eles=.7, telit=1.8, fekete=.12, feher=.92),
    "Természetes": dict(zaj=.7, szin=1, eles=.35, valodi=.8, kiemel=.15, fekete=.13, feher=.97, kulon=1, csero=.9, cstelit=1.2, cslagy=.2),
    "Mély ég": dict(zaj=1, szin=1, eles=.5, valodi=1, kiemel=.4, telit=1.1, sima=1, vilag=.05, kulon=1, csero=.85, cstelit=1.4, cslagy=.2),
    "Élénk": dict(zaj=.8, szin=1, eles=.7, valodi=1, kiemel=.3, telit=1.5, fekete=.14, feher=.96, kulon=1, csero=.9, cstelit=1.9, cslagy=.2),
}
STRIP, EDGE = 1408, 192  # nagy képeket sávokban dolgoz fel, ennyi átfedéssel; 64 többszörösei, hogy a rácsok egyezzenek


# Csak kétsávos (Hα + OIII) szűrőnél kínált stílusok
STYLES_DUAL = {
    "Hubble": dict(paletta=4, zaj=1, szin=1, eles=.45, valodi=1, telit=1.25, kiemel=.25, fekete=.13, kulon=1, csero=.75, cstelit=1.3, cslagy=.2),
    "Hα és OIII": dict(paletta=1, zaj=1, szin=1, eles=.45, valodi=.7, telit=1.1, kiemel=.25, fekete=.13, kulon=1, csero=.75, cstelit=1.3, cslagy=.2),
}


def neural(p):
    """Dolgozik-e neurális háló a képen: ilyenkor kitalált részlet is lehet rajta. A szerkesztő és az adatlap kiírja, a kész képre nem kerül rá."""
    return bool(p and (p.get("halo") and any(p.get(k, 0) > 0 for k in ("zaj", "szin", "halk")) or p.get("haloe") and p.get("eles", 0) > 0
                      or p.get("halocs") and any(p.get(k, 0) > 0 for k in SPLIT)))


def redrawn(p):
    """Rajzolt csillagok vannak-e a képen, a felvettek helyett."""
    return bool(p and p.get("kulon") and p.get("kerek") and p.get("csero", DEFAULT["csero"]) > 0)


def is_default(p):
    return all(abs(p.get(k, v) - v) < 1e-6 for k, v in DEFAULT.items())


# ---- közös lineáris kép a lemezen ----

def save_linear(folder, img, cover, gain, fwhm):
    """A kivágott, semleges hátterű, fehérre állított lineáris kép 16 biten. A 0 érték: nincs adat."""
    ok = cover > 0.3 if (cover > 0.3).any() else np.ones(cover.shape, bool)
    out, dev = np.empty_like(img, np.float32), []
    for c in range(3):
        s = img[:, :, c][ok][::5]
        med = float(np.median(s))
        dev.append(1.4826 * float(np.median(np.abs(s - med))) * float(gain[c]) + 1e-9)
        out[:, :, c] = (img[:, :, c] - med) * gain[c]
    noise = float(np.median(dev))
    top = float(np.percentile(out[ok][::7], 99.995))
    top = max(top, 20 * noise)
    lo = -12 * noise
    code = np.clip((out - lo) / (top - lo) * 65534 + 1.5, 1, 65535).astype(np.uint16)
    code[cover <= 0.01] = 0
    os.makedirs(folder, exist_ok=True)
    tmp = os.path.join(folder, "linearis.tmp.npy")
    np.save(tmp, code)
    fajlok.replace(tmp, os.path.join(folder, "linearis.npy"))
    meta = dict(lo=lo, top=top, zaj=noise, fwhm=float(fwhm or 3.0), gain=[float(g) for g in gain])
    with open(os.path.join(folder, "linearis.json.tmp"), "w") as f:
        json.dump(meta, f)
    fajlok.replace(os.path.join(folder, "linearis.json.tmp"), os.path.join(folder, "linearis.json"))
    return code, meta


def load_linear(folder):
    with open(os.path.join(folder, "linearis.json")) as f:
        meta = json.load(f)
    # a két félstackből mért zaj és a fedés, ha a mérés már elkészült ehhez a képhez
    try:
        done = os.path.join(folder, "meresek.json")
        if os.path.getmtime(done) >= os.path.getmtime(os.path.join(folder, "linearis.json")):
            with open(done) as f:
                unit = json.load(f).get("egyseg")
            meta["fedes"] = np.load(os.path.join(folder, "fedes.npy")).astype(np.float32)
            if unit:
                meta["zajminta"] = np.load(os.path.join(folder, "zajminta.npy")), unit
    except (OSError, ValueError):
        pass
    code = fajlok.load(os.path.join(folder, "linearis.npy"))
    seen = felmeres.state(folder)  # az égboltfelmérés képe ugyanerről a helyről
    if seen and seen["van"] and seen["meret"] == [code.shape[1], code.shape[0]]:
        meta["felmeres"] = np.load(os.path.join(folder, "felmeres.npy"))
    meta["azonosito"] = tarolo.ident(folder)
    meta["kevero"] = kevero.Maps(folder)
    return code, meta


def decode(code, meta):
    """Vissza lebegőpontosra; a hiányzó rész a háttér szintjét kapja, hogy ne legyen éles perem."""
    img = (code.astype(np.float32) - 1) * np.float32((meta["top"] - meta["lo"]) / 65534) + np.float32(meta["lo"])
    empty = code[:, :, 1] == 0
    if empty.any():
        img[empty] = 0
    return img, empty


# ---- nyújtás ----

def mtf(m, x):
    return ((m - 1) * x) / ((2 * m - 1) * x - m)


def stretch(img, meta, target=0.20, clip=-2.8):
    lo, top = clip * meta["zaj"], meta["top"]
    m = mtf(target, -lo / (top - lo))
    x = np.clip((img - lo) / (top - lo), 0, 1)
    return np.clip(mtf(m, x), 0, 1).astype(np.float32)


def unstretch(st, meta, target=0.20, clip=-2.8):
    """A nyújtás visszafelé: 0..1 képből megint lineáris fény."""
    lo, top = clip * meta["zaj"], meta["top"]
    m = mtf(target, -lo / (top - lo))
    return (mtf(1 - m, st) * (top - lo) + lo).astype(np.float32)


def starless(img, meta, top=0, faint=True):
    """(csillagtalan lineáris kép, a csomó alakú fények helye) a csillagleszedő hálóval.
    Magára hagyva a háló a galaxisok valódi világos csomóit is elvinné, ezért csak ott dolgozhat, ahol a hagyományos módszer is csillagot lát, ahol a levett fény csillag alakú, és a nagyon fényes csillagok udvarában.
    faint: a halvány csillagokat is vigye-e. Csak akkor jó, ha a csillagok külön rétegre kerülnek: a régi csillagkicsinyítés eltüntetné őket."""
    base, mask = retegek.split(img, meta, top)
    if not mask.any():
        return base, None
    f = meta["fwhm"]
    st = stretch(img, meta)
    new = np.minimum(halo.scaled("csillag", st, f), st)  # a csillag helyén nem lehet fényesebb, mint volt
    edge = lambda q: cv2.GaussianBlur(cv2.dilate(q.astype(np.float32), np.ones((3, 3), np.uint8)), (0, 0), 1.0)
    near = edge(mask > 0)
    cut = unstretch(new, meta) - unstretch(st, meta)
    light = -cut @ retegek.WEIGHTS
    star, knot = csillagfeny.starlike(light, f, meta["zaj"], .25 * meta["top"])
    # a nagyon fényes csillag udvara messzebbre ér a korongjánál: ott gyűrű maradna
    more = csillagfeny.glare(light, f, .25 * meta["top"]) * (1 - knot)
    if faint:
        more = np.maximum(more, star)
    # a korongokról egyenként dönt, mert keverve a korong széle vagy egy darabja látszana: a háló képe kerül bele, vagy a hagyományos
    # kitöltés, ha a levett fény nem csillag alakú, vagy ha a háló a fény jó részét ott hagyta, mert ekkora csillagot még nem látott
    n, disc = cv2.connectedComponents((mask > 0).astype(np.uint8))
    total = lambda q: np.bincount(disc.ravel(), q.ravel(), n)
    found = np.maximum(light, 0)
    whole, got = total((img - base) @ retegek.WEIGHTS), total(found)
    failed = (got < .7 * whole) & (whole > 40 * meta["zaj"] * f * f)
    failed[0] = False
    core = np.zeros(n, bool)
    for i in np.nonzero(failed)[0]:  # a galaxis magját viszont joggal hagyta ott: annak a fénye lassan fogy, a csillagé gyorsan
        failed[i] = csillagfeny.steep(img, disc == i, f)
        core[i] = not failed[i]
    # külön csillagréteg nélkül a háló képe marad a csomó alatt is: a kitöltés mellől a csillagkicsinyítés a csomót is elvinné
    lumpy = (total(found * knot) > .5 * got) & ~core & faint
    lumpy[0] = False
    near_net = np.maximum(near - edge((failed | lumpy)[disc]), 0)
    step = img + cut - base  # lineárisan keverve a két rész súlya összesen legfeljebb 1, így a határukon sem vonhat le többet a csillagnál
    out = base + near_net[:, :, None] * step + ((1 - near) * more)[:, :, None] * np.minimum(step, 0)
    # a fényes csillag alatt a háló sima foltot hagy: kapjon a környezetével egyező szemcsét
    bare = np.clip((light / meta["zaj"] - 8) / 20, 0, 1) * np.maximum(near_net, (1 - near) * more)
    out += retegek._grain(img.shape, top) * np.float32(meta["zaj"] * .75) * bare[:, :, None]
    # csomót csak galaxison és ködön véd, az üres égen minden apró fény csillag
    return out.astype(np.float32), (knot > .5) & (cv2.GaussianBlur(base @ retegek.WEIGHTS, (0, 0), 4 * f) > 3 * meta["zaj"])


# ---- élesítés ----

def sharpen(img, meta, rounds=14):
    """Richardson-Lucy dekonvolúció a fényességen, a mért csillagmérettel. A zajos háttérhez nem nyúl,
    és a fényes csillagok körül nem enged sötét gyűrűt."""
    lum = img @ np.float32([0.3, 0.5, 0.2])
    noise = meta["zaj"] * 0.62
    base = 25 * noise
    data = np.maximum(lum + base, noise)
    s = max(0.6, meta["fwhm"] / 2.3548 * 0.8)
    size = int(2 * round(3.2 * s) + 1)
    blur = lambda a: cv2.GaussianBlur(a, (size, size), s, borderType=cv2.BORDER_REFLECT_101)
    est = data.copy()
    for _ in range(rounds):
        ratio = data / np.maximum(blur(est), noise)
        # a zaj szintjén lévő eltéréseket nem erősíti (csillapított változat)
        t = np.minimum(np.abs(ratio - 1) * data / (1.5 * noise), 1)
        est *= blur(1 + (ratio - 1) * t * t)
    floor = cv2.erode(cv2.GaussianBlur(data, (0, 0), 1.0), np.ones((5, 5), np.uint8))
    est = np.maximum(est, floor)
    smooth = cv2.GaussianBlur(lum, (0, 0), 1.6)
    mask = np.clip((smooth / noise - 1.2) / 5, 0, 1)
    mask = cv2.GaussianBlur(mask * mask * (3 - 2 * mask), (0, 0), 1.2)
    sat = np.clip((lum / meta["top"] - 0.55) / 0.3, 0, 1)
    new = lum + (est - base - lum) * mask * (1 - cv2.dilate(sat, np.ones((7, 7), np.uint8)))
    k = (new + base) / data
    return (img + base) * k[:, :, None] - base


# ---- zajszűrés ----

def _wavelets(ch, levels):
    """À trous hullámfelbontás: egyre durvább részletrétegek és a maradék."""
    out = []
    for j in range(levels):
        k = np.zeros(4 * 2 ** j + 1, np.float32)
        k[::2 ** j] = np.float32([1, 4, 6, 4, 1]) / 16
        low = cv2.sepFilter2D(ch, -1, k, k, borderType=cv2.BORDER_REFLECT_101)
        out.append(ch - low)
        ch = low
    return out, ch


# Szűrési erősség rétegenként, a finomtól a durváig. Egy 90 képes M 101-et szűrve és a 810 képes
# mélyhez hasonlítva ezek adták a legkisebb hibát; erősebb szűrés már valódi szerkezetet visz el.
LUMA = (1.5, 1.0, 0.5, 0.25)
CHROMA = (1.5, 2.0, 1.5, 1.5, 1.0, 0.5)
DETAIL = (0.0, 1.4, 2.0, 1.5, 0.7)  # részletkiemelés rétegenként, teljes élesítésnél


def bands(meta):
    """Rétegenkénti erősségek a kép léptékéhez: drizzle-nél vagy hosszú fókusznál minden részlet nagyobb pixelben,
    ezért a rétegek egy vagy két fokozattal durvábbra tolódnak. Visszaad: (fényesség, szín, részlet)."""
    s = int(np.clip(round(np.log2(max(meta["fwhm"], 1) / 3.2)), 0, 2))
    return (1.5,) * s + LUMA, ((1.5,) * s + CHROMA)[:6], ((0.0,) * s + DETAIL)[:6]


def _split(st):
    y = st @ np.float32([0.3, 0.5, 0.2])
    return y, st[:, :, 0] - y, st[:, :, 2] - y


def measure(st, empty, levels=(LUMA, CHROMA, DETAIL)):
    """Zajszint rétegenként a kép középső részén, hogy a sávok ugyanazzal a mércével dolgozzanak."""
    h, w = st.shape[:2]
    a, b = max(0, h // 2 - 900), max(0, w // 2 - 900)
    cut = st[a:a + 1800, b:b + 1800]
    ok = cv2.erode((~empty[a:a + 1800, b:b + 1800]).astype(np.uint8), np.ones((9, 9), np.uint8)) > 0
    dark = ok & (cut[:, :, 1] < np.percentile(cut[:, :, 1][ok], 70)) if ok.any() else ok
    if not dark.any():
        dark = np.ones(ok.shape, bool)
    out = []
    for ch, n in zip(_split(cut), (max(levels[0], levels[2], key=len), levels[1], levels[1])):
        out.append([1.4826 * float(np.median(np.abs(d[dark][::3]))) + 1e-7 for d in _wavelets(ch, len(n))[0]])
    return out


def true_noise(sigma, meta, levels, sharp=False):
    """Ha a képet köd vagy nagy galaxis tölti ki, a háttérből mért zajba a szerkezet is belekerül. A két félstack
    különbségében nincs szerkezet: ahol az jóval kisebb zajt mutat, az az igazi. Máshol marad a megszokott érték."""
    if "zajminta" not in meta:
        return sigma
    d, unit = meta["zajminta"]
    d = d.astype(np.float32) * np.float32(unit)
    clean = measure(stretch(sharpen(d, meta) if sharp else d, meta), np.zeros(d.shape[:2], bool), levels)
    return [[b if b < .85 * a else a for a, b in zip(p, q)] for p, q in zip(sigma, clean)]


def edge_noise(meta, top, shape, height):
    """Hányszor zajosabb a kép ott, ahol kevesebb képkocka fedi egymást; a jól fedett részen 1."""
    if "fedes" not in meta:
        return None
    f = _enlarge(meta["fedes"], top, shape, height)
    return None if f.min() > .8 else 1 / np.sqrt(np.clip(f / .85, .1, 1))


def noise_parts(st, sigma, levels=(LUMA, CHROMA, DETAIL), more=None):
    """A képből kivehető zaj: (fényesség, piros-, kékeltérés). Helyi Wiener-szűrés hullámrétegenként:
    ahol csak zaj van, ott mindent zajnak vesz, a szerkezetet meghagyja."""
    out, stars = [], None
    for k, (ch, noise, powers) in enumerate(zip(_split(st), sigma, (levels[0], levels[1], levels[1]))):
        total, seen = np.zeros_like(ch), []
        for j, (d, s, power) in enumerate(zip(_wavelets(ch, len(powers))[0], noise, powers)):
            s = s if more is None else s * more
            r = (3 if k == 0 and j < len(powers) - 2 else 5) + 2 * 2 ** j
            energy = np.maximum(cv2.blur(d * d, (r, r), borderType=cv2.BORDER_REFLECT_101), 0)  # a futó összeg kerekítése hajszálnyit nulla alá vihet
            keep = np.clip(1 - power * s * s / np.maximum(energy, 1e-12), 0, 1)
            if k == 0:  # egy-egy halvány csillag akkor is maradjon, ha a környéke üres
                keep = np.maximum(keep, np.clip((d / s - 3.5) / 2, 0, 1))
                seen.append(np.clip((np.sqrt(energy) / s - 5) / 4, 0, 1))
            elif j < len(stars):  # ahol a fényességben biztos részlet van, ott a színe is valódi
                keep = np.maximum(keep, stars[j])
            total += d * (1 - keep)
        out.append(total)
        stars = stars or seen
    return out


def net_noise(st, meta):
    """A saját zajszűrő háló által zajnak ítélt rész, ugyanabban a felbontásban, mint a hagyományos szűrőé."""
    y, r, b = _split(st - halo.scaled("zaj", st, meta["fwhm"]))
    # a köd nagy léptékű színe biztosan valódi: ezt a háló nem halványíthatja; az üres háttérben maradhat a szűrés
    s = 6 * meta["fwhm"]
    lum = cv2.GaussianBlur(_split(st)[0], (0, 0), s / 2)
    keep = np.clip((lum - .27) / .1, 0, 1)
    return [y, *(c - keep * cv2.GaussianBlur(c, (0, 0), s) for c in (r, b))]


def galaxy_colors(base, empty, meta):
    """Nagy színfoltok a galaxison: sima, lineáris térkép, amit hozzáadva eltűnnek; None, ha nincs elég fényes galaxis.
    A csillagok keverékének színe a narancs és a kék között mozog, zöld vagy bíbor felé nem: az ilyen folt az érzékelőtől vagy
    az égtől jön. A hideg-meleg eltérések nagy része viszont valódi, ezeket csak félig simítja. Az M 101-en az SDSS felmérés
    színeihez képest így 40%-kal kisebb a hiba. A kis csomók színe marad, mert csak a nagy lépték változik."""
    s, W = 3.5 * meta["fwhm"], retegek.WEIGHTS
    G = lambda a, q: cv2.GaussianBlur(a.astype(np.float32), (0, 0), q)
    ok = (~empty).astype(np.float32)
    A = G(base * ok[:, :, None], s) / np.maximum(G(ok, s), .05)[:, :, None]
    inside = ok > 0
    A -= np.median(A[inside][::7], 0)
    L = A @ W
    dark = L[inside & (L < np.percentile(L[inside], 60))]
    noise = 1.4826 * float(np.median(np.abs(dark - np.median(dark)))) + 1e-9
    n, lab, st, _ = cv2.connectedComponentsWithStats((inside & (L > max(6 * noise, .5 * meta["zaj"]))).astype(np.uint8))
    if n < 2:
        return None
    big = [k for k in range(1, n) if st[k, 4] > 60 * s * s / 12]  # kisebb foltból nem derül ki, mi a jellemző színe
    if not big:
        return None
    gal = np.isin(lab, big)
    a = A / np.maximum(L, 1e-6)[:, :, None]
    t, g = a[:, :, 2] - a[:, :, 0], a[:, :, 1] - (a[:, :, 0] + a[:, :, 2]) / 2  # hideg-meleg és zöld-bíbor eltérés
    x, y, w = t[gal], g[gal], L[gal]
    keep = np.ones(x.shape, bool)
    for _ in range(8):  # a zöld-bíbor a galaxis saját színsorán: egyenes a hideg-meleg függvényében
        k = np.polyfit(x[keep], y[keep], 1, w=np.sqrt(w[keep]))
        r = np.abs(y - np.polyval(k, x))
        keep = r < 2.5 * 1.4826 * np.median(r[keep]) + 1e-6
    k[0] = np.clip(k[0], -.5, .5)
    k[1] = np.average(y[keep] - k[0] * x[keep], weights=w[keep])
    m = L * gal
    wide = G(t * m, 2.3 * s) / np.maximum(G(m, 2.3 * s), 1e-6)
    t2 = wide + .5 * (t - wide)
    dt, dg = t2 - t, k[0] * t2 + k[1] - g
    red = -.5 * dg - .45 * dt  # a fényesség (0,3 0,5 0,2) nem változik
    D = np.stack([red, dg + red + dt / 2, red + dt], 2)
    edge = np.clip((L / max(6 * noise, .5 * meta["zaj"]) - .6) / .8, 0, 1) * (G(gal, s / 2) > .02)
    return G(D * (np.maximum(L, 0) * edge)[:, :, None], s / 2)


NET_FWHM = 6.5  # a nagyító háló ekkora csillagokhoz szokott: ez a Seestar képe kétszeres nagyításban
SHARP_FWHM = 3.25  # az élesítő hálóé: ugyanez az eredeti felbontáson
EMPTY = (.4, 1.6)  # jel/zaj, ami alatt a háló élesítése eltűnik, és ami fölött teljes: az üres háttér határa


def net_detail(y, fwhm):
    """Élesebb fényesség a nagyító hálóval, ugyanabban a méretben. y: (H, W), nyújtott kép. Csillagos képhez: ilyeneken tanult."""
    k = NET_FWHM / fwhm
    k = 1 if .85 < k < 1.2 else k
    h, w = y.shape
    up = y if k == 1 else np.clip(cv2.resize(y, (round(w * k), round(h * k)), interpolation=cv2.INTER_CUBIC), 0, 1)
    d = halo.run("nagyit", up[:, :, None].astype(np.float32))[:, :, 0] - up
    return np.clip(y + (d if k == 1 else cv2.resize(d, (w, h), interpolation=cv2.INTER_AREA)), 0, 1)


def net_starless(y, fwhm):
    """Ugyanez a csillagtalan réteghez: az élesítő háló csillagmentes képeken tanult, az eredeti rácson, ezért hűségesebb és gyorsabb. A kétszeres
    rácson lévő (drizzle-s) kép felére kicsinyítve megy bele: a finomabb rétegében úgyis csak zaj van."""
    k = SHARP_FWHM / fwhm
    k = 1 if .85 < k < 1.2 else .5 if .4 < k < .6 else k
    h, w = y.shape
    src = y if k == 1 else np.clip(cv2.resize(y, (max(8, round(w * k)), max(8, round(h * k))), interpolation=cv2.INTER_AREA if k < 1 else cv2.INTER_CUBIC), 0, 1)
    out = halo.run("eles", src[:, :, None].astype(np.float32))[:, :, 0]
    if k < 1:
        return np.clip(cv2.resize(out, (w, h), interpolation=cv2.INTER_CUBIC), 0, 1)
    return out if k == 1 else np.clip(y + cv2.resize(out - src, (w, h), interpolation=cv2.INTER_AREA), 0, 1)


def net_sharp(st, meta, stars=False):
    """Élesítés hálóval, amely az SDSS és az IPHAS éles galaxis- és ködképein tanult. Csak a fényességhez nyúl, a szín marad.
    stars: vannak-e csillagok is a képen."""
    y = _split(st)[0]
    new = net_detail(y, meta["fwhm"]) if stars or not halo.available("eles") else net_starless(y, meta["fwhm"])
    return np.clip(st * (new / np.maximum(y, 1e-3))[:, :, None], 0, 1)


def enlarge(code, meta, p):
    """Kész, vágott 8 bites kép hálóval élesítve, kétszeres méretben. A drizzle-s kép eleve a kétszeres rácson van, ott a méret marad.
    A Részletek csúszka itt nem számít, az élesítést a háló végzi. Ha a csillagok külön rétegen vannak, előbb az eredeti rácson élesít, és csak
    utána nagyít: az SDSS képéhez mérve ez a hűségesebb. Csillagos képnél a kettőt egy háló végzi."""
    p = {**DEFAULT, **(p or {}), "eles": 0.0, "haloe": 0, "zaj": 0.0}  # a fényesség zaját is ez a háló veszi ki
    apart = p["kulon"]  # a külön csillagok a háló után kerülnek rá, ugyanígy nagyítva
    first = apart and halo.available("eles")
    st, empty = develop(code, meta, p, (lambda c: np.dstack([mix(c, p, stars=False), csillagfeny.shine(star_light(c, p), c["cs"][1], p)])) if apart else None)
    st, empty = vagas.cut(st, p), vagas.cut(empty, p)
    k = 1 if meta["fwhm"] > 4.8 else 2
    h, w = st.shape[:2]
    maps = {n: vagas.cut(m, p) for n in kevero.needs(p) if meta.get("kevero") and (m := meta["kevero"].get(n)) is not None}
    out = np.empty((h * k, w * k, 3), np.uint8)
    for top in range(0, h, 512):
        lepes.part(top // 512 + 1, -(-h // 512))
        end, a = min(h, top + 512), max(0, top - 32)
        u = st[a:min(h, end + 32)]
        if first:
            u = np.dstack([net_sharp(u[:, :, :3], meta), u[:, :, 3:]])
        u = u if k == 1 else np.clip(cv2.resize(u, None, fx=k, fy=k, interpolation=cv2.INTER_CUBIC), 0, 1)
        lit = u[:, :, 3:] if apart else None
        u = u[:, :, :3] if apart else u
        u = tone(u if first else net_sharp(u, {"fwhm": meta["fwhm"] * k}, True), p)
        if kevero.active(p):
            u = kevero.combine(u, lit, {n: np.clip(cv2.resize(np.asarray(m[a:min(h, end + 32)], np.float32) / 65535, u.shape[1::-1], interpolation=cv2.INTER_CUBIC), 0, 1) for n, m in maps.items()}, p)
        else:
            u = u if lit is None else retegek.screen(u, lit)
        out[top * k:end * k] = (u[(top - a) * k:(end - a) * k] * 255 + .5).astype(np.uint8)
    lepes.part(1, 1)
    out[cv2.resize(empty.astype(np.uint8), (w * k, h * k), interpolation=cv2.INTER_NEAREST) > 0] = 0
    return out


FAINT = (1.5, 6)  # jel/zaj arány pixelenként: az első alatt teljes a simítás, a második fölött semmi


def faint(st, meta, snr=None):
    """Hol halvány a kép (0..1): ahol a környék fénye alig emelkedik ki egy pixel zajából. A nyújtott, csillagtalan képből."""
    near = cv2.GaussianBlur(st @ np.float32([0.3, 0.5, 0.2]), (0, 0), 3 * meta["fwhm"])
    lo, hi = (float(stretch(np.full((1, 1, 3), q * meta["zaj"], np.float32), meta)[0, 0, 0]) for q in snr or FAINT)
    t = np.clip((hi - near) / (hi - lo), 0, 1)
    return t * t * (3 - 2 * t)


def mottle(st, gain, meta):
    """A háló élesítéséből (gain) az a rész, ami az üres háttérben csak folt. A halvány csomóknál, ahol a háló egyértelműen talált valamit,
    nulla: a foltok ereje a négy próbagalaxison a pixelzaj 0,03-0,3-szerese, a valódi csomóké 1,9-3-szoros."""
    one = float(np.diff(stretch(np.float32([0, meta["zaj"]]).reshape(1, 2, 1).repeat(3, 2), meta)[0, :, 0])[0])
    found = np.clip((np.abs(cv2.GaussianBlur(gain, (0, 0), .4 * meta["fwhm"])) / one - .3) / .3, 0, 1)
    size = 2 * round(meta["fwhm"] / 2) + 1
    found = cv2.GaussianBlur(cv2.dilate(found, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (size, size))), (0, 0), .3 * meta["fwhm"])
    return faint(st, meta, EMPTY) * (1 - found) * gain


def enhance(st, sigma, levels=(LUMA, CHROMA, DETAIL)):
    """Részletkiemelés: a galaxiskarok és ködszálak méretű szerkezeteket erősíti ott, ahol jóval a zaj fölött vannak.
    A csillagtalan rétegen dolgozik, így a csillagok körül nem hagy sötét gyűrűt."""
    y = _split(st)[0]
    add = np.zeros_like(y)
    for j, (d, s, g) in enumerate(zip(_wavelets(y, len(levels[2]))[0], sigma[0], levels[2])):
        if g:
            r = 5 + 4 * 2 ** j
            snr = np.sqrt(np.maximum(cv2.blur(d * d, (r, r), borderType=cv2.BORDER_REFLECT_101), 0)) / s
            add += g * d * np.clip((snr - 1.6) / 2.5, 0, 1)
    new = np.clip(y + add, 0, 1)
    return np.clip(st * (new / np.maximum(y, 1e-3))[:, :, None], 0, 1)


def dark_lanes(st, sigma, fwhm):
    """A sötét porsávok és ködfoltok mélysége. Morfológiai zárás: csak azt tölti fel, amit több oldalról fényesebb rész
    vesz körül, így a galaxis szélén kívülre nem kerül sötét perem. Két méretben keres, a zajnál kisebbet kihagyja."""
    y = cv2.GaussianBlur(_split(st)[0], (0, 0), max(1.0, fwhm * .35))
    out = np.zeros_like(y)
    for size, share in ((3.5 * fwhm, .55), (8 * fwhm, .45)):
        out += share * (-retegek._open(-y, size) - y)
    noise = sigma[0][min(1, len(sigma[0]) - 1)]
    out = np.maximum(out - 2 * noise, 0)
    return cv2.GaussianBlur(out * np.clip((y - .24) / .12, 0, 1), (0, 0), max(.8, fwhm * .25))


# ---- háttér ----

def background(img, empty, meta):
    """A háttér lassan változó színfoltjai és átmenetei: harmadfokú felület csatornánként, a fényes részek nélkül.
    Visszaad: együtthatók (3, 10), a kép méretétől független koordinátákon."""
    h, w = img.shape[:2]
    cell = max(24, max(h, w) // 40)
    ny, nx = h // cell, w // cell
    if ny < 5 or nx < 5:
        return None
    part = lambda a: a[:ny * cell, :nx * cell].reshape(ny, cell, nx, cell, *a.shape[2:]).swapaxes(1, 2).reshape(ny, nx, cell * cell, *a.shape[2:])
    grid = np.median(part(img)[:, :, ::4], axis=2)
    good = part(empty).mean(2) < 0.05
    yy, xx = np.mgrid[0:ny, 0:nx]
    A = _basis((xx.ravel() + .5) * cell / w - .5, (yy.ravel() + .5) * cell / h - .5)
    lum, ok = (grid @ np.float32([0.3, 0.5, 0.2])).ravel().astype(np.float64), good.ravel().copy()
    for _ in range(12):  # a galaxis és a köd fokozatosan kiesik
        if ok.sum() < 40:
            return None
        k, *_ = np.linalg.lstsq(A[ok], lum[ok], rcond=None)
        res = lum - A @ k
        s = 1.4826 * np.median(np.abs(res[ok] - np.median(res[ok]))) + 0.02 * meta["zaj"]
        new = good.ravel() & (res < 1.8 * s) & (res > -4 * s)
        if (new == ok).all():
            break
        ok = new
    if ok.sum() < 0.25 * good.sum():
        return None
    coef = np.linalg.lstsq(A[ok], grid.reshape(-1, 3)[ok], rcond=None)[0]
    return coef.T.astype(np.float32)


def survey_background(img, empty, meta):
    """Háttér az égboltfelméréshez mérve: (felület együtthatói, maradék térkép), vagy None. A képen lévő valódi fényt a
    felmérés mutatja meg, ezért itt a sima felületnél finomabb hibák, sávok és foltok is levonhatók."""
    h, w = img.shape[:2]
    cell = max(24, max(h, w) // 40)
    ny, nx = h // cell, w // cell
    if "felmeres" not in meta or ny < 5 or nx < 5:
        return None
    part = lambda a: a[:ny * cell, :nx * cell].reshape(ny, cell, nx, cell, *a.shape[2:]).swapaxes(1, 2).reshape(ny * nx, cell * cell, *a.shape[2:])
    ref = meta["felmeres"]
    ref = cv2.resize(np.where(np.isfinite(ref), ref, -1e9), (w, h), interpolation=cv2.INTER_LINEAR).reshape(h, w, -1)
    grid = np.median(part(img)[:, ::4], 1).astype(np.float64)
    seen = np.median(part(ref)[:, ::4], 1)
    seen = np.where(seen < -1e6, np.nan, seen)
    good = part(empty).mean(1) < .05
    yy, xx = np.mgrid[0:ny, 0:nx]
    A = _basis((xx.ravel() + .5) * cell / w - .5, (yy.ravel() + .5) * cell / h - .5)
    got = felmeres.surface(grid, good, A, seen)
    if got is None:
        return None
    rest = felmeres.leftover(grid, good, A, seen, *got, (ny, nx))
    # a rács a kép szélén lévő csonka cellákat nem fedi: a térkép a teljes képre nyúlik
    if rest is not None:
        rest = cv2.warpAffine(rest, np.float32([[w / (nx * cell), 0, 0], [0, h / (ny * cell), 0]]), (nx, ny), flags=cv2.INTER_LINEAR | cv2.WARP_INVERSE_MAP, borderMode=cv2.BORDER_REPLICATE)
    return got[0], rest


def level(img, info, top, height):
    """A kimért háttér levonása egy sávból."""
    if info["coef"] is not None:
        flatten(img, info["coef"], top, height)
    if info.get("rest") is not None:
        img -= _enlarge(info["rest"], top, img.shape[:2], height)
    return img


def _basis(x, y):
    return np.stack([np.ones_like(x), x, y, x * x, x * y, y * y, x ** 3, x * x * y, x * y * y, y ** 3], -1)


def flatten(img, coef, top, height):
    """A háttérfelület levonása egy sávból; top: a sáv kezdete a teljes képen."""
    h, w = img.shape[:2]
    x = (np.arange(w, dtype=np.float32) + .5) / w - .5
    for a in range(0, h, 256):
        y = (np.arange(top + a, top + min(h, a + 256), dtype=np.float32) + .5) / height - .5
        img[a:a + 256] -= _basis(*np.meshgrid(x, y)).astype(np.float32) @ coef.T
    return img


# ---- szintek és szín (a böngésző is ezt számolja) ----

def _soft_top(x, y):
    """Ami 1 fölé menne, az a fényességét (y) megtartva fakuljon, ne vágódjon le."""
    m = x.max(2, keepdims=True)
    return np.where(m > 1, y + (x - y) * np.clip((1 - y) / np.maximum(m - y, 1e-6), 0, 1), x)


def real_colors(st, back, amount):
    """A lineáris fény színaránya a nyújtott fényességen. A nyújtás y = x / (x + m) alakú, ezért y / (1 - y) a fénnyel
    arányos: a színarány visszaszámolható belőle. A háttér közelében fokozatosan megszűnik, ott csak zajt emelne ki."""
    st = np.clip(st, 0, 0.999)
    q, qb = st / (1 - st), back / (1 - back)
    y, light = (st @ retegek.WEIGHTS)[:, :, None], (q @ retegek.WEIGHTS)[:, :, None]
    ratio = np.clip((q - qb) / np.maximum(light - qb, 1e-3), 0, 3)
    w = np.clip((y - back) / 0.12, 0, 1)
    w = w * w * (3 - 2 * w) * np.float32(amount)
    return np.clip(_soft_top(st + w * (y * ratio - st), y), 0, 1)


def balance(st, back, warm, tint):
    """Színhőmérséklet és árnyalat. A szorzók a lineáris fényre hatnak (y / (1 - y) azzal arányos), a háttér
    fölötti részre, ezért a háttér semleges marad. warm > 0: melegebb, tint > 0: bíborabb."""
    gain = np.float32([2 ** (.8 * warm + .25 * tint), 2 ** (-.5 * tint), 2 ** (-.8 * warm + .25 * tint)])
    st = np.clip(st, 0, 0.999)
    qb = back / (1 - back)
    q = np.maximum(qb + (st / (1 - st) - qb) * gain, 0)
    return q / (1 + q)


def hues(x, p):
    """A telítettség színenként: a hat szín között a színkörön egyenletesen vált."""
    s = np.float32([p[k] for k in HUES])
    r, g, b = x[:, :, 0], x[:, :, 1], x[:, :, 2]
    top, low = x.max(2), x.min(2)
    d = np.maximum(top - low, 1e-6)
    h = np.where(top == r, ((g - b) / d) % 6, np.where(top == g, (b - r) / d + 2, (r - g) / d + 4))
    i = np.minimum(h.astype(np.int32), 5)
    t = h - i
    k = 1 + s[i] * (1 - t) + s[(i + 1) % 6] * t
    y = x @ retegek.WEIGHTS
    return np.where((top - low > 1e-6)[:, :, None], np.clip(y[:, :, None] + (x - y[:, :, None]) * k[:, :, None], 0, 1), x)


def lift_faint(x, level, amount, guard=0.4):
    """A háttér szintje fölötti halvány részek kiemelése, a színek arányának megtartásával. A görbe arcsinh, a guard
    fölött viszont egyenes, így a galaxisok magja és a ködök fényes része nem laposodik el."""
    y = (x @ retegek.WEIGHTS)[:, :, None]
    d = np.float32(np.exp(4.6 * amount) - 1)
    at, slope = np.arcsinh(d * guard), d / np.sqrt(1 + (d * guard) ** 2)
    u = np.maximum(y - level, 0) / (1 - level)
    f = np.where(u <= guard, np.arcsinh(d * u), at + slope * (u - guard)) / (at + slope * (1 - guard))
    up = level + (1 - level) * f
    up = np.where(y > level, up, y)
    return np.clip(_soft_top(x * (up / np.maximum(y, 1e-4)), up), 0, 1)


def tone(st, p):
    f = p["sima"]  # sima háttérnél a háttér a feketepontra kerül, a világosságát pedig a saját csúszkája adja
    back = 0.2 + f * (FLAT - 0.2)  # a háttér szintje a nyújtott képen
    if p["hofok"] or p["arny"]:
        st = balance(st, back, p["hofok"], p["arny"])
    if p["valodi"] > 0:
        st = real_colors(st, back, p["valodi"])
    lo = p["fekete"] + f * max(0, FLAT - p["fekete"])
    hi = max(p["feher"], lo + 0.01)
    x = np.clip((st - lo) / (hi - lo), 0, 1) ** np.float32(1 / p["kozep"])
    if abs(p["telit"] - 1) > 1e-6:
        y = (x @ np.float32([0.3, 0.5, 0.2]))[:, :, None]
        k = np.float32(p["telit"])
        if k > 1:  # erősítéskor a sötét háttér színzaja ne élénküljön
            k = 1 + (k - 1) * np.clip((y - 0.12) / 0.25, 0, 1)
        x = np.clip(y + (x - y) * k, 0, 1)
    if p["zoldki"] > 0:  # a zöld legfeljebb a piros és a kék átlaga: csillagászati képen a tiszta zöld szinte mindig zaj
        g = np.minimum(x[:, :, 1], (x[:, :, 0] + x[:, :, 2]) / 2)
        x = np.stack([x[:, :, 0], x[:, :, 1] + np.float32(p["zoldki"]) * (g - x[:, :, 1]), x[:, :, 2]], 2)
    if any(p[k] for k in HUES):
        x = hues(x, p)
    floor = np.float32(f * p["vilag"])
    x = floor + (1 - floor) * x if floor > 0 else x
    if p["kiemel"] > 0:
        level = max(0.0, min(1.0, (back - lo) / (hi - lo))) ** (1 / p["kozep"])
        x = lift_faint(x, float(floor + (1 - floor) * level), p["kiemel"])
    return x


# ---- teljes folyamat ----

def leak(img, noise):
    """Kétsávos képen a hidrogén fényének hányada a zöld és a kék csatornában a piroshoz képest, és az OIII erősítése.
    A zöld és a kék pixelek a Hα-t és a szűrőn szintén átjutó Hβ-t is látják; ahol a legkisebb az arány, ott csak
    hidrogén világít. img: csillagtalan, háttér nélküli kép."""
    x = cv2.GaussianBlur(img, (0, 0), 1.5)
    r = x[:, :, 0]
    bright = r > 40 * noise
    if bright.sum() < 1500:
        return 0.45, 0.35, 1.5  # kevés köd a méréshez: óvatos, jellemző érték
    g, b = (float(np.clip(np.percentile((x[:, :, c] / np.maximum(r, 1e-6))[bright], 2), .1, 1.1)) for c in (1, 2))
    o = .6 * (x[:, :, 1] - g * r) + .4 * (x[:, :, 2] - b * r)
    up = float(np.clip(.7 * np.percentile(r[bright], 80) / max(np.percentile(o[bright], 80), 1e-6), 1, 4))
    return g, b, up


def palette(img, kind, hydrogen=None, noise=1.0):
    """Kétsávos (LP) szűrő képeiből Hα és OIII. A Hα a piros csatorna; az OIII a zöldben és a kékben van, amelyekből
    előbb le kell vonni a beléjük szivárgó hidrogént (hydrogen: a leak() eredménye).
    1: vörös Hα és kékeszöld OIII, 2: csak Hα, 3: csak OIII, 4: Hubble-szerű. Az igazi Hubble-palettában a kén (SII) a
    piros, a Hα a zöld, az OIII a kék; kén nélkül a hidrogén aranysárga, és ahol az oxigén az erősebb, ott kék."""
    if not kind:
        return img
    g, b, up = hydrogen or (0, 0, 1)
    ha = img[:, :, 0]
    raw = 0.6 * img[:, :, 1] + 0.4 * img[:, :, 2]
    o3 = raw - np.float32(.6 * g + .4 * b) * ha
    if up != 1:  # a legerősebb hidrogéngerinceknél se legyen lyuk, maradjon meg a halvány szerkezet
        o3 = np.maximum(o3, np.minimum(.18 * raw, raw)) * np.float32(up)
    if kind == 1:
        return np.stack([ha, 0.12 * ha + 0.88 * o3, o3], 2)
    if kind == 4:
        n = np.float32(6 * noise)
        a, o = np.maximum(ha, 0), np.maximum(o3, 0)
        share = cv2.GaussianBlur((o + n) / (a + o + 2 * n), (0, 0), 1.5)  # az oxigén aránya; a zajban fele-fele
        t = np.clip((share - .2) / .5, 0, 1)
        return np.stack([ha * (1 - .7 * t) + .15 * o3 * t, .58 * ha * (1 - t) + .95 * o3 * t, .08 * ha * (1 - t) + 1.5 * o3 * t], 2)
    return np.repeat((ha if kind == 2 else o3)[:, :, None], 3, 2)


def _level(meta, y):
    """Az a lineáris érték, amelyet a nyújtás y fényességűre visz."""
    g = np.linspace(0, meta["top"], 20001, dtype=np.float32)
    s = stretch(np.repeat(g[:, None, None], 3, 2), meta)[:, 0, 0]
    return float(g[min(len(g) - 1, int(np.searchsorted(s, y)))])


def prepare(code, meta, p):
    """Közös mérések az egész képhez: háttérfelület, zajszintek és a fényes részek térképe."""
    h, w = code.shape[:2]
    info = dict(coef=None, sigma=None, sharp=None, hdr=None, flat=None, leak=None, rest=None, folt=None, csillag=None, udvar=None)
    if p["hatter"] or p["hdr"] > 0 or p["folt"] > 0 or p["sima"] > 0 or p["paletta"] or p["kulon"]:
        mini, m, k = small(code, meta, 1100)
        img, empty = decode(np.asarray(mini), m)
        if p["hatter"]:
            lepes.tell("Háttér mérése az égboltfelméréshez" if p["hatter"] == 2 else "Háttér átmeneteinek mérése")
            sky = survey_background(retegek.split(img, m)[0], empty, m) if p["hatter"] == 2 else None
            info["coef"], info["rest"] = sky or (background(img, empty, m), None)
            level(img, info, 0, img.shape[0])
        if p["paletta"]:
            info["leak"] = leak(retegek.split(img, m)[0], m["zaj"])
        if p["folt"] > 0 and not p["paletta"]:
            info["folt"] = galaxy_colors(retegek.split(img, m)[0], empty, m)
        if p["kulon"]:
            lepes.tell("Csillagok fényudvarának mérése")
            own = img if p["paletta"] in (1, 4) else palette(img, p["paletta"], info["leak"], m["zaj"])
            plain = retegek.split(own, m)[0]
            stars = retegek.find_stars(own @ retegek.WEIGHTS, m["zaj"] * .62, m["fwhm"], m["top"])
            stars = stars[stars[:, 2] > 2 * m["fwhm"]]
            stars = stars[np.argsort(-stars[:, 2])][:120, :2] / k

            def pick(a, b, c, d):
                x, gap = decode(np.asarray(code[a:b]), meta)
                level(x, info, a, h)
                x, gap = x[:, c:d], gap[:, c:d]
                return (x if p["paletta"] in (1, 4) else palette(x, p["paletta"], info["leak"], meta["zaj"])), gap
            info["udvar"] = csillagfeny.glows(pick, stars if p["udvar"] else stars[:0], meta, (h, w))
        if p["hdr"] > 0 or p["sima"] > 0:
            lepes.tell("Köd és galaxis megkeresése")
            if p["kulon"]:  # az udvar ne számítson ködnek; a halvány csillagok levétele itt viszont az apró galaxisokat is elvinné
                base = csillagfeny.dim(plain, info["udvar"] * np.r_[k, k, np.tile([k] + [1] * 12, csillagfeny.RINGS)])
                base = palette(base, p["paletta"], info["leak"], m["zaj"]) if p["paletta"] in (1, 4) else base
            else:
                base = retegek.split(palette(img, p["paletta"], info["leak"], m["zaj"]), m)[0]
        if p["hdr"] > 0:
            smooth, b0 = retegek.hdr_map(base, m, _level(meta, 0.62))
            if (smooth > b0).any():
                info["hdr"] = smooth, b0
        if p["sima"] > 0:
            smooth = None if p["hatter"] else background(base, empty, m)
            # a felismerést egy lassú átmenet se zavarja meg, akkor sem, ha a kiegyenlítés ki van kapcsolva
            objs = retegek.objects(base if smooth is None else flatten(base.copy(), smooth, 0, base.shape[0]), empty, m["zaj"])
            if ((objs < .02) & ~empty).mean() > .05:  # ha a köd az egész képet kitölti, nincs mit simítani
                info["flat"] = objs, retegek.blotches(base, objs)
    if p["zaj"] > 0 or p["szin"] > 0 or p["halk"] > 0 or p["eles"] > 0 or p["porsav"] > 0 or p["kulon"] or info["flat"]:
        lepes.tell("Zaj mérése")
        a = max(0, h // 2 - 900)
        img, empty = decode(np.asarray(code[a:a + 1800]), meta)
        level(img, info, a, h)
        if p["kulon"]:
            info["csillag"] = csillagfeny.shape(img, retegek.split(img, meta)[0], meta)
        img = retegek.split(palette(img, p["paletta"], info["leak"], meta["zaj"]), meta)[0]
        st = stretch(img, meta)
        info["sigma"] = measure(st, empty, bands(meta))
        if not p["paletta"]:
            info["sigma"] = true_noise(info["sigma"], meta, bands(meta))
        if info["flat"]:  # a foltok a nyújtott képen, a háttér közös szintjéhez mérve
            objs, spots = info["flat"]
            sky = (_enlarge(objs, a, img.shape[:2], h) < .02) & ~empty
            v0 = float((st @ retegek.WEIGHTS)[sky].mean()) if sky.mean() > .01 else float(stretch(np.zeros((1, 1, 3), np.float32), meta)[0, 0, 0])
            spots = stretch(spots, meta)
            low = cv2.resize(objs, spots.shape[1::-1]) < .02
            spots = spots - float(np.median((spots @ retegek.WEIGHTS)[low]))
            info["flat"] = objs, np.clip(spots, -0.08, 0.08), v0  # ennél erősebb már nem folt, hanem valódi fény
        if p["eles"] > 0:
            info["sharp"] = measure(stretch(sharpen(img, meta), meta), empty, bands(meta))
            if not p["paletta"]:
                info["sharp"] = true_noise(info["sharp"], meta, bands(meta), True)
    return info


def _enlarge(small, top, shape, height):
    """Az egész képről készült kis térkép egy sávja teljes felbontásban."""
    h, w = shape
    xs, ys = np.meshgrid((np.arange(w, dtype=np.float32) + .5) * small.shape[1] / w - .5,
                         (np.arange(top, top + h, dtype=np.float32) + .5) * small.shape[0] / height - .5)
    return cv2.remap(small, xs, ys, cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)


def components(code, meta, info, p, top=0, height=None):
    """A csúszkáktól független részek: a csillagtalan kép nyújtva és élesítve, a belőlük kivehető zaj,
    a fényes magok szorzója, és a csillagréteg eredeti, visszafogott és színes változata."""
    img, empty = decode(np.asarray(code), meta)
    level(img, info, top, height or code.shape[0])
    own = img if p["paletta"] in (1, 4) else None  # színes palettánál a csillagok megtartják a saját színüket
    img = palette(img, p["paletta"], info.get("leak"), meta["zaj"])
    out = dict(empty=empty, na=None, b=None, nb=None, g=None, s=None, ss=None, sc=None, flat=None, d=None, f=None, z=None, cs=None, lista=None)
    if not any(p[k] > 0 for k in SPLIT):
        return dict(out, a=stretch(img, meta))
    noise = p["zaj"] > 0 or p["szin"] > 0 or p["halk"] > 0
    lepes.tell("Csillagok leválasztása")
    if p["halocs"] and halo.available("csillag"):  # a háló a természetes színű képet ismeri, ezért a paletta utána jön
        full = img if own is None else own
        rest, knots = starless(full, meta, top, bool(p["kulon"]))
        base = rest if own is None else palette(rest, p["paletta"], info.get("leak"), meta["zaj"])
    else:
        base, mask = retegek.split(img, meta, top)
        full, rest = img, base
        if own is not None:
            full, (rest, mask2) = own, retegek.split(own, meta, top)
    if p["kulon"]:
        # a halvány csillagok is a csillagrétegre kerülnek, a réteg pedig a nyújtás előtti képből, kivonással készül
        psf, drawn = info["csillag"], p["halocs"] and halo.available("csillag")
        if not drawn:
            mask = mask if own is None else mask2
        rest = csillagfeny.dim(rest.copy(), info["udvar"], top)
        new, hit = csillagfeny.clean(full, rest, None if drawn else mask, empty, meta, psf, top, knots if drawn else None)
        base = new if own is None else palette(new, p["paletta"], info.get("leak"), meta["zaj"])
        rest = new
        out["cs"] = [csillagfeny.layer(full, rest, meta, psf), csillagfeny.natural(meta, mtf)]
        lepes.tell("Csillagok mérése")  # mindig, hogy a kerek csillagok kapcsolója azonnal hasson
        stars, glow = csillagfeny.measure(full, rest, hit, meta, psf)
        out["lista"] = [stars, psf["rovid"], meta["zaj"] * .62 / meta["top"], glow]
    out["a"] = stretch(base, meta)
    out["s"] = retegek.star_layer(stretch(full, meta), stretch(rest, meta))
    if p["kulon"]:
        img, full, rest, new, hit = base, None, None, None, None  # innentől csak az alap kell, a többi helye felszabadul
    levels = bands(meta)
    smart = p["halo"] and halo.available("zaj")
    more = edge_noise(meta, top, img.shape[:2], height or img.shape[0]) if noise and not smart else None
    if noise:
        lepes.tell("Zajszűrés")
        out["na"] = net_noise(out["a"], meta) if smart else noise_parts(out["a"], info["sigma"], levels, more)
    if p["folt"] > 0 and info.get("folt") is not None:
        out["z"] = stretch(base + _enlarge(info["folt"], top, img.shape[:2], height or img.shape[0]), meta) - out["a"]
    if p["halk"] > 0:
        out["f"] = faint(out["a"], meta)
    if p["eles"] > 0:
        lepes.tell("Részletek élesítése")
        if p["haloe"] and halo.available("nagyit"):
            out["b"] = enhance(net_sharp(out["a"], meta), info["sharp"], levels)
            if noise:
                # a háló a zajt is levonta a fényességből: még egy szűrés már a visszahozott részletet vinné el, ezért csak a színzaj marad;
                # az üres háttérben viszont nincs mit élesíteni, ott a szűrt eredeti jön vissza, különben a háló foltjai látszanának
                y, clean = _split(out["b"])[0], _split(out["a"])[0] - out["na"][0]
                out["nb"] = [mottle(out["a"], y - clean, meta), out["na"][1], out["na"][2]]
        else:
            out["b"] = enhance(stretch(sharpen(base, meta), meta), info["sharp"], levels)
        if noise and out["nb"] is None:
            lepes.tell("Az élesített kép zajszűrése")
            out["nb"] = net_noise(out["b"], meta) if smart else noise_parts(out["b"], info["sharp"], levels, more)
    lepes.tell("Fényes részek és csillagok befejezése")
    if p["porsav"] > 0:
        out["d"] = dark_lanes(out["a"], info["sigma"], meta["fwhm"])
    if info["hdr"] is not None and p["hdr"] > 0:
        smooth, b0 = info["hdr"]
        big = _enlarge(smooth, top, img.shape[:2], height or img.shape[0])
        dim = stretch(base * retegek.hdr_gain(base, big, b0, meta)[:, :, None], meta)
        out["g"] = np.clip((dim @ retegek.WEIGHTS) / np.maximum(out["a"] @ retegek.WEIGHTS, 1e-3), 0.05, 1.6)
    if info["flat"] and p["sima"] > 0:
        objs, spots, v0 = info["flat"]
        size = img.shape[:2], height or img.shape[0]
        objs = _enlarge(objs, top, *size)
        # a csillagok körüli körökben ott marad a nyers zaj: ami nem emelkedik ki belőle, az a sima háttéren zavarna
        y = cv2.GaussianBlur(np.maximum(out["s"], 0) @ retegek.WEIGHTS, (0, 0), max(1.0, meta["fwhm"] * .35))
        t = np.clip((y - .03) / .07, 0, 1)
        out["flat"] = objs, _enlarge(spots, top, *size), v0, np.maximum(objs, t * t * (3 - 2 * t))
    if (p["csillag"] > 0 or p["eles"] > 0) and not p["kulon"]:
        out["ss"] = retegek.shrink(out["s"], meta["fwhm"])
    if p["csszin"] > 0 and not p["kulon"]:
        out["sc"] = retegek.star_colors(full, rest, out["s"], meta)
    return out


def mix(c, p, stars=True):
    """A részek összekeverése a csúszkák szerint; stars=False: csillagok nélkül."""
    e, z, s, q, k = (np.float32(p[n]) for n in ("eles", "zaj", "szin", "csillag", "csszin"))
    if c["s"] is None:
        return c["a"].copy()
    sh = e  # az élesítés erőssége
    if p["halk"] > 0 and c["f"] is not None:  # a halvány részeken erősebb a szűrés és nincs élesítés, a fényeseken a csúszkák szerint
        soft = np.float32(p["halk"]) * c["f"]
        z, s, sh = z + soft * (1 - z), s + soft * (1 - s), e * (1 - soft)
    st = c["a"].copy() if e == 0 else c["a"] + (sh if np.ndim(sh) == 0 else sh[:, :, None]) * (c["b"] - c["a"])
    if np.any(z > 0) or np.any(s > 0):
        y, r, b = c["na"] if e == 0 else [u + sh * (v - u) for u, v in zip(c["na"], c["nb"])]
        st[:, :, 0] -= z * y + s * r
        st[:, :, 1] -= z * y - s * (0.6 * r + 0.4 * b)
        st[:, :, 2] -= z * y + s * b
    if p["folt"] > 0 and c["z"] is not None:
        st += np.float32(p["folt"]) * c["z"]
    f = np.float32(p["sima"]) if c["flat"] else 0
    if f > 0:
        objs, spots, v0, near = c["flat"]
        # a foltok levonása (a fényes részeken a nyújtás meredeksége szerint kevesebb), majd ami nem tárgy, az egyszínű lesz
        st -= f * spots * (np.clip(1 - st, 0, 1) / (1 - v0)) ** 2
        st = v0 + (st - v0) * (1 - f * (1 - objs))[:, :, None]
        # ahol a tárgy alig emelkedik ki, ott a színe még a háttér foltjaiból jön
        y = (st @ retegek.WEIGHTS)[:, :, None]
        t = np.clip((cv2.GaussianBlur(y, (0, 0), 3) - v0) / 0.05, 0, 1)[:, :, None]
        st = y + (st - y) * (1 - f * (1 - t))
    if p["porsav"] > 0 and c["d"] is not None:
        y = np.maximum(st @ retegek.WEIGHTS, 1e-3)
        st *= np.clip(1 - np.float32(1.6 * p["porsav"]) * c["d"] / y, .25, 1)[:, :, None]
    if p["hdr"] > 0 and c["g"] is not None:
        st *= (c["g"] ** np.float32(p["hdr"]))[:, :, None]
    if f > 0:
        low = v0 + f * (min(FLAT, v0) - v0)
        st = low + (st - v0) * ((1 - low) / (1 - v0))
    np.clip(st, 0, 1, out=st)
    if not stars:
        return st
    stars = c["s"] if not f else c["s"] * (1 - f * (1 - near))[:, :, None]
    # az élesítés a csillagokat is összehúzza egy kicsit; a külön csúszka ezt folytatja
    thin = 0.45 * e
    if k > 0:
        stars = stars + k * (c["sc"] - stars)
    if thin > 0:
        ratio = np.maximum(c["ss"], 0) @ retegek.WEIGHTS / np.maximum(np.maximum(c["s"], 0) @ retegek.WEIGHTS, 1e-4)
        stars = stars * (1 + thin * (np.clip(ratio, 0, 1) - 1))[:, :, None]
    full = np.clip(retegek.screen(st, stars), 0, 1)
    if q > 0:  # Blanshan-féle kicsinyítés: a csillagtalan képnél sosem lesz sötétebb, ezért nem hagy gyűrűt
        v = np.float32(.5 - .42 * q)
        S, L = full @ retegek.WEIGHTS, st @ retegek.WEIGHTS
        new = 1 - (1 - S) * ((1 - v) - (1 - 2 * v) * L) / ((1 - v) - (1 - 2 * v) * S)
        full = st + (full - st) * np.where(S > L + 1e-4, np.clip((new - L) / np.maximum(S - L, 1e-4), 0, 1), 1)[:, :, None]
    return full


def star_light(c, p):
    """A külön csillagréteg nyújtás előtti fénye: a felvett, vagy kérésre a kereken újrarajzolt csillagok."""
    if p["kerek"] and c.get("lista"):
        x = csillagfeny.draw(c["lista"][0], p["csmeret"], c["a"].shape[:2], *c["lista"][1:])
    else:
        x = c["cs"][0]
        if p["csmeret"] < 1 and c.get("lista"):
            x = csillagfeny.shrink(x, c["lista"][1], c["lista"][2], p["csmeret"])
    return csillagfeny.feather(x, c["lista"][1], p["cslagy"]) if c.get("lista") else x


def picture(c, p):
    """A kész kép 0..1 között a részekből, szintekkel és színekkel."""
    mixed, maps = kevero.active(p), c.get("reteg") or {}
    if not (p["kulon"] and c.get("cs")):
        out = tone(mix(c, p), p)
        return kevero.combine(out, None, maps, p) if mixed else out
    out, light, f = mix(c, p, stars=False), star_light(c, p), c["cs"][1]
    for i in range(0, len(out), 256):  # képpontonkénti számolás: sávokban kevesebb memória kell hozzá
        obj, stars = tone(out[i:i + 256], p), csillagfeny.shine(light[i:i + 256], f, p)
        out[i:i + 256] = kevero.combine(obj, stars, {k: v[i:i + 256] for k, v in maps.items()}, p) if mixed else retegek.screen(obj, stars)
    return out


def with_maps(c, meta, p, a=0, b=None):
    """A részek mellé a keverő bekapcsolt külön rétegei, ugyanarra a sávra."""
    maps = meta.get("kevero")
    return {**c, "reteg": maps.rows(p, a, b)} if maps and kevero.needs(p) else c


def develop(code, meta, p, finish=None):
    """Teljes méretű kép szintek nélkül: (kép 0..1, üres rész). Nagy képnél sávokban, hogy elférjen a memóriában.
    finish(részek): ha meg van adva, sávonként ez készíti a kimenetet a keverés helyett."""
    finish = finish or (lambda c: mix(c, p))
    h, w = code.shape[:2]
    store = tarolo.find(meta.get("azonosito"), (h, w), p, [k for k in SPLIT if p[k] > 0])
    full, info = store.look(p) if store else p, None

    def parts(n, a=0, b=h):
        """Egy sáv részei: a tárolóból, vagy kiszámolva és eltéve."""
        nonlocal info
        if store and store.ready:
            lepes.tell("Korábbi eredmény betöltése")
            if (c := store.load(n)) is not None:
                return with_maps(c, meta, p, a, b)
        if info is None:
            info = prepare(code, meta, full)
        c = components(code[a:b], meta, info, full, a, h)
        if store:
            store.save(n, c)
        return with_maps(c, meta, p, a, b)

    try:
        out = _develop(h, w, parts, finish)
    except BaseException:
        if store:
            store.drop()
        raise
    if store:
        store.done()
    return out


def _develop(h, w, parts, finish):
    if h <= STRIP + 2 * EDGE:
        c = parts(0)
        return finish(c), c["empty"]
    out, gaps = None, np.empty((h, w), bool)
    for top in range(0, h, STRIP):
        lepes.part(top // STRIP + 1, -(-h // STRIP))
        end = min(h, top + STRIP)
        a, b = max(0, top - EDGE), min(h, end + EDGE)
        c = parts(top // STRIP, a, b)
        part = finish(c)[top - a:end - a]
        if out is None:
            out = np.empty((h, *part.shape[1:]), part.dtype)
        out[top:end], gaps[top:end] = part, c["empty"][top - a:end - a]
    return out, gaps


def render(code, meta, p):
    """Kész 8 bites kép a mentett beállításokkal."""
    p = {**DEFAULT, **(p or {})}
    if p["kulon"] or kevero.active(p):
        out, empty = develop(code, meta, p, lambda c: (picture(c, p) * 255 + .5).astype(np.uint8))
    else:
        st, empty = develop(code, meta, p)
        out = (tone(st, p) * 255 + 0.5).astype(np.uint8)
    out[empty] = 0
    return out


def layers(code, meta, p):
    """A kész kép rétegekben, 16 biten: (kész kép, objektum csillagok nélkül, csillagok fekete alapon, a keverő külön rétegei: [(hely, kép)])."""
    p = {**DEFAULT, **(p or {})}
    p["csillag"] = max(p["csillag"], 1e-6)  # így a csillagok akkor is leválnak, ha minden csúszka alapon áll

    def finish(c):
        final, plain, maps = picture(c, p), tone(mix(c, p, stars=False), p), c.get("reteg") or {}
        if p["kulon"] and c.get("cs") and kevero.active(p):
            pair = kevero.base(plain, maps, p), kevero.level(csillagfeny.shine(star_light(c, p), c["cs"][1], p), p["kcs"])
        else:
            pair = retegfajl.split_look(plain, final if p["kulon"] or not kevero.active(p) else tone(mix(c, p), p))
        return np.concatenate([retegfajl.to16(x) for x in (final, *pair, *(kevero.light(maps[s], p, s) for s in slots))], 2)
    maps = meta.get("kevero")
    slots = [s for s in kevero.needs(p) if s != "l" and maps and maps.get(s) is not None]

    out, empty = develop(code, meta, p, finish)
    out[empty] = 0
    lepes.tell("Rétegek mentése")
    out = vagas.cut(out, p)
    return out[:, :, :3], out[:, :, 3:6], out[:, :, 6:9], [(s, out[:, :, 9 + 3 * i:12 + 3 * i]) for i, s in enumerate(slots)]


def small(code, meta, side=2200):
    """Kisebb változat a szerkesztéshez, ha a kép nagy. A zajszintet a kicsinyítéssel együtt újraméri."""
    h, w = code.shape[:2]
    k = side / max(h, w)
    if k >= 1:
        return np.asarray(code), meta, 1.0
    img, empty = decode(np.asarray(code), meta)
    size = (round(w * k), round(h * k))
    img = cv2.resize(img, size, interpolation=cv2.INTER_AREA)
    empty = cv2.resize(empty.astype(np.uint8), size, interpolation=cv2.INTER_NEAREST) > 0
    out = np.clip((img - meta["lo"]) / (meta["top"] - meta["lo"]) * 65534 + 1.5, 1, 65535).astype(np.uint16)
    out[empty] = 0
    new = dict(meta, fwhm=max(1.4, meta["fwhm"] * k), azonosito=None)
    if meta.get("kevero"):
        new["kevero"] = meta["kevero"].resized(size)
    if "zajminta" in meta:
        d, unit = meta["zajminta"]
        new["zajminta"] = cv2.resize(d.astype(np.float32), None, fx=k, fy=k, interpolation=cv2.INTER_AREA), unit
    return out, new, k


def until(p, n):
    """A beállítások az első n lépésig, a többi alaphelyzetben. A paletta és a hálók kapcsolói maradnak: ezek önmagukban nem változtatnak
    a képen, viszont ha átállnának, a nehéz részeket újra ki kellene számolni."""
    return {**p, **{k: DEFAULT[k] for keys in STEPS[n:] for k in keys}}


def window(c, size=(320, 200)):
    """Kivágás a kis képekhez: a legfényesebb objektum környéke a csillagtalan képen, akkora, hogy a részletek is látszódjanak."""
    y = cv2.resize(c["a"] @ retegek.WEIGHTS, None, fx=.125, fy=.125, interpolation=cv2.INTER_AREA)
    y = cv2.GaussianBlur(y, (0, 0), max(1.0, .02 * max(y.shape)))
    h, w = c["a"].shape[:2]
    bw = min(w, max(size[0], round(.34 * w)))
    bh = min(h, round(bw * size[1] / size[0]))
    m = max(2, round(.06 * min(y.shape)))
    inner = np.zeros_like(y)
    inner[m:-m, m:-m] = y[m:-m, m:-m]
    cy, cx = np.unravel_index(int(inner.argmax()), y.shape)
    x0, y0 = min(max(0, cx * 8 - bw // 2), w - bw), min(max(0, cy * 8 - bh // 2), h - bh)
    return slice(y0, y0 + bh), slice(x0, x0 + bw)


def _part(v, shape, box):
    """Az előkészített részek ugyanarra a kivágásra szűkítve, másolás nélkül."""
    if isinstance(v, np.ndarray):
        return v[box] if v.shape[:2] == shape else v
    if isinstance(v, (list, tuple)):
        return type(v)(_part(q, shape, box) for q in v)
    if isinstance(v, dict):
        return {k: _part(q, shape, box) for k, q in v.items()}
    return v


def burnt(c):
    """Mekkora HDR kell: a csillagtalan kép kiégett részének nagyságából, 0..0,9."""
    share = float((c["a"][::2, ::2] @ retegek.WEIGHTS > 0.9).mean())
    return round(min(0.9, max(0.0, (share - 0.0004) / 0.003)) * 20) / 20


class Session:
    """A szerkesztett projekt előkészített részei a memóriában, hogy a csúszkák gyorsak legyenek. Egyszerre egy projekté."""

    def __init__(self, keep=900):
        self.lock, self.keep, self.key, self.parts, self.used, self.scale = threading.Lock(), keep, None, None, 0.0, 1.0
        self.maps = None  # a keverő rétegei az előnézet méretében

    def blend(self, folder, version, p):
        """A szűrt kép 16 biten, a kicsinyítés, és a javasolt HDR-erősség (ha már ki van számolva)."""
        if not any(p[k] for k in ("hatter", "paletta", "zaj", "szin", "halk", "folt", "eles", "hdr", "csillag", "csszin", "sima", "porsav", "kulon")):
            code, meta = load_linear(folder)  # a kiinduló képhez nem kell előkészítés
            code, meta, scale = small(code, meta)
            c = components(code, meta, dict(coef=None, sigma=None, sharp=None, hdr=None, flat=None), p)
            return self.pack(c["a"], c["empty"]), scale, None
        with self.lock:
            key = self.ident(folder, version, p)
            if key != self.key:
                self.parts = None
                code, meta = load_linear(folder)
                code, meta, self.scale = small(code, meta)
                self.maps = dict(kevero=meta.get("kevero"))
                full = dict(p, zaj=1.0, szin=1.0, halk=1.0, folt=1.0, eles=1.0, hdr=1.0, csillag=1.0, csszin=1.0, sima=1.0, porsav=1.0)
                self.parts = components(code, meta, prepare(code, meta, full), full)
                self.key = key
            self.used = time.time()
            timer = threading.Timer(self.keep + 1, self.expire)
            timer.daemon = True
            timer.start()
            return self.pack(mix(self.parts, p, stars=not p["kulon"]), self.parts["empty"]), self.scale, burnt(self.parts)

    @staticmethod
    def ident(folder, version, p):
        return folder, version, *(p[k] for k in tarolo.SWITCHES)

    def stars(self, folder, version, p):
        """A külön csillagréteg a böngészőnek: (helyek uint32, fények uint16 n×3, a köd nyújtása), vagy None. Csak a nem üres pontokat küldi.
        A fény nyújtva van 16 biten, hogy a halvány csillag is pontos maradjon; a böngésző visszaszámolja."""
        with self.lock:
            if not p["kulon"] or self.parts is None or self.key != self.ident(folder, version, p):
                return None
            x, f = star_light(self.parts, p), self.parts["cs"][1]
        code = (STAR_CODE * x / ((STAR_CODE - 1) * x + 1) * 65535 + .5).astype("<u2").reshape(-1, 3)
        at = np.flatnonzero(code.any(1)).astype("<u4")
        return at, code[at], f

    def drop(self, folder):
        """Törölt projekt: a memóriában tartott részei felszabadulnak."""
        if self.lock.acquire(timeout=.5):  # ha épp hosszan számol, nem vár rá; a részek maguktól is lejárnak
            try:
                if self.key and self.key[0] == folder:
                    self.key = self.parts = None
            finally:
                self.lock.release()

    def steps(self, folder, version, p, size=(320, 200)):
        """Kis képek a lépésekről, egymás alatt egy képben: az n. azt mutatja, milyen az első n lépés után; az utolsó az egész kész kép, levágva.
        None, ha az előkészített részek épp nincsenek a memóriában: ezért nem érdemes újra kiszámolni őket."""
        with self.lock:
            c = self.parts
            if c is None or self.key != self.ident(folder, version, p):
                if any(p[k] for k in (*SPLIT, "hatter", "paletta")):
                    return None
                code, meta = load_linear(folder)  # szerkesztetlen képhez nem kell előkészítés
                code, meta, _ = small(code, meta)
                c, self.maps = components(code, meta, dict(coef=None, sigma=None, sharp=None, hdr=None, flat=None), p), dict(kevero=meta.get("kevero"))
            c = with_maps(c, self.maps or {}, p)
            shape = c["a"].shape[:2]
            box = window(c, size)
            if p["kulon"] and c.get("cs"):  # a rajzolt csillagok az egész képre készülnek, a kivágás utána jön
                c = {**c, "cs": [star_light(c, p), c["cs"][1]], "lista": None}
            view = {k: _part(v, shape, box) for k, v in c.items()}
            out = []
            for n in range(1, len(STEPS) + 1):
                q = until(p, n)
                img = picture(view, q)
                img[view["empty"]] = 0
                out.append(cv2.resize(img, size, interpolation=cv2.INTER_AREA))
            k = max(1, round(max(shape) / 700))
            small_ = {key: _part(v, shape, (slice(None, None, k), slice(None, None, k))) for key, v in c.items()}
            img = picture(small_, p)
            img[small_["empty"]] = 0
            img = vagas.cut(img, p)
            z = min(size[0] / img.shape[1], size[1] / img.shape[0])
            last = np.zeros((size[1], size[0], 3), np.float32)
            w, h = max(1, round(img.shape[1] * z)), max(1, round(img.shape[0] * z))
            y0, x0 = (size[1] - h) // 2, (size[0] - w) // 2
            last[y0:y0 + h, x0:x0 + w] = cv2.resize(img, (w, h), interpolation=cv2.INTER_AREA)
            out.append(last)
        return (np.vstack(out).clip(0, 1) * 255 + .5).astype(np.uint8)

    @staticmethod
    def pack(st, empty):
        out = np.clip(st * 65534 + 1.5, 1, 65535).astype("<u2")
        out[empty] = 0
        return out

    def expire(self):
        with self.lock:
            if self.parts is not None and time.time() - self.used >= self.keep:
                self.key = self.parts = None
