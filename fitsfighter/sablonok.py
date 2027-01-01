"""Sablonok: kezdőbeállítás a célpont fajtájához, és a célpont felismerése. Előbb a projekt neve és a csillagokból mért
égi hely dönt a katalógus alapján. Ha ott nincs semmi, a kép fényeiből tippel: ezt a felület jelzi is."""
import json
from math import cos, exp, hypot, radians

import cv2
import numpy as np

from . import egitestek, objektumok, platesolve, retegek

NAMES = {"galaxis": "Galaxis", "voroskod": "Vörös köd", "kekkod": "Kék köd", "gombhalmaz": "Gömbhalmaz", "nyilthalmaz": "Nyílthalmaz"}
DUAL_OFF = ("folt", "zoldki")  # kétsávos szűrőnél más a színek értelme: a zöld ott az oxigén fénye


def look(kind, seen, dual=False):
    """A fajta kezdőbeállítása. seen: amit a képről mért (measure). A ködöknél a fényességhez igazodik:
    a halványat jobban kiemeli, és kevésbé élesíti, mert ott a csillagok körüli sötét pontok látszanának meg."""
    k = min(1.0, max(0.0, (seen["feny"] - .35) / .4))
    p = {
        "galaxis": dict(zaj=.6, szin=1, halk=.3, eles=.8, porsav=.5, kulon=1, csero=.7, cstelit=1.6, cslagy=.2, kiemel=.3, hdr=seen["hdr"], sima=.8, vilag=.06, telit=1.4, valodi=.9, folt=.6, zoldki=.5),
        "voroskod": dict(zaj=.7, szin=1, halk=.7, eles=.35 + .2 * k, porsav=.3 * k, kulon=1, csero=.65 + .05 * k, cstelit=1.6, cslagy=.2, kiemel=.45 - .2 * k, hdr=seen["hdr"], fekete=.14, telit=1.3 + .1 * k, valodi=1 - .45 * k),
        "kekkod": dict(zaj=.8, szin=1, halk=.8, eles=.3 + .1 * k, porsav=.3 * k, kulon=1, udvar=0, csero=.7, cstelit=1.6, cslagy=.2, kiemel=.45 - .2 * k, hdr=seen["hdr"], fekete=.14, telit=1.3, valodi=.7 - .2 * k, zoldki=.5),
        # halmaznál a csillag a téma: nincs élesítés és csillagkicsinyítés, mert az sötét gyűrűt és lila szegélyt rajzolna köréjük
        "gombhalmaz": dict(zaj=.3, szin=.6, kozep=.9, hdr=.6, sima=.8, vilag=.05, telit=2),
        "nyilthalmaz": dict(zaj=.3, szin=.6, kozep=.9, sima=.8, vilag=.05, telit=2.1),
    }[kind]
    return {n: round(v, 2) for n, v in p.items() if not (dual and n in DUAL_OFF)}


# ---- felismerés a katalógusból ----

def _away(ra, dec, ra0, dec0):
    """Távolság fokban, kis szögekre."""
    return hypot(((ra - ra0 + 180) % 360 - 180) * cos(radians(dec0)), dec - dec0)


def recognise(name, wcs=None, size=None, ra=None, dec=None):
    """A kép fő témája: dict(nev, fajta), vagy None, ha a katalógusban nincs itt semmi. wcs és size (szélesség, magasság): a megoldott kép;
    enélkül az ra, dec körül keres."""
    if wcs and size:
        ra, dec = (float(v) for v in platesolve.to_sky(wcs, size[0] / 2, size[1] / 2))
        side = [v * platesolve.pixel_scale(wcs) / 60 for v in size]  # ívperc
    else:
        side = [60, 60]
    found = objektumok.find(name)
    own = egitestek.named(found[0]) if found and found[0] else None
    if ra is None:
        return dict(nev=own[0][0], fajta=own[1]) if own else None
    half = hypot(*side) / 2
    if own and _away(own[2], own[3], ra, dec) * 60 < half + own[4] / 2:
        return dict(nev=own[0][0], fajta=own[1])
    best, top = None, 0
    for names, kind, a, d, big in egitestek.rows():
        if abs(d - dec) * 60 > half:
            continue
        away = _away(a, d, ra, dec) * 60
        if away > half:
            continue
        # a nagyobb és a középhez közelebbi a téma; köd és halmaz együtt: a köd, mert a halmaz sablonja elvinné a halvány fényét
        score = min(big, min(side)) * exp(-2 * (away / half) ** 2) * (1.5 if kind.endswith("kod") else 1) * (3 if names[0].startswith("M ") else 1)
        if score > top:
            best, top = dict(nev=names[0], fajta=kind), score
    return best if top > .02 * min(side) else None


def theme(p):
    """A projekt célpontja a katalógusból, a köznapi nevével együtt, vagy None. p: a projekt sora."""
    got = recognise(p["nev"], json.loads(p["wcs_kep"]) if p["wcs_kep"] else None, json.loads(p["meret"]) if p["meret"] else None, p["ra"], p["dec"])
    return got and dict(got, alias=objektumok.ALIAS.get(got["nev"]) or objektumok.MAGYAR.get(got["nev"], ""))


# ---- mérés a képen ----

def measure(c, hdr):
    """Amit a sablonok a képről tudni akarnak, a szerkesztő előkészített, csillagtalan rétegéből."""
    y = c["a"] @ retegek.WEIGHTS
    y[c["empty"]] = np.median(y)
    soft = cv2.GaussianBlur(y, (0, 0), .01 * max(y.shape))
    return dict(hdr=hdr, feny=round(float(np.percentile(soft[~c["empty"]], 99.5)), 3), tipp=guess(c))


def guess(c):
    """A fajta a kép fényeiből, ha a katalógus nem segít: a legnagyobb ködös folt színe és a benne lévő csillagok sűrűsége szerint.
    None, ha csak csillagmező látszik."""
    a, ok = c["a"], ~c["empty"]
    y = a @ retegek.WEIGHTS
    side, y[~ok] = max(y.shape), np.median(y[ok])
    soft = cv2.GaussianBlur(y, (0, 0), .012 * side)
    n, lab, stat, _ = cv2.connectedComponentsWithStats(((soft > .28) & ok).astype(np.uint8))
    if n < 2:
        return None
    i = 1 + int(np.argmax(stat[1:, cv2.CC_STAT_AREA]))
    blob = lab == i
    if blob.sum() < .0015 * ok.sum():
        return None
    light = a / (1 - np.minimum(a, .99)) - .25  # a háttér fölötti fény, arányosan
    red, green, blue = np.median(light[blob & (soft < .9)], axis=0) if (blob & (soft < .9)).any() else (1, 1, 1)
    if red > 1.3 * max(green, 1e-3):
        return "voroskod"
    if blue > 1.4 * max(green, 1e-3):
        return "kekkod"
    stars = (c["s"] @ retegek.WEIGHTS) > .12
    near = cv2.dilate(blob.astype(np.uint8), cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * round(.11 * side) + 1,) * 2)) > 0
    far = ok & ~near
    inside, outside = float(stars[blob].mean()), float(stars[far].mean()) if far.any() else 0.0
    if inside > .004 and inside > 1.8 * outside:
        return "gombhalmaz" if soft[blob].max() > .7 else "nyilthalmaz"
    return "galaxis"
