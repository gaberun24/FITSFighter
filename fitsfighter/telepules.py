"""Településkereső internet nélkül, ékezet nélkül is. Adat: GeoNames (geonames.org), CC BY 4.0, a legalább 1000 lakosú helyek."""
import bisect
import gzip
import os
import threading
import unicodedata

FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "telepulesek.tsv.gz")
_lock, _data = threading.Lock(), None
PLAIN = str.maketrans({"ø": "o", "ł": "l", "đ": "d", "ß": "ss", "æ": "ae", "œ": "oe", "ı": "i", "ð": "d", "þ": "th", "’": "'", "-": " "})


def fold(text):
    text = unicodedata.normalize("NFD", text.lower().translate(PLAIN))
    return " ".join("".join(c for c in text if not unicodedata.combining(c)).split())


def _load():
    """(sorok, kereshető szöveg, sorkezdetek). A legnépesebb hely van elöl, így az első találat a legvalószínűbb."""
    global _data
    with _lock:
        if _data is None:
            with gzip.open(FILE, "rt", encoding="utf-8") as f:
                rows = f.read().split("\n")
            text, starts, at = [], [], 0
            for r in rows:
                q = r.split("\t")
                s = f"\n{fold(q[0])}|{q[5]}|"
                starts.append(at)
                at += len(s)
                text.append(s)
            _data = rows, "".join(text), starts
        return _data


def search(query, limit=8):
    """Név, vagy név és kétbetűs országkód vesszővel: Szeged, HU."""
    name, _, land = query.partition(",")
    q, land = fold(name), land.strip().upper()
    land = land if len(land) == 2 else None
    if len(q) < 2:
        return []
    rows, text, starts = _load()
    found = []

    def scan(key):
        at = text.find(key)
        while at >= 0 and len(found) < limit:
            i = bisect.bisect_right(starts, at) - 1
            if i not in found and (not land or rows[i].split("\t")[1] == land):
                found.append(i)
            at = text.find(key, starts[i + 1] if i + 1 < len(starts) else len(text))

    for key in (f"\n{q}|", f"|{q}|", f"\n{q}", f"|{q}", f" {q}"):  # pontos név, más nyelvű név, névkezdet, szó a névben
        if len(found) < limit:
            scan(key)
    out = []
    for i in found:
        name, country, region, lat, lon = rows[i].split("\t")[:5]
        out.append(dict(nev=name, orszag=country, megye=region, lat=float(lat), lon=float(lon)))
    return out
