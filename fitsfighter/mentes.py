"""Napi biztonsági másolat a stackek mellé (az asztali programban ez a munkakönyvtár): az adatbázis tömörítve, és a
kidolgozások olvasható fájlban. A mesterképek és a részstackek eleve ott vannak, az előnézetek újra előállíthatók.

python -m fitsfighter.mentes lista
python -m fitsfighter.mentes kidolgozas FÁJL.json PROJEKT     egy projekt kidolgozásának visszatöltése
python -m fitsfighter.mentes teljes FÁJL.db.gz                 az egész adatbázis kibontása ellenőrzéssel
"""
import datetime as dt
import gzip
import json
import os
import re
import shutil
import sqlite3
import sys
import time

from . import config, db, fajlok

DAYS, MONTHS = 14, 12  # ennyi napi, és azon túl ennyi hónap első másolata marad meg
NAME = re.compile(r"^fitsfighter-(\d{4}-\d{2}-\d{2})\.db\.gz$")
SETTINGS = ("cel", "drizzle", "szigma", "sulyozas", "ustokos", "mintazat", "szinpont", "alapos", "legjobb")


def folder(cfg):
    return os.path.join(cfg.data, "mentes")


def looks(con):
    """A kidolgozások és a kézi döntések, embernek is olvashatóan."""
    out = []
    for p in con.execute("SELECT * FROM projektek WHERE torolt=0 ORDER BY sor"):
        out.append(dict(
            slug=p["slug"], nev=p["nev"], szuro=p["szuro"], beallitas={k: p[k] for k in SETTINGS},
            kidolgozas=json.loads(p["szerk"]) if p["szerk"] else None,
            stilusok=[dict(nev=v["nev"], beallitas=json.loads(v["beallitas"])) for v in con.execute("SELECT nev, beallitas FROM valtozatok WHERE projekt=? ORDER BY ido", (p["id"],))],
            kezi_dontesek={r["ut"]: r["kezi"] for r in con.execute("SELECT ut, kezi FROM kepek WHERE projekt=? AND kezi!=0 ORDER BY ido", (p["id"],))}))
    return out


def _replace(tmp, path):
    fajlok.flush(tmp)
    fajlok.replace(tmp, path)


def write(con, cfg, day):
    """Egy nap másolata. Előbb ellenőrzi, és csak a hibátlan, kész fájl kerül a helyére."""
    os.makedirs(folder(cfg), exist_ok=True)
    local = os.path.join(cfg.cache, "_mentes.db")
    os.makedirs(cfg.cache, exist_ok=True)
    try:
        copy = sqlite3.connect(local)
        try:
            con.backup(copy)
            if copy.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
                raise OSError("az adatbázis másolata hibás")
        finally:
            copy.close()
        base = os.path.join(folder(cfg), f"fitsfighter-{day}.db.gz")
        with open(local, "rb") as src, gzip.open(base + ".tmp", "wb", 6) as dst:
            shutil.copyfileobj(src, dst, 1 << 20)
        with gzip.open(base + ".tmp", "rb") as f:  # a kiírt fájl vissza is olvasható-e
            size = 0
            while block := f.read(1 << 20):
                size += len(block)
        if size != os.path.getsize(local):
            raise OSError("a kiírt másolat csonka")
        text = os.path.join(folder(cfg), f"kidolgozasok-{day}.json")
        with open(text + ".tmp", "w", encoding="utf-8") as f:
            json.dump(looks(con), f, ensure_ascii=False, indent=1)
        _replace(text + ".tmp", text)
        _replace(base + ".tmp", base)
        return os.path.getsize(base)
    finally:
        if os.path.exists(local):
            fajlok.remove(local)


def days(cfg):
    try:
        return sorted(m[1] for m in map(NAME.match, os.listdir(folder(cfg))) if m)
    except OSError:
        return []


def prune(cfg):
    """A régi másolatok ritkítása. Csak a saját nevű fájljaihoz nyúl."""
    have = days(cfg)
    months = {}
    for d in have:
        months.setdefault(d[:7], d)
    keep = set(have[-DAYS:]) | set(sorted(months.values())[-MONTHS:])
    for d in have:
        if d not in keep:
            for name in (f"fitsfighter-{d}.db.gz", f"kidolgozasok-{d}.json"):
                try:
                    fajlok.remove(os.path.join(folder(cfg), name))
                except FileNotFoundError:
                    pass


def daily(con, cfg, now=None):
    """Naponta egyszer. True, ha most készült másolat. Hiba esetén egy óra múlva újra próbálja."""
    now = now or time.time()
    day, last = dt.date.fromtimestamp(now).isoformat(), db.get(con, "mentes") or {}
    if last.get("nap") == day or last.get("ujra", 0) > now:
        return False
    if not os.path.isdir(cfg.data) and not cfg.desktop:  # a szerveren ez a NAS: ha nincs felcsatolva, ne a saját lemezére írjon
        db.put(con, "mentes", {**last, "hiba": "a mentés mappája nem érhető el", "ujra": now + 3600})
        return False
    try:
        size = write(con, cfg, day)
        prune(cfg)
    except (OSError, sqlite3.Error) as e:
        if not last.get("hiba"):
            db.log(con, f"Nem sikerült a napi biztonsági másolat: {e}")
        db.put(con, "mentes", {**last, "hiba": str(e), "ujra": now + 3600})
        return False
    if last.get("hiba"):
        db.log(con, "A napi biztonsági másolat újra elkészül")
    db.put(con, "mentes", dict(nap=day, ido=now, meret=size, db=len(days(cfg))))
    return True


def restore_look(con, path, slug):
    """Egy projekt kidolgozása és hiányzó saját stílusai egy másolatból. Más adathoz nem nyúl."""
    with open(path, encoding="utf-8") as f:
        old = next((p for p in json.load(f) if p["slug"] == slug), None)
    p = con.execute("SELECT * FROM projektek WHERE slug=?", (slug,)).fetchone()
    if old is None or p is None:
        raise ValueError(f"Nincs ilyen projekt: {slug}")
    con.execute("UPDATE projektek SET szerk=? WHERE id=?", (json.dumps(old["kidolgozas"]) if old["kidolgozas"] else None, p["id"]))
    have = {r[0] for r in con.execute("SELECT nev FROM valtozatok WHERE projekt=?", (p["id"],))}
    for v in old["stilusok"]:
        if v["nev"] not in have:
            con.execute("INSERT INTO valtozatok(projekt, nev, beallitas, ido) VALUES(?,?,?,?)", (p["id"], v["nev"], json.dumps(v["beallitas"]), time.time()))
    db.log(con, f"{p['nev']}: a kidolgozás visszatöltve a biztonsági másolatból", p["id"])


def unpack(path, cfg):
    """Az egész adatbázis kibontása a mostani mellé, ellenőrzéssel. A cserét ember végzi, leállított szolgáltatásokkal."""
    out = str(cfg.db) + ".visszaallitott"
    with gzip.open(path, "rb") as src, open(out, "wb") as dst:
        shutil.copyfileobj(src, dst, 1 << 20)
    con = sqlite3.connect(out)
    try:
        ok = con.execute("PRAGMA integrity_check").fetchone()[0]
        n = con.execute("SELECT COUNT(*) FROM projektek").fetchone()[0]
    finally:
        con.close()
    if ok != "ok":
        fajlok.remove(out)
        raise ValueError("a másolat hibás")
    return out, n


def main(args):
    cfg = config.load()
    if args[:1] == ["lista"]:
        for d in days(cfg):
            print(d, f"{os.path.getsize(os.path.join(folder(cfg), f'fitsfighter-{d}.db.gz')) / 1e6:.1f} MB")
    elif args[:1] == ["kidolgozas"] and len(args) == 3:
        restore_look(db.connect(cfg.db), args[1], args[2])
        print("Visszatöltve. A szerkesztőben megnyitva és elmentve készül el a kép.")
    elif args[:1] == ["teljes"] and len(args) == 2:
        out, n = unpack(args[1], cfg)
        print(f"Kibontva és ellenőrizve ({n} projekt): {out}\nA cseréhez állítsd le mindkét szolgáltatást, és nevezd át erre: {cfg.db}")
    else:
        print(__doc__)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
