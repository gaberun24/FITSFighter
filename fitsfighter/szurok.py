"""Fekete-fehér kamera szűrői: melyik szűrő képe melyik színbe kerül, és hogyan adódik hozzá a fényesség (L).

Minden szűrő képei külön adagba kerülnek, a részstackjük egycsatornás. Hogy melyik színbe számít, csak a mesterkép
összeadásakor dől el, ezért egy új szűrő érkezésekor a nyers képekhez nem kell újra hozzányúlni."""
import re

import cv2
import numpy as np

MONO = "MONO"  # a kepek.bayer oszlopban ez jelzi a fekete-fehér kamerát
ORDER = "LRGBHOS"
NAMES = dict(L="L", R="R", G="G", B="B", H="Hα", O="OIII", S="SII")
ALL, LIGHT = "111", "L"  # melyik színbe számít: piros, zöld, kék; L: a fényességet adja
NATURAL = dict(R="100", G="010", B="001", H="100", O="011", S="100")
HUBBLE = dict(S="100", H="010", O="001")

WORDS = dict(L=r"l|lum\w*|clear|clr|ir ?cut|uv ?ir ?(?:cut)?", R=r"r|red|piros|vörös", G=r"g|green|zöld", B=r"b|blue|kék",
             H=r"ha|h ?α|h ?alpha|halfa|656", O=r"o ?iii|o ?3|50[01]", S=r"s ?ii|s ?2|67[12]")
BAND = r"(?: ?\d+(?:[., ]\d+)? ?nm)?"  # a sávszélesség a név mögött: "Ha 7nm"


def letter(name):
    """'Red', 'H-alpha 7nm', 'OIII' -> 'R', 'H', 'O'; None, ha nem ismerős."""
    s = " ".join(re.sub(r"[_\-+/.]", " ", str(name or "").lower()).split())
    return next((k for k, w in WORDS.items() if re.fullmatch(f"(?:{w}){BAND}(?: filter)?", s)), None)


def from_path(path):
    """A szűrő a fájl vagy a mappája nevéből, ha a fejlécben nincs: 'M31/Ha/…' vagy 'M31_Ha_300s_001.fit'."""
    parts = re.split(r"[\\/]", path)
    for word in [*re.split(r"[_\-\s]+", parts[-1].rsplit(".", 1)[0]), *reversed(parts[-3:-1])]:
        if k := letter(word):
            return NAMES[k]
    return None


def label(names):
    """A projekt szűrőinek rövid felsorolása: 'L R G B Hα'."""
    got = {letter(n) or LIGHT for n in names}
    return " ".join(NAMES[k] for k in ORDER if k in got)


def roles(groups):
    """groups: {adag: a szűrője, vagy None, ha színes kamera képei}. Visszaad: {adag: '100', '011'… vagy 'L'}.

    Amíg a szűrőkből nem jön ki mindhárom szín, a kép fekete-fehér, és minden kép beleszámít. Ha megvan mindhárom,
    az L a fényességet adja. Csak keskenysávú szűrőknél: Hα + OIII a szokásos piros és kékeszöld, SII-vel együtt a Hubble-színek."""
    mine = {b: letter(f) or LIGHT for b, f in groups.items() if f is not None}
    have, osc = set(mine.values()), len(mine) < len(groups)
    table = dict(NATURAL)
    if not osc and not have & set("RGB"):
        if have >= set("HOS"):
            table.update(HUBBLE)
        elif have >= set("HS"):
            table["H"] = "011"
    full = osc or all(any(table[k][c] == "1" for k in have if k != LIGHT) for c in range(3))
    return {b: ALL if b not in mine else LIGHT if full and mine[b] == LIGHT else table[mine[b]] if full else ALL for b in groups}


def true_colour(groups):
    """Valódi színek-e: csak ekkor van értelme a csillagok katalógusbeli színéhez igazítani."""
    have = {letter(f) or LIGHT for f in groups.values() if f is not None}
    return any(f is None for f in groups.values()) or have >= set("RGB")


def _noise(a, ok):
    d = a - cv2.GaussianBlur(a, (0, 0), 2)
    d = d[ok][::5]
    return 1.4826 * float(np.median(np.abs(d - np.median(d)))) + 1e-12


def with_light(img, cover, light, lcover, fwhm=3.0):
    """LRGB: a színes kép fényessége és az L stack a zajuk szerint súlyozva adja az új fényességet, a szín pedig a színes
    képé marad, enyhén simítva, mert abban a szem alig látja a részleteket, a zajt viszont igen. Minden lineáris."""
    ok = (cover > .3) & (lcover > .3)
    if ok.sum() < 1000:
        return img
    grey = img.mean(2)
    a, b = grey - np.median(grey[ok]), light - np.median(light[ok])
    # a két kép fényskálája közös: minden szűrő képeit ugyanazok a csillagok hozták egyformára az illesztéskor
    na, nb = _noise(a, ok), _noise(b, ok)
    w = np.clip((lcover - .02) / .28, 0, 1) * np.float32(na * na / (na * na + nb * nb))
    tint = img - grey[:, :, None]
    soft = cv2.GaussianBlur(tint, (0, 0), max(.6, .35 * fwhm))
    out = grey + w * (b - a)
    return (out[:, :, None] + tint + w[:, :, None] * (soft - tint)).astype(np.float32)
