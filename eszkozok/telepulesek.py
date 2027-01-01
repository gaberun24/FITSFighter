"""A kereshető településlista előállítása a GeoNames adataiból: python telepulesek.py cities1000.txt admin1.txt kimenet.tsv.gz
Forrás: https://download.geonames.org/export/dump/ (cities1000.zip és admin1CodesASCII.txt), CC BY 4.0, geonames.org."""
import gzip
import os
import re
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from fitsfighter.telepules import fold  # noqa: E402

src, regions, out = sys.argv[1:4]
region = {}
for line in open(regions, encoding="utf-8"):
    code, name = line.split("\t")[:2]
    region[code] = re.sub(r"\s+(County|Province|Region|District|Oblast|Voivodeship)$", "", name)
rows = []
for line in open(src, encoding="utf-8"):
    q = line.rstrip("\n").split("\t")
    if q[7] in ("PPLQ", "PPLH", "PPLW", "PPLCH"):  # elhagyott vagy megszűnt települések
        continue
    main, people = fold(q[1]), int(q[14] or 0)
    other = {fold(n) for n in q[3].split(",") if re.fullmatch(r"[A-Za-zÀ-ɏ' .\-]{3,40}", n)} | {fold(q[2])}
    other = sorted(o for o in other - {main} if len(o) > 2)
    rows.append((people, q[1], q[8], region.get(f"{q[8]}.{q[10]}", ""), f"{float(q[4]):.3f}", f"{float(q[5]):.3f}", "|".join(other)))
rows.sort(key=lambda r: -r[0])
with gzip.GzipFile(out, "wb", 9, mtime=0) as f:
    f.write("\n".join("\t".join(r[1:]) for r in rows).encode())
print(len(rows), "település", os.path.getsize(out) // 1000, "kB")
