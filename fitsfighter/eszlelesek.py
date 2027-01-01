"""Észlelések: egy projekten belül egy éjszaka egy távcsővel. Ki-be kapcsolhatók, saját helyük és felszerelésük van.

A képek az éjszakájuk és az eszközük szerint tartoznak ide, ezért külön felvétel nélkül, magától létezik minden észlelés;
az eszlelesek táblába csak az kerül, amit a felhasználó átállított, vagy amit a fejlécből egyszer már kiolvastunk."""
import json
import math
import os
import re
from functools import lru_cache

from . import ingest, kalibracio, kepfajl, objektumok, platesolve, szurok

# egy adag akkor marad ki, ha az észlelése ki van kapcsolva; {} helyére az adag azonosítója kerül
OFF = ("EXISTS(SELECT 1 FROM kepek ki JOIN eszlelesek e ON e.projekt=ki.projekt AND e.ejszaka=ki.ejszaka AND e.eszkoz=ki.eszkoz"
       " WHERE ki.adag={} AND e.be=0)")
FIELDS = ("kamera", "tavcso", "szuro", "fokusz", "pixel")


def device(name):
    """Kamera és távcső neve gyári szám nélkül. A Seestar a távcső helyére a saját gyári számát írja."""
    return re.sub(r"\s*\S+_\S*$", "", name or "").strip()


def head(path):
    """Ami egy éjszaka felszereléséről a fejlécből kiderül. A hely a gépen marad, exportba nem kerül."""
    h = kepfajl.read_header(path)
    num = lambda *k: ingest.number(h, *k)
    lat, lon = num("SITELAT", "OBSLAT", "LAT-OBS"), num("SITELONG", "OBSLONG", "LONG-OBS")
    cam, tel = str(h.get("INSTRUME") or "").strip(), str(h.get("TELESCOP") or "").strip()
    if "seestar" in f"{cam} {tel}".lower():
        cam = tel = "Seestar S50" if "S50" in f"{cam} {tel}".upper() else device(cam) or "Seestar"
    return dict(kamera=cam or None, tavcso=re.sub(r"\S+_\S*$", "", tel).strip() or None, fokusz=num("FOCALLEN"), pixel=num("XPIXSZ"),
                lat=round(lat, 2) if lat is not None and abs(lat) <= 90 else None, lon=round(lon, 2) if lon is not None and abs(lon) <= 180 else None)


def scale_of(h):
    """Egy kép illesztéséből: hányszorosára nyúlik a referenciához képest."""
    try:
        m = json.loads(h)
        return math.sqrt(abs(m[0][0] * m[1][1] - m[0][1] * m[1][0])) or None
    except (TypeError, ValueError, IndexError):
        return None


def known(con, pid, r, own, raw):
    """Az éjszaka felszerelése az első kép fejlécéből; egyszer olvassa ki, utána az adatbázisból jön."""
    if own and own["fej"]:
        return json.loads(own["fej"])
    try:
        info = head(os.path.join(raw, r["ut"]))
    except (OSError, kepfajl.FitsError):
        return dict(kamera=device(r["eszkoz"]) or None)
    con.execute("INSERT INTO eszlelesek(projekt, ejszaka, eszkoz, fej) VALUES(?,?,?,?) ON CONFLICT(projekt, ejszaka, eszkoz) DO UPDATE SET fej=excluded.fej",
                (pid, r["ejszaka"], r["eszkoz"], json.dumps(info)))
    return info


@lru_cache(64)
def _stack_head(path, mtime):
    """Máshol készült kész stack éjszakája és felszerelése."""
    h = kepfajl.read_header(path)
    try:
        night = ingest.night_of(str(h.get("DATE-OBS") or ""))
    except ValueError:
        night = None
    return night, head(path)


def set_gear(con, dev, new, raw):
    """Kézzel megadott felszerelés. Ha a fókusz vagy a pixelméret változik, a képek léptéke is, és az égi hely újra kereshető."""
    row = con.execute("SELECT adat FROM felszerelesek WHERE eszkoz=?", (dev,)).fetchone()
    old = json.loads(row["adat"]) if row else {}
    con.execute("BEGIN IMMEDIATE")
    try:
        if new:
            con.execute("INSERT INTO felszerelesek VALUES(?,?) ON CONFLICT(eszkoz) DO UPDATE SET adat=excluded.adat", (dev, json.dumps(new)))
        else:
            con.execute("DELETE FROM felszerelesek WHERE eszkoz=?", (dev,))
        if any(old.get(k) != new.get(k) for k in ("fokusz", "pixel")):
            own = {(r["projekt"], r["ejszaka"]): r for r in con.execute("SELECT * FROM eszlelesek WHERE eszkoz=?", (dev,))}
            for r in con.execute("SELECT projekt, ejszaka, eszkoz, MIN(ut) ut FROM kepek WHERE eszkoz=? GROUP BY projekt, ejszaka", (dev,)).fetchall():
                info = known(con, r["projekt"], r, own.get((r["projekt"], r["ejszaka"])), raw)
                scale = ingest.pixel_scale({"XPIXSZ": new.get("pixel") or info.get("pixel"), "FOCALLEN": new.get("fokusz") or info.get("fokusz")})
                con.execute("UPDATE kepek SET ivmp=? WHERE projekt=? AND ejszaka=? AND eszkoz=?", (scale, r["projekt"], r["ejszaka"], dev))
            # a már megtalált égi hely jó marad, csak a sikertelen vagy hiányzó keresés indul újra
            con.execute("UPDATE projektek SET wcs=NULL WHERE wcs_kep IS NULL AND id IN (SELECT projekt FROM kepek WHERE eszkoz=?)", (dev,))
        con.execute("COMMIT")
    except BaseException:
        con.execute("ROLLBACK")
        raise


def settle(con, slug, text):
    """A célpont kézi megadása névvel vagy koordinátával. Visszaad: (slug, név); None, ha nem ismerős."""
    got, p = objektumok.find(text), con.execute("SELECT * FROM projektek WHERE slug=?", (slug,)).fetchone()
    if not got:
        return None
    name, ra, dec = got
    con.execute("BEGIN IMMEDIATE")
    try:
        con.execute("UPDATE projektek SET ra=?, dec=?, wcs=NULL WHERE id=?", (ra, dec, p["id"]))
        if name and (p["nev"] == ingest.NEW or p["nev"].startswith("Névtelen")):
            ingest.rename(con, p, name, p["szuro"])
        con.execute("COMMIT")
    except BaseException:
        con.execute("ROLLBACK")
        raise
    return tuple(con.execute("SELECT slug, nev FROM projektek WHERE id=?", (p["id"],)).fetchone())


def statistics(con, raw, alias):
    """Minden projekt minden éjszakája egy-egy sorban: mit, mikor, mivel, mennyi fénnyel. Helyadat nincs benne."""
    own = {(r["projekt"], r["ejszaka"], r["eszkoz"]): r for r in con.execute("SELECT * FROM eszlelesek")}
    gear = {r["eszkoz"]: json.loads(r["adat"]) for r in con.execute("SELECT * FROM felszerelesek")}
    projects, out = {p["id"]: p for p in con.execute("SELECT * FROM projektek WHERE torolt=0")}, []

    def row(p, night, dev, info, flt, own_filter, sec, n, lost):
        mine = gear.get(dev, {})
        out.append(dict(slug=p["slug"], nev=p["nev"], alias=alias.get(p["nev"], ""), ra=p["ra"], dec=p["dec"], kep=int(p["frissitve"] or 0) if p["meret"] else 0, nap=night,
                        tavcso=mine.get("tavcso") or info.get("tavcso"), kamera=mine.get("kamera") or info.get("kamera"), szuro=flt if own_filter else mine.get("szuro") or flt or p["szuro"], mp=sec, db=n, felho=lost))

    for r in con.execute("SELECT projekt, ejszaka, eszkoz, MIN(ut) ut, MAX(szuro) szuro, SUM(allapot IN ('jo','uj')) db, SUM(CASE WHEN allapot IN ('jo','uj') THEN exp ELSE 0 END) mp,"
                         " SUM(CASE WHEN ok LIKE 'felhő%' THEN exp ELSE 0 END) felho, bayer='MONO' mono FROM kepek WHERE projekt IS NOT NULL"
                         " GROUP BY projekt, ejszaka, eszkoz, CASE WHEN bayer='MONO' THEN szuro END ORDER BY ejszaka").fetchall():
        info = known(con, r["projekt"], r, own.get((r["projekt"], r["ejszaka"], r["eszkoz"])), raw)
        row(projects[r["projekt"]], r["ejszaka"], r["eszkoz"], info, r["szuro"], bool(r["mono"]), r["mp"] or 0, r["db"] or 0, r["felho"] or 0)
    for p in projects.values():
        if p["csak_stack"] and p["kulso"]:
            ext = json.loads(p["kulso"])
            path = os.path.join(raw, ext["ut"])
            try:
                night, info = _stack_head(path, os.path.getmtime(path))
            except (OSError, kepfajl.FitsError):
                night, info = None, {}
            row(p, night, "", info, p["szuro"], False, ext.get("mp") or 0, ext.get("db") or 0, 0)
    return out


def listing(con, p, raw):
    """A projekt észlelései időrendben, a fényükkel, a kalibrációs képeikkel és a felszerelésükkel."""
    own = {(r["ejszaka"], r["eszkoz"]): r for r in con.execute("SELECT * FROM eszlelesek WHERE projekt=?", (p["id"],))}
    gear = {r["eszkoz"]: json.loads(r["adat"]) for r in con.execute("SELECT * FROM felszerelesek")}
    sky = json.loads(p["wcs"]) if p["wcs"] else {}
    solved = platesolve.pixel_scale(sky) if "cd" in sky else None
    out = []
    for r in con.execute("SELECT ejszaka, eszkoz, MIN(ut) ut, COUNT(*) db, SUM(exp) mp, SUM(allapot='jo') jo, SUM(CASE WHEN allapot='jo' THEN exp ELSE 0 END) jo_mp, SUM(allapot='uj') uj,"
                         " SUM(allapot IN ('kizart','hibas')) kizart, MIN(ido) a, MAX(ido) z, MAX(szel) szel, MAX(mag) mag, MAX(bayer) bayer, MAX(szuro) szuro, MAX(ivmp) ivmp, MAX(h) h"
                         " FROM kepek WHERE projekt=? GROUP BY ejszaka, eszkoz ORDER BY ejszaka, eszkoz", (p["id"],)).fetchall():
        o = own.get((r["ejszaka"], r["eszkoz"]))
        info = known(con, p["id"], r, o, raw)
        why = con.execute("SELECT COALESCE(CASE WHEN kezi<0 THEN 'kézi döntés' END, ok) ok, COUNT(*) n FROM kepek WHERE projekt=? AND ejszaka=? AND eszkoz=? AND allapot IN ('kizart','hibas')"
                          " GROUP BY 1 ORDER BY 2 DESC", (p["id"], r["ejszaka"], r["eszkoz"])).fetchall()
        exps = [[q[0], q[1]] for q in con.execute("SELECT exp, COUNT(*) FROM kepek WHERE projekt=? AND ejszaka=? AND eszkoz=? GROUP BY exp ORDER BY exp DESC", (p["id"], r["ejszaka"], r["eszkoz"]))]
        s = scale_of(r["h"])
        scale = solved * s if solved and s else None
        mine = gear.get(r["eszkoz"], {})
        pixel = mine.get("pixel") or info.get("pixel")
        focal = 206.265 * pixel / scale if scale and pixel else None
        flt = [[szurok.label([q[0]]), q[1], q[2]] for q in con.execute(
            "SELECT szuro, COUNT(*), SUM(exp) FROM kepek WHERE projekt=? AND ejszaka=? AND eszkoz=? AND bayer=? GROUP BY szuro", (p["id"], r["ejszaka"], r["eszkoz"], szurok.MONO))]
        flt.sort(key=lambda q: list(szurok.NAMES.values()).index(q[0]))
        ivmp = scale or r["ivmp"]
        out.append(dict(
            nap=r["ejszaka"], eszkoz=r["eszkoz"], be=o["be"] if o else 1, hely=o["hely"] if o else None, db=r["db"], mp=r["mp"], jo=r["jo"], jo_mp=r["jo_mp"], uj=r["uj"],
            kizart=r["kizart"], miert=[[q["ok"], q["n"]] for q in why], a=r["a"], z=r["z"], exp=exps, kalib=frames(con, p["id"], r),
            felszereles=dict(kamera=mine.get("kamera") or info.get("kamera"), tavcso=mine.get("tavcso") or info.get("tavcso"), kezi=[k for k in FIELDS if mine.get(k)],
                             szuro=mine.get("szuro") or r["szuro"] or p["szuro"], szurok=flt, fokusz=mine.get("fokusz") or info.get("fokusz"),
                             fokusz_mert=round(focal) if focal else None, pixel=pixel, bayer=r["bayer"],
                             latoszog=[round(n * ivmp / 3600, 2) for n in (r["szel"], r["mag"])] if ivmp else None, latoszog_mert=bool(scale)),
            fejlec_hely=[info["lat"], info["lon"]] if info.get("lat") is not None and info.get("lon") is not None else None))
    return out


def frames(con, pid, r):
    """Hány dark, flat és bias illik ehhez az éjszakához, és melyik éjszakáról valók."""
    out = {}
    size = (r["eszkoz"], r["szel"], r["mag"])
    for kind in ("dark", "flat", "bias"):
        rows = con.execute("SELECT ejszaka, exp, COUNT(*) n FROM kalibralok WHERE eszkoz=? AND szel=? AND mag=? AND fajta=? GROUP BY ejszaka, exp", (*size, kind)).fetchall()
        if kind == "dark":
            exps = {q[0] for q in con.execute("SELECT DISTINCT exp FROM kepek WHERE projekt=? AND ejszaka=? AND eszkoz=?", (pid, r["ejszaka"], r["eszkoz"]))}
            rows = [q for q in rows if any(abs(q["exp"] - e) <= .02 * e for e in exps)]
        same = [q for q in rows if q["ejszaka"] == r["ejszaka"]]
        rows = same or rows
        if rows:
            out[kind] = dict(db=sum(q["n"] for q in rows), nap=None if same else max(q["ejszaka"] or "" for q in rows) or None)
    return out


def switch(con, p, night, dev, on=None, place=-1):
    """Észlelés ki- vagy bekapcsolása, illetve a helye. place: None = az alapértelmezett hely, -1 = nem változik."""
    if not con.execute("SELECT 1 FROM kepek WHERE projekt=? AND ejszaka=? AND eszkoz=?", (p["id"], night, dev)).fetchone():
        raise LookupError("Nincs ilyen észlelés")
    con.execute("BEGIN IMMEDIATE")
    try:
        con.execute("INSERT OR IGNORE INTO eszlelesek(projekt, ejszaka, eszkoz) VALUES(?,?,?)", (p["id"], night, dev))
        if on is not None:
            con.execute("UPDATE eszlelesek SET be=? WHERE projekt=? AND ejszaka=? AND eszkoz=?", (int(on), p["id"], night, dev))
            left = con.execute("SELECT COUNT(*) FROM kepek k LEFT JOIN eszlelesek e ON e.projekt=k.projekt AND e.ejszaka=k.ejszaka AND e.eszkoz=k.eszkoz"
                               " WHERE k.projekt=? AND COALESCE(e.be,1)=1", (p["id"],)).fetchone()[0]
            if not left:
                raise ValueError("Legalább egy észlelésnek bekapcsolva kell maradnia.")
        if place != -1:
            con.execute("UPDATE eszlelesek SET hely=? WHERE projekt=? AND ejszaka=? AND eszkoz=?", (place, p["id"], night, dev))
        con.execute("COMMIT")
    except BaseException:
        con.execute("ROLLBACK")
        raise


def wanted(con, p):
    """A mesterképbe tartozó kész adagok: {azonosító: fájl}."""
    return {str(r["id"]): r["fajl"] for r in con.execute(
        f"SELECT id, fajl FROM adagok WHERE projekt=? AND allapot='kesz' AND gen=? AND fajl IS NOT NULL AND NOT {OFF.format('adagok.id')}", (p["id"], p["gen"]))}


def kinds():
    return ("light", *sorted({k for k in kalibracio.KINDS.values()}))
