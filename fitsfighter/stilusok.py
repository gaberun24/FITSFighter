"""Választható stílusok és bélyegképeik. Kis méretű képből készülnek, és a projekt előnézetei mellett maradnak meg,
így a szerkesztő megnyitásakor azonnal ott vannak."""
import base64
import hashlib
import json
import re
import shutil
import threading
from pathlib import Path

import cv2
import numpy as np

from . import felmeres, kevero, retegek, sablonok, szerkeszto as z, vagas

SIDE, THUMB, VERSION = 760, 220, 5
_lock = threading.Lock()


def dual(szuro):
    """Kétsávos (Hα + OIII) szűrővel készült-e."""
    return bool(re.search(r"\bLP\b|dual|duo|h-?a.*o", szuro, re.I))


def _plain(folder):
    """A szerkesztetlen kép: ehhez nem kell előkészítés."""
    code, meta = z.load_linear(str(folder))
    code, meta, _ = z.small(code, meta, SIDE)
    return {**z.components(code, meta, dict(coef=None, sigma=None, sharp=None, hdr=None, flat=None), z.DEFAULT), "terkep": meta.get("kevero")}


def _parts(folder, hatter, paletta, kulon=0, udvar=1, fine=True):
    """A kép előkészítve. fine: akkora méretben, hogy a csillagok elég nagyok legyenek a leválasztáshoz; kisebben a csillagok zöme
    a csillagtalan rétegen maradna, és a bélyegkép mást mutatna, mint a szerkesztő."""
    code, meta = z.load_linear(str(folder))
    side = min(1300, max(SIDE, round(1.9 * max(code.shape[:2]) / max(meta["fwhm"], .1)))) if fine else SIDE
    code, meta, _ = z.small(code, meta, side)
    full = dict(z.DEFAULT, zaj=1.0, szin=1.0, halk=1.0, folt=1.0, eles=1.0, hdr=1.0, csillag=1.0, csszin=1.0, sima=1.0, porsav=1.0, hatter=hatter, paletta=paletta, kulon=kulon, udvar=udvar)
    c = z.components(code, meta, z.prepare(code, meta, full), full)
    if c["ss"] is None:  # a közös nyújtású stílusok bélyegképe is ebből készül
        c["ss"] = retegek.shrink(c["s"], meta["fwhm"])
    return {**c, "terkep": meta.get("kevero")}


def _picture(c, p):
    """A kép közepe a megadott beállításokkal, JPEG-ben."""
    img = (z.picture(z.with_maps(c, dict(kevero=c.get("terkep")), p), p) * 255 + .5).astype(np.uint8)
    h, w = img.shape[:2]
    n = int(min(h, w) * .8)
    y, x = (h - n) // 2, (w - n) // 2
    img = cv2.resize(img[y:y + n, x:x + n], (THUMB, THUMB), interpolation=cv2.INTER_AREA)
    return cv2.imencode(".jpg", img[:, :, ::-1], [cv2.IMWRITE_JPEG_QUALITY, 85])[1].tobytes()


def items(folder, szuro, paletta=0, halo=0, own=(), pictures=True, cel=None):
    """A szerkesztő kiindulásai: dict(sablon=mit ismert fel, elemek=[{nev, beallitas, kep, id, sablon}]). Az elemek közt elöl a sablonok vannak
    (sablon: a fajta jele), utánuk a stílusok és a saját változatok (own: [(id, név, beállítás)]). cel: a katalógusban talált célpont.
    pictures=False: csak ami már kész, várakozás nélkül."""
    folder = Path(folder)
    stamp = f"{VERSION}-{(folder / 'linearis.npy').stat().st_mtime_ns}"
    store = folder / "stilus" / stamp
    two = dual(szuro)
    hatter = 0 if two else 1
    finer = 2 if (felmeres.state(folder) or {}).get("van") else hatter  # a sablonok az égboltfelméréshez mérik a hátteret, ha van: ez a ködöt is megkíméli
    need, seen = store / f"hdr-{hatter}{paletta}", store / f"meres-{finer}{paletta}.json"

    def wanted():
        out = []
        if seen.is_file():
            m = json.loads(seen.read_text())
            out += [dict(sablon=k, nev=n, beallitas={**z.DEFAULT, "paletta": paletta, **sablonok.look(k, m, two), "hatter": finer, "halo": halo}) for k, n in sablonok.NAMES.items()]
        hdr = float(need.read_text()) if need.is_file() else 0.0
        looks = {**z.STYLES_DUAL, **z.STYLES} if two else z.STYLES
        out += [dict(nev=k, beallitas={**z.DEFAULT, "paletta": paletta, **v, "hdr": hdr, "hatter": hatter, "halo": halo}) for k, v in looks.items()]
        out.append(dict(nev="Eredeti", beallitas=dict(z.DEFAULT)))
        out += [dict(id=i, nev=n, beallitas={**z.DEFAULT, **b}) for i, n, b in own]
        for q in out:  # a háló a bélyegképen nem látszana; a keverő alaphelyzete nem számít bele, így a régi bélyegképek is jók maradnak
            b = q["beallitas"] if kevero.active(q["beallitas"]) else {k: v for k, v in q["beallitas"].items() if k not in kevero.DEFAULT}
            q["fajl"] = store / (hashlib.sha1(json.dumps({**b, "halo": 0, "haloe": 0, "halocs": 0, **dict.fromkeys(vagas.KEYS, 0)}, sort_keys=True).encode()).hexdigest()[:16] + ".jpg")
        return out

    got = wanted()
    if pictures and not (need.is_file() and seen.is_file() and all(q["fajl"].is_file() for q in got)):
        with _lock:
            for old in (folder / "stilus").glob("*"):
                if old.name != stamp:
                    shutil.rmtree(old, ignore_errors=True)
            store.mkdir(parents=True, exist_ok=True)
            parts = {}
            get = lambda *k: parts[k] if k in parts else parts.setdefault(k, _parts(folder, *k))
            if not need.is_file():
                need.write_text(str(z.burnt(_parts(folder, hatter, paletta, fine=False))))
            if not seen.is_file():
                c = get(finer, paletta, 1, 1)
                seen.write_text(json.dumps(sablonok.measure(c, z.burnt(c))))
            got = wanted()
            # a bélyegképen az udvar levonása sem látszana; szinte minden bélyegkép a külön csillagréteges előkészítésből készül: ekkora méretben ugyanolyan, és nem kell hozzá még egy
            kind = lambda q: (int(q["beallitas"]["hatter"]), int(q["beallitas"]["paletta"]), int(bool(q["beallitas"]["kulon"] or not q["beallitas"]["csszin"])), 1)
            for q in sorted(got, key=lambda q: (kind(q) not in parts, kind(q))):  # elöl, amihez már megvan az előkészítés
                if not q["fajl"].is_file():
                    b, k = q["beallitas"], kind(q)
                    light = not any(b[n] for n in (*z.SPLIT, "hatter", "paletta"))
                    for other in [o for o in parts if o != k and not light]:  # egyszerre csak egy előkészített kép legyen a memóriában
                        del parts[other]
                    tmp = q["fajl"].with_suffix(".tmp")
                    tmp.write_bytes(_picture(_plain(folder) if light else get(*k), b))
                    tmp.replace(q["fajl"])
    for q in got:
        f = q.pop("fajl")
        q["kep"] = "data:image/jpeg;base64," + base64.b64encode(f.read_bytes()).decode() if f.is_file() else None
    tip = json.loads(seen.read_text())["tipp"] if not cel and seen.is_file() else None
    return dict(sablon=cel or (dict(nev=None, fajta=tip) if tip else None), elemek=got)
