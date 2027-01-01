"""Ismert mélyég-objektumok a képek feliratozásához: név, rektaszcenzió, deklináció (fok), méret (ívperc)."""
import re

from . import egitestek

LIST = [
    ("M 1", 83.633, 22.015, 6), ("M 2", 323.363, -0.823, 16), ("M 3", 205.548, 28.377, 18), ("M 5", 229.638, 2.081, 23), ("M 8", 270.904, -24.387, 60),
    ("M 10", 254.288, -4.100, 20), ("M 11", 282.77, -6.27, 14), ("M 12", 251.809, -1.949, 16), ("M 13", 250.423, 36.461, 20), ("NGC 6207", 250.767, 36.833, 3),
    ("M 15", 322.493, 12.167, 18), ("M 16", 274.700, -13.807, 30), ("M 17", 275.196, -16.172, 11), ("M 20", 270.675, -22.972, 28), ("M 21", 271.05, -22.50, 13),
    ("M 22", 279.100, -23.905, 32), ("M 27", 299.901, 22.721, 8), ("M 31", 10.685, 41.269, 180), ("M 32", 10.674, 40.865, 8), ("M 110", 10.092, 41.685, 20),
    ("M 33", 23.462, 30.660, 65), ("M 35", 92.25, 24.35, 28), ("NGC 2158", 91.854, 24.097, 5), ("M 42", 83.822, -5.391, 65), ("M 43", 83.888, -5.267, 15),
    ("NGC 1977", 83.81, -4.83, 20), ("M 44", 130.05, 19.67, 95), ("M 45", 56.75, 24.117, 110), ("M 51", 202.470, 47.195, 11), ("NGC 5195", 202.498, 47.266, 5),
    ("M 57", 283.396, 33.029, 1.5), ("M 63", 198.955, 42.029, 12), ("M 64", 194.182, 21.683, 10), ("M 65", 169.733, 13.092, 9), ("M 66", 170.063, 12.991, 9),
    ("NGC 3628", 170.071, 13.589, 14), ("M 67", 132.85, 11.81, 25), ("M 74", 24.174, 15.783, 10), ("M 76", 25.582, 51.575, 3), ("M 77", 40.670, -0.013, 7),
    ("M 78", 86.69, 0.08, 8), ("M 81", 148.888, 69.065, 26), ("M 82", 148.970, 69.680, 11), ("NGC 3077", 150.829, 68.734, 5), ("NGC 2976", 146.815, 67.916, 6),
    ("M 92", 259.281, 43.136, 14), ("M 94", 192.721, 41.120, 11), ("M 97", 168.699, 55.019, 3.4), ("M 101", 210.802, 54.349, 28), ("NGC 5473", 211.180, 54.893, 2.3),
    ("NGC 5474", 211.256, 53.662, 5), ("NGC 5477", 211.388, 54.461, 1.7), ("M 104", 189.998, -11.623, 9), ("M 106", 184.740, 47.304, 18), ("M 108", 167.879, 55.674, 9),
    ("M 109", 179.400, 53.375, 8), ("NGC 253", 11.888, -25.288, 27), ("NGC 869", 34.75, 57.13, 30), ("NGC 884", 35.5, 57.13, 30), ("NGC 891", 35.639, 42.349, 13),
    ("NGC 2024", 85.43, -1.91, 30), ("IC 434", 85.25, -2.46, 60), ("NGC 2174", 92.35, 20.5, 40), ("NGC 2244", 97.98, 4.94, 24), ("NGC 2237", 97.7, 5.05, 80),
    ("NGC 2359", 109.63, -13.23, 10), ("NGC 2903", 143.042, 21.501, 12), ("IC 443", 94.25, 22.57, 50), ("NGC 4565", 189.087, 25.988, 16), ("NGC 4631", 190.533, 32.541, 15),
    ("NGC 6888", 303.03, 38.35, 18), ("NGC 6946", 308.718, 60.154, 11), ("NGC 6960", 311.43, 30.71, 70), ("NGC 6992", 314.10, 31.72, 60), ("NGC 7000", 314.7, 44.3, 120),
    ("IC 5070", 312.75, 44.37, 60), ("NGC 7023", 315.40, 68.17, 18), ("NGC 7331", 339.267, 34.416, 10), ("IC 5146", 328.37, 47.27, 12),
    ("NGC 3184", 154.571, 41.424, 7), ("NGC 4559", 188.990, 27.960, 11), ("NGC 6822", 296.241, -14.803, 16)]


# Más galaxisok fényes csillagbölcsői (HII-régiók, fiatal halmazok). Külön kapcsolhatók. Helyük a NED adatbázisból, 2026. december 31.
REGIOK = [
    ("NGC 5447", 210.6183, 54.2769, .8), ("NGC 5451", 210.6544, 54.3625, .6), ("NGC 5453", 210.7351, 54.3083, .6), ("NGC 5455", 210.7552, 54.2409, .6),
    ("NGC 5458", 210.8019, 54.2983, .6), ("NGC 5461", 210.9226, 54.3181, .8), ("NGC 5462", 210.9709, 54.3656, 1.2), ("NGC 5471", 211.1218, 54.3967, .5),
    ("NGC 604", 23.6380, 30.7852, 1.9), ("NGC 588", 23.1914, 30.6475, .8), ("NGC 592", 23.2987, 30.6449, .8), ("NGC 595", 23.3913, 30.6912, .8),
    ("NGC 206", 10.1304, 40.7393, 4), ("NGC 2404", 114.2783, 65.6107, .6), ("NGC 5450", 210.6241, 54.2710, .6),
    # M 33, NGC 4559, NGC 3184 és NGC 6822: az OpenNGC-ből
    ("IC 131", 23.3108, 30.7533, .4), ("IC 132", 23.3163, 30.9456, .7), ("IC 133", 23.3133, 30.8884, .5), ("IC 135", 23.5647, 30.6201, .5), ("IC 136", 23.5668, 30.5621, .5), ("IC 137", 23.4121, 30.5225, .5),
    ("IC 140", 23.4924, 30.5501, .5), ("IC 142", 23.4814, 30.7578, .5), ("IC 143", 23.5455, 30.7764, .4), ("IC 3551", 188.9738, 27.9642, .4), ("IC 3555", 188.9831, 27.9889, .4), ("IC 3563", 189.0301, 27.9274, .4),
    ("NGC 3180", 154.5403, 41.4450, .5), ("NGC 3181", 154.5480, 41.4127, .5), ("IC 1308", 296.2718, -14.7203, .5),
    # M 51: a CCM-lista (Carranza, Crillon és Monnet, 1969) saját képen legfényesebb, egymástól távol lévő darabjai, helyük a NED-ből, 2027. január 1.
    ("CCM 11", 202.4988, 47.2273, .25), ("CCM 24", 202.5025, 47.2193, .25), ("CCM 53", 202.5115, 47.1647, .25),
    ("CCM 56", 202.4868, 47.1794, .25), ("CCM 72", 202.4333, 47.1724, .25), ("CCM 88", 202.4443, 47.2266, .25),
]

# Az esti tervezőben ajánlható célpontok: név szerinti fajta. Ami itt nincs, az másik célpont kísérője vagy része.
FAJTA = {
    "köd": "M 1, M 8, M 16, M 17, M 20, M 27, M 42, M 57, M 76, M 97, IC 434, NGC 2174, NGC 2237, NGC 2359, IC 443, NGC 6888, NGC 6960, NGC 6992, NGC 7000, IC 5070, IC 5146",
    "reflexiós köd": "M 78, NGC 7023",
    "gömbhalmaz": "M 2, M 3, M 5, M 10, M 12, M 13, M 15, M 22, M 92",
    "nyílthalmaz": "M 11, M 35, M 44, M 45, M 67, NGC 869",
    "galaxis": "M 31, M 33, M 51, M 63, M 64, M 65, M 66, M 74, M 77, M 81, M 82, M 94, M 101, M 104, M 106, M 108, M 109, NGC 253, NGC 891, NGC 2903, NGC 3628, NGC 4565, NGC 4631, NGC 6946, NGC 7331, NGC 3184, NGC 4559, NGC 6822",
}
KISEROK = ("NGC 6207", "M 21", "M 32", "M 110", "NGC 2158", "M 43", "NGC 1977", "NGC 5195", "NGC 3077", "NGC 2976", "NGC 5473", "NGC 5474", "NGC 5477", "NGC 884", "NGC 2024", "NGC 2244")
MAGYAR = {
    "NGC 869": "Ikerhalmaz", "NGC 891": "Galaxis az Andromédában", "NGC 253": "Szobrász-galaxis", "NGC 2174": "Majomfej-köd", "NGC 2237": "Rozetta-köd",
    "NGC 2359": "Thor sisakja", "IC 443": "Medúza-köd", "NGC 4565": "Tű-galaxis", "NGC 4631": "Bálna-galaxis", "NGC 6946": "Tűzijáték-galaxis",
    "NGC 7023": "Írisz-köd", "IC 5070": "Pelikán-köd", "IC 5146": "Selyemgubó-köd", "M 76": "Kis Súlyzó-köd", "M 44": "Jászol-halmaz",
    "M 65": "Az Oroszlán-hármas tagja", "M 66": "Az Oroszlán-hármas tagja", "NGC 3628": "Az Oroszlán-hármas tagja", "NGC 7331": "Galaxis a Pegazusban",
    "M 74": "Galaxis a Halakban", "M 77": "Galaxis a Cetben", "M 78": "Köd az Orionban", "M 94": "Galaxis a Vadászebekben", "M 108": "Galaxis a Nagy Medvében",
    "M 67": "Nyílthalmaz a Rákban", "NGC 3184": "Galaxis a Nagy Medvében", "NGC 4559": "Galaxis Bereniké Hajában", "NGC 6822": "Barnard-galaxis",
}


ALIAS = {
    "M 1": "Rák-köd", "M 3": "Gömbhalmaz a Vadászebekben", "M 8": "Lagúna-köd", "M 11": "Vadkacsa-halmaz", "M 13": "Gömbhalmaz a Herkulesben",
    "M 16": "Sas-köd", "M 17": "Omega-köd", "M 20": "Trifid-köd", "M 27": "Súlyzó-köd", "M 31": "Androméda-galaxis", "M 33": "Triangulum-galaxis",
    "M 35": "Nyílthalmaz az Ikrekben", "M 42": "Orion-köd", "M 45": "Fiastyúk", "M 51": "Örvény-galaxis", "M 57": "Gyűrűs-köd", "M 63": "Napraforgó-galaxis",
    "M 64": "Feketeszem-galaxis", "M 81": "Bode-galaxis", "M 82": "Szivar-galaxis", "M 97": "Bagoly-köd", "M 101": "Szélkerék-galaxis",
    "M 104": "Sombrero-galaxis", "M 106": "Galaxis a Vadászebekben", "M 109": "Galaxis a Nagy Medvében", "NGC 2903": "Galaxis az Oroszlánban",
    "NGC 7000": "Észak-Amerika-köd", "NGC 6888": "Sarló-köd", "NGC 6960": "Fátyol-köd", "NGC 6992": "Fátyol-köd", "NGC 2244": "Rozetta-köd", "IC 434": "Lófej-köd",
    "IC 2177": "Sirály-köd", "IC 1805": "Szív-köd", "IC 1848": "Lélek-köd", "IC 1396": "Elefántormány-köd", "NGC 7635": "Buborék-köd", "NGC 281": "Pacman-köd", "NGC 1499": "Kalifornia-köd",
    "IC 405": "Lángoló csillag-köd", "NGC 7293": "Csiga-köd", "NGC 1909": "Boszorkányfej-köd", "NGC 2024": "Láng-köd"}


def targets(alias):
    """Ajánlható célpontok a tervezőhöz. A keskenysávú (LP) szűrő a hidrogénben világító ködöknél segít."""
    kind = {n: k for k, names in FAJTA.items() for n in names.split(", ")}
    return [dict(nev=n, alias=alias.get(n) or MAGYAR.get(n) or kind[n].capitalize(), ra=ra, dec=dec, meret=size, fajta="köd" if "köd" in kind[n] else kind[n],
                 szuro="LP" if kind[n] == "köd" else "IRCUT") for n, ra, dec, size in LIST if n in kind]


ALIAS_OF = {"NGC 1952": "M 1", "NGC 1976": "M 42", "NGC 224": "M 31", "NGC 598": "M 33", "NGC 5194": "M 51", "NGC 5457": "M 101", "NGC 3031": "M 81"}


def near(ra, dec, limit=.5):
    """A koordinátához legközelebbi ismert célpont neve, ha elég közel van."""
    from math import cos, hypot, radians
    away = lambda q: hypot(((q[1] - ra + 180) % 360 - 180) * cos(radians(dec)), q[2] - dec)
    name, d = min(((q[0], away(q)) for q in LIST if q[0] not in KISEROK), key=lambda q: q[1])
    return name if d < limit else None


def find(text):
    """Célpont név ('M42', 'Orion-köd') vagy koordináta ('5h35m17s -5°23\'28"', '83,82 -5,39') szerint: (név vagy None, RA, Dec). None, ha nem ismerős."""
    s = " ".join(str(text or "").split())
    if not s:
        return None
    m = re.fullmatch(r"(M|NGC|IC|Sh2)[ -]?0*(\d+)", s, re.I)
    name = f"{'Sh2' if m[1].lower() == 'sh2' else m[1].upper()} {m[2]}" if m else s
    name = ALIAS_OF.get(name, name)
    short = lambda q: re.sub(r"[ -](?:köd|galaxis|halmaz)$", "", q.lower())
    words = {**MAGYAR, **ALIAS}
    for n, ra, dec, _ in LIST:
        if n.lower() == name.lower() or n in words and short(words[n]) == short(s):
            return n, ra, dec
    known = next((n for n in words if short(words[n]) == short(s)), name if m else None)
    if known and (q := egitestek.named(known)):  # ami a fenti rövid listában nincs benne
        return q[0][0], q[2], q[3]
    v = re.findall(r"[+-]?\d+(?:\.\d+)?", re.sub(r"(?<=\d),(?=\d)", ".", s.replace("−", "-")))
    if m or len(v) not in (2, 4, 6) or re.search(r"[a-z]", re.sub(r"(?<=\d)\s*[hmsd]", "", s, flags=re.I), re.I):
        return None
    half = len(v) // 2
    six = lambda q: sum(abs(float(x)) / 60 ** i for i, x in enumerate(q))
    ra = six(v[:half]) * (15 if half > 1 or "h" in s.lower() else 1)
    dec = -six(v[half:]) if v[half].startswith("-") else six(v[half:])
    return (None, ra, dec) if 0 <= ra < 360 and abs(dec) <= 90 else None
