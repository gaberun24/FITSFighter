"""Az égitestek katalógusának elkészítése az OpenNGC két táblájából (database_files/NGC.csv és addendum.csv,
https://github.com/mattiaverga/OpenNGC, CC BY-SA 4.0). Ebből ismeri fel a program, mi van a képen.

Használat: python eszkozok/egitestek.py NGC.csv addendum.csv"""
import csv
import gzip
import re
import sys
from pathlib import Path

OUT = Path(__file__).parent.parent / "fitsfighter" / "egitestek.tsv.gz"
# a katalógus típusai → sablon: galaxis, vörös és kék köd, gömb- és nyílthalmaz
KINDS = {**dict.fromkeys(("G", "GPair", "GTrpl", "GGroup"), "galaxis"), **dict.fromkeys(("HII", "EmN", "SNR", "PN", "Neb", "Cl+N"), "voroskod"),
         "RfN": "kekkod", "GCl": "gombhalmaz", **dict.fromkeys(("OCl", "*Ass"), "nyilthalmaz")}
# Ami a katalógusban csak „köd”, vagy halmaznak számít, de a képen a csillagfényt visszaverő kék köd látszik
BLUE = {"Mel022", "NGC1432", "NGC1435", "NGC1333", "NGC1973", "NGC1975", "NGC1977", "NGC2071", "NGC6589", "NGC6729", "NGC7023", "NGC7129", "IC0348", "IC4601", "IC4603", "IC4604", "IC4605",
        "IC4812", "IC0353", "IC0360", "IC2631"}
RED = {"IC2177", "NGC3503"}  # kéknek jelölt, de hidrogénben világító ködök
SIZES = {"IC2177": 120, "IC1396": 170, "NGC1977": 20, "NGC2264": 40, "IC5146": 12}  # itt a katalógus csak a köd közepét vagy a halmazt méri


def title(name):
    """NGC0224 → NGC 224, M031 → M 31, Mel022 → Mel 22."""
    m = re.fullmatch(r"([A-Za-z]+)0*(\d+)(.*)", name)
    return f"{m[1]} {m[2]}{m[3]}" if m else name


def build(paths, out=OUT):
    rows, doubles = {}, {}
    for p in paths:
        with open(p, encoding="utf-8") as f:
            for q in csv.DictReader(f, delimiter=";"):
                names = [f"{k} {int(q[c])}" for k, c in (("M", "M"), ("NGC", "NGC"), ("IC", "IC")) if re.fullmatch(r"\d+", q[c] or "")]
                if q["Type"] == "Dup":
                    doubles[title(q["Name"])] = names
                kind = "kekkod" if q["Name"] in BLUE else "voroskod" if q["Name"] in RED else KINDS.get(q["Type"])
                if not kind or not q["RA"]:
                    continue
                h, m, s = (float(v) for v in q["RA"].split(":"))
                d, n, t = (abs(float(v)) for v in q["Dec"].split(":"))
                dec = (d + n / 60 + t / 3600) * (-1 if q["Dec"].startswith("-") else 1)
                size = SIZES.get(q["Name"]) or float(q["MajAx"] or 0)
                rows[title(q["Name"])] = [list(dict.fromkeys([*[v for v in names if v.startswith("M ")], title(q["Name"]), *names])), kind, (h + m / 60 + s / 3600) * 15, dec, size]
    for name, same in doubles.items():  # a kétszer szereplő égitest minden neve ugyanoda vezet
        for q in rows.values():
            if any(n in q[0] for n in same) and name not in q[0]:
                q[0].append(name)
    text = "\n".join("\t".join((",".join(n), k, f"{ra:.4f}", f"{dec:.4f}", f"{size:g}")) for n, k, ra, dec, size in rows.values())
    with open(out, "wb") as f, gzip.GzipFile("", "wb", 9, f, mtime=0) as g:
        g.write(text.encode())
    return len(rows)


if __name__ == "__main__":
    print(build(sys.argv[1:]), "égitest")
