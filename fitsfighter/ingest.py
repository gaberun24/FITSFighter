"""Új képek felvétele a nyers mappából és besorolásuk projektekbe."""
import math
import os
import re
import time
import unicodedata
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta

from . import db, kalibracio, kepfajl, objektumok, szurok, ustokos

NO_FILTER = "szűrő nélkül"
NAMELESS = {"", "unknown", "none", "light", "star"}


def separation(ra1, dec1, ra2, dec2):
    a, b, c, d = map(math.radians, (ra1, dec1, ra2, dec2))
    x = math.sin(b) * math.sin(d) + math.cos(b) * math.cos(d) * math.cos(a - c)
    return math.degrees(math.acos(max(-1, min(1, x))))


def pixel_scale(h):
    """Egy pixel mérete az égen, ívmásodpercben; None, ha a fejlécből nem derül ki."""
    try:
        return 206.265 * float(h["XPIXSZ"]) / float(h["FOCALLEN"]) or None
    except (KeyError, ValueError, TypeError, ZeroDivisionError):
        return None


def number(h, *keys):
    """Az első olyan fejlécérték, amelyik szám; None, ha nincs."""
    for k in keys:
        v = h.get(k)
        if isinstance(v, (int, float)) and not isinstance(v, bool):
            return float(v)
    return None


def night_of(date_obs, lon=17.0):
    """Az éjszaka dátuma: a dél előtti képek az előző naphoz tartoznak."""
    t = datetime.fromisoformat(date_obs[:19]) + timedelta(hours=lon / 15)
    return (t - timedelta(hours=12)).date().isoformat()


def clean_name(raw):
    name = " ".join(str(raw or "").replace("_", " ").split())
    return re.sub(r"^(M|NGC|IC)\s*(\d+)$", r"\1 \2", name, flags=re.I)


def slugify(name, flt):
    text = unicodedata.normalize("NFKD", f"{name} {'' if flt == NO_FILTER else flt}".lower()).encode("ascii", "ignore").decode()
    s = re.sub(r"[^a-z0-9]+", "-", text).strip("-")
    return s or "projekt"


INSERT = ("INSERT INTO kepek(projekt,ut,uid,meret,mtime,ido,ejszaka,exp,eszkoz,szel,mag,bayer,ivmp,gain,hofok,szuro)"
          " VALUES(:projekt,:ut,:uid,:meret,:mtime,:ido,:ejszaka,:exp,:eszkoz,:szel,:mag,:bayer,:ivmp,:gain,:hofok,:szuro)")


def device(h):
    return f"{h.get('INSTRUME', '?')} {h.get('TELESCOP', '')}".strip()


def describe(rel, h, size, mtime):
    """Egy nyers kép adatai a kepek táblához. Hiányzó dátumnál vagy záridőnél KeyError vagy ValueError."""
    when, exp, dev = str(h["DATE-OBS"]), float(h.get("EXPTIME") or h["EXPOSURE"]), device(h)
    mono = not h.get("BAYERPAT")
    uid = f"{dev}|{when}" + (f"|{h['FENYKEP']}" if h.get("FENYKEP") else "")  # a fényképezőgép egy másodpercen belül több képet is készíthet
    return dict(ut=rel, uid=uid, meret=size, mtime=mtime, ido=when, ejszaka=night_of(when, number(h, "SITELONG", "OBSLONG", "LONG-OBS") or 17.0), exp=exp, eszkoz=dev,
                szel=h["NAXIS1"], mag=h["NAXIS2"], bayer=szurok.MONO if mono else kalibracio.shift_bayer(str(h["BAYERPAT"]).strip().upper(), h.get("XBAYROFF"), h.get("YBAYROFF")),
                gain=number(h, "GAIN", "ISOSPEED"), hofok=number(h, "CCD-TEMP"),
                szuro=str(h.get("FILTER") or mono and szurok.from_path(rel) or NO_FILTER))


def scale(con, h):
    """Egy pixel mérete az égen. Amit a felhasználó ennél az eszköznél már megadott, az erősebb a fejlécnél."""
    r = con.execute("SELECT adat FROM felszerelesek WHERE eszkoz=?", (device(h),)).fetchone()
    mine = db.json.loads(r[0]) if r else {}
    return pixel_scale({"XPIXSZ": mine.get("pixel") or h.get("XPIXSZ"), "FOCALLEN": mine.get("fokusz") or h.get("FOCALLEN")})


def position(h):
    ra, dec = number(h, "RA"), number(h, "DEC")
    return (ra, dec) if ra is not None and dec is not None else (None, None)


def target(path, h, folder=False):
    """A célpont neve a fejlécből vagy a koordinátáiból; ha egyik sincs (fényképezőgépnél soha), a fájl és a mappák nevéből.
    folder=True: ha katalógusnév sincs bennük, a legközelebbi beszédes mappanév is jó."""
    name = clean_name(h.get("OBJECT"))
    if name.lower() not in NAMELESS:
        return name
    ra, dec = position(h)
    if ra is not None:  # ha tudjuk, hova néz a kép, az biztosabb, mint a mappa neve
        return objektumok.near(ra, dec) or name
    parts = re.split(r"[\\/]", path)
    for part in reversed(parts[-4:]):
        if got := kepfajl.from_name(part).get("OBJECT"):
            return got
    if folder:
        for part in reversed(parts[:-1]):
            if len(part) > 1 and not re.fullmatch(r"(?:raw|nyers|képek|images?|dcim|\d{3}\w{5}|(?:dark|flat|bias|offset|light)\w*|test|[\d\-_. ]*)", part, re.I) and not szurok.letter(part):
                return clean_name(part)
    return name


def relabel(con, pid):
    """Fekete-fehér kameránál a projekt szűrője a benne lévő szűrők felsorolása."""
    names = [r[0] for r in con.execute("SELECT DISTINCT szuro FROM kepek WHERE projekt=? AND bayer=?", (pid, szurok.MONO))]
    if names and not con.execute("SELECT 1 FROM kepek WHERE projekt=? AND bayer!=? LIMIT 1", (pid, szurok.MONO)).fetchone():
        con.execute("UPDATE projektek SET szuro=? WHERE id=?", (szurok.label(names), pid))


def find_project(con, name, flt, ra, dec, mono=False):
    """mono: fekete-fehér kamera képe; ott minden szűrő ugyanabba a projektbe tartozik."""
    rows = con.execute("SELECT * FROM projektek WHERE torolt=0 AND EXISTS(SELECT 1 FROM kepek WHERE projekt=projektek.id AND bayer=?)", (szurok.MONO,)).fetchall() if mono else \
        con.execute("SELECT * FROM projektek WHERE szuro=? AND torolt=0", (flt,)).fetchall()
    named = name.lower() not in NAMELESS
    if named:
        for r in rows:
            if r["nev"].lower() == name.lower():
                return r
    if ra is not None and not ustokos.is_comet(name):
        near = [(separation(ra, dec, r["ra"], r["dec"]), r) for r in rows if r["ra"] is not None]
        near = [x for x in near if x[0] < 0.4]
        if near:
            r = min(near, key=lambda x: x[0])[1]
            if named and r["nev"].startswith("Névtelen"):
                con.execute("UPDATE projektek SET nev=? WHERE id=?", (name, r["id"]))
            return r
    return None


def make_project(con, name, flt, ra, dec, only=0):
    if name.lower() in NAMELESS:
        name = f"Névtelen {ra:.1f} {dec:+.1f}" if ra is not None else "Névtelen"
    base = slug = slugify(name, flt)
    k = 2
    while con.execute("SELECT 1 FROM projektek WHERE slug=?", (slug,)).fetchone():
        slug, k = f"{base}-{k}", k + 1
    pos = con.execute("SELECT COALESCE(MAX(sor),0)+1 FROM projektek").fetchone()[0]
    cur = con.execute("INSERT INTO projektek(slug,nev,szuro,ra,dec,csak_stack,sor,mintazat) VALUES(?,?,?,?,?,?,?,1)", (slug, name, flt, ra, dec, only, pos))
    if ustokos.is_comet(name) and not only:
        con.execute("UPDATE projektek SET ustokos=1 WHERE id=?", (cur.lastrowid,))
    db.log(con, f"Új projekt: {name}" + ("" if flt in (NO_FILTER, "mono") else f", {flt} szűrő"), cur.lastrowid)
    return con.execute("SELECT * FROM projektek WHERE id=?", (cur.lastrowid,)).fetchone()


def discard(con, pid):
    """Egy projekt törlésének azonnali része: eltűnik a listákból, a képei felszabadulnak. A fájljait a feldolgozó takarítja el.
    A nyers mappában maradó képeket megjegyzi, hogy a következő átnézéskor ne kerüljenek vissza; kézzel újra hozzáadhatók."""
    con.execute("UPDATE projektek SET torolt=1, indul=0 WHERE id=?", (pid,))
    con.execute("INSERT OR REPLACE INTO kihagyott SELECT ut, meret, mtime, 'törölt projekt képe' FROM kepek WHERE projekt=?", (pid,))
    con.execute("DELETE FROM kepek WHERE projekt=?", (pid,))


def erase(con, pid):
    """A projekt minden adata, a sorszámához kötött feljegyzésekkel együtt: a sorszámát egy későbbi projekt megkaphatja."""
    discard(con, pid)
    con.execute("DELETE FROM ertekek WHERE kulcs IN (SELECT 'probal:' || id FROM adagok WHERE projekt=?)", (pid,))
    for name in ("mester", "mag", "minta", "erzekenyseg", "kisbolygo", "fenygorbe", "kiadas"):
        con.execute("DELETE FROM ertekek WHERE kulcs=? OR kulcs LIKE ?", (f"{name}:{pid}", f"{name}:{pid}:%"))
    for table in ("adagok", "valtozatok", "eszlelesek", "naplo"):
        con.execute(f"DELETE FROM {table} WHERE projekt=?", (pid,))
    con.execute("DELETE FROM projektek WHERE id=?", (pid,))


def listing(root, kinds=None):
    out, kinds = {}, kinds or kepfajl.raws()
    for folder, dirs, files in os.walk(root):
        dirs[:] = sorted(d for d in dirs if not d.startswith((".", "@", "#")))
        for f in files:
            if f.lower().endswith(kinds) and not f.startswith("."):
                p = os.path.join(folder, f)
                try:
                    s = os.stat(p)
                except OSError:
                    continue
                out[p] = (s.st_size, s.st_mtime)
    return out


class Scanner:
    """Csak akkor vesz fel képeket, ha a mappa már egy ideje nem változott, tehát kész a másolás."""

    def __init__(self, cfg):
        self.cfg, self.last, self.since = cfg, None, 0.0
        self.waiting = 0

    def scan(self, con, now=None, tick=None):
        now = time.time() if now is None else now
        root = str(self.cfg.raw)
        if not os.path.isdir(root):
            raise OSError(f"A nyers mappa nem érhető el: {root}")
        files = listing(root)
        known = {r[0]: r[1] for r in con.execute("SELECT ut, meret FROM kepek")}
        known.update({r[0]: r[1] for r in con.execute("SELECT ut, meret FROM kihagyott")})
        known.update({r[0]: r[1] for r in con.execute("SELECT ut, meret FROM kalibralok")})
        fresh = {p: v for p, v in files.items() if known.get(os.path.relpath(p, root)) != v[0]}
        state = tuple(sorted((p, *v) for p, v in fresh.items()))
        if state != self.last:
            self.last, self.since = state, now
        self.waiting = len(fresh)
        if not fresh or now - self.since < self.cfg.settle:
            return 0
        n = self._take(con, root, fresh, tick or (lambda *_: None))
        self.last, self.waiting = None, 0
        return n

    @staticmethod
    def _head(p):
        try:
            return kepfajl.read_header(p)
        except (kepfajl.FitsError, OSError) as e:
            return e

    def _take(self, con, root, fresh, tick):
        added, dup, bad, cals, stacks, per = 0, 0, 0, 0, [], {}
        names, heads = sorted(fresh), {}
        with ThreadPoolExecutor(6) as pool:  # a fejlécek olvasása főleg a hálózatra vár
            for i, (p, h) in enumerate(zip(names, pool.map(self._head, names))):
                heads[p] = h
                tick(i + 1, len(names))
        con.execute("BEGIN")
        try:
            for p in names:
                size, mtime = fresh[p]
                rel = os.path.relpath(p, root)
                skip = lambda why: con.execute("INSERT OR REPLACE INTO kihagyott VALUES(?,?,?,?)", (rel, size, mtime, why))
                try:
                    h = heads[p]
                    if isinstance(h, Exception):
                        raise h
                    if kepfajl.is_stack(h):
                        skip("kész stack")
                        stacks.append((rel, h))
                        continue
                    if not kepfajl.is_raw(h):
                        skip("nem nyers kép")
                        continue
                    what = guess(rel, h)
                    if what is None:
                        skip("nem light kép")
                        continue
                    if what != "light":
                        cals += self._calibration(con, rel, h, what, size, mtime)
                        continue
                    row = describe(rel, h, size, mtime)
                except (kepfajl.FitsError, OSError, KeyError, ValueError, TypeError) as e:
                    skip(f"hibás fájl: {e}")
                    bad += 1
                    continue
                old = con.execute("SELECT id, ut FROM kepek WHERE uid=?", (row["uid"],)).fetchone()
                if old:
                    if os.path.exists(os.path.join(root, old["ut"])):
                        skip("ismétlődő kép")
                        dup += 1
                    else:  # áthelyezett fájl
                        con.execute("UPDATE kepek SET ut=?, meret=?, mtime=? WHERE id=?", (rel, size, mtime, old["id"]))
                    continue
                flt, mono = row["szuro"], row["bayer"] == szurok.MONO
                ra, dec = position(h)
                name = target(rel, h, folder=True)
                if ra is None and (known := objektumok.find(name)):
                    _, ra, dec = known
                if ustokos.is_comet(name):  # az üstökös éjszakánként más csillagok előtt jár, ezért estéként külön projekt
                    name = f"{name} {row['ejszaka']}"
                pr = find_project(con, name, flt, ra, dec, mono) or make_project(con, name, "mono" if mono else flt, ra, dec)
                if pr["csak_stack"]:
                    con.execute("UPDATE projektek SET csak_stack=0, kulso=NULL, meret=NULL WHERE id=?", (pr["id"],))
                con.execute(INSERT, dict(row, projekt=pr["id"], ivmp=scale(con, h)))
                added += 1
                per[pr["id"]] = per.get(pr["id"], 0) + 1
            for rel, h in stacks:
                self._external(con, rel, h)
            for pid, n in per.items():
                relabel(con, pid)
                name = con.execute("SELECT nev FROM projektek WHERE id=?", (pid,)).fetchone()[0]
                db.log(con, f"{name}: {n} új kép", pid)
            if cals:
                db.log(con, f"{cals} új kalibrációs kép")
            if dup:
                db.log(con, f"{dup} ismétlődő kép kihagyva")
            if bad:
                db.log(con, f"{bad} hibás fájl kihagyva")
            con.execute("COMMIT")
        except BaseException:
            con.execute("ROLLBACK")
            raise
        return added

    @staticmethod
    def _calibration(con, rel, h, kind, size, mtime):
        dev = device(h)
        when = str(h.get("DATE-OBS") or "")
        try:
            night = night_of(when)
        except ValueError:
            night = None
        con.execute("INSERT OR REPLACE INTO kalibralok(ut,uid,meret,mtime,fajta,eszkoz,szel,mag,exp,gain,hofok,szuro,ejszaka) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)",
                    (rel, f"{dev}|{when}", size, mtime, kind, dev, h["NAXIS1"], h["NAXIS2"], number(h, "EXPTIME", "EXPOSURE") or 0.0,
                     number(h, "GAIN", "ISOSPEED"), number(h, "CCD-TEMP"), str(h.get("FILTER") or not h.get("BAYERPAT") and szurok.from_path(rel) or NO_FILTER), night))
        return 1

    def _external(self, con, rel, h):
        """Máshol készült kész stack: csak akkor kap saját bejegyzést, ha nincs hozzá nyers kép."""
        (ra, dec), name, flt = position(h), target(rel, h), str(h.get("FILTER") or NO_FILTER)
        pr = find_project(con, name, flt, ra, dec)
        if pr and not pr["csak_stack"]:
            return
        pr = pr or make_project(con, name, flt, ra, dec, 1)
        ext = finished(rel, h)
        old = db.json.loads(pr["kulso"]) if pr["kulso"] else {}
        if ext["mp"] >= old.get("mp", 0):
            con.execute("UPDATE projektek SET kulso=?, meret=NULL WHERE id=?", (db.json.dumps(ext), pr["id"]))


def finished(rel, h):
    """Egy kész stack adatai: fájl, képek száma, záridő, összes fény."""
    m = re.search(r"Stacked_(\d+)_", os.path.basename(rel))
    n, exp = int(m.group(1)) if m else int(number(h, "STACKCNT", "NCOMBINE") or 0), number(h, "EXPTIME") or 0.0
    sec = number(h, "LIVETIME") or 0.0
    if n > 1 and sec and exp >= sec:  # van, amelyik program a záridő helyére is az összes fényt írja
        exp = sec / n
    return {"ut": rel, "db": n, "exp": exp, "mp": sec or n * exp}


def adopt(con, p, rel, h):
    """Egy üres saját projektből kész stack lesz: szerkeszthető, de nyers képpel nem bővíthető."""
    name, flt, (ra, dec) = target(rel, h), str(h.get("FILTER") or NO_FILTER), position(h)
    if ra is None and (known := objektumok.find(name)):
        _, ra, dec = known
    con.execute("UPDATE projektek SET csak_stack=1, indul=1, meret=NULL, kulso=?, szuro=?, ra=?, dec=? WHERE id=?", (db.json.dumps(finished(rel, h)), flt, ra, dec, p["id"]))
    if p["nev"] == NEW and name.lower() not in NAMELESS:
        rename(con, p, name, flt)


# ---- saját projektbe húzott képek ----

NEW = "Új projekt"  # ezt a nevet az első képek fejlécéből pontosítja


def new_project(con):
    pos = con.execute("SELECT COALESCE(MIN(sor),1)-1 FROM projektek").fetchone()[0]
    k = 1
    while con.execute("SELECT 1 FROM projektek WHERE slug=?", (f"uj-{k}",)).fetchone():
        k += 1
    cur = con.execute("INSERT INTO projektek(slug,nev,szuro,sor,mintazat,kezi,indul) VALUES(?,?,?,?,1,1,0)", (f"uj-{k}", NEW, NO_FILTER, pos))
    return con.execute("SELECT * FROM projektek WHERE id=?", (cur.lastrowid,)).fetchone()


def expand(paths):
    """Mappák és fájlok kibontása: (ismert képfájlok, még nem ismert csillagászati formátumok száma)."""
    files, other = {}, 0
    for path in paths:
        if os.path.isdir(path):
            files.update(listing(path, kepfajl.KNOWN))
            for _, dirs, names in os.walk(path):
                dirs[:] = [d for d in dirs if not d.startswith((".", "@", "#"))]
                other += sum(n.lower().endswith(kepfajl.UNKNOWN) and not n.startswith(".") for n in names)
        elif path.lower().endswith(kepfajl.KNOWN):
            s = os.stat(path)
            files[path] = (s.st_size, s.st_mtime)
        elif path.lower().endswith(kepfajl.UNKNOWN):
            other += 1
    return files, other


def guess(path, h):
    """Milyen kép: a fejléc dönt, ha nem mond semmit, a mappa vagy a fájl neve."""
    if h.get("IMAGETYP"):
        t = str(h["IMAGETYP"])
        return kalibracio.kind(t) or ("light" if t.lower()[:5] == "light" else None)
    for part in reversed(re.split(r"[\\/]", path)[-3:]):
        m = re.search(r"(?:^|[^a-z])(dark ?flat|flat ?dark|dark|flat|bias|offset|light)s?(?:[^a-z]|$)", part.lower().replace("_", " "))
        if m:
            return kalibracio.kind(m[1]) or "light"
    return "light"


def bring(con, root, p, paths, kind=None, tick=None):
    """Képek felvétele egy adott projektbe. Nem másol: a helyükön maradnak, a program csak olvassa őket.
    kind: ha a felhasználó megmondta, milyen képek (light, dark, flat, bias); None: magától szétválogatja."""
    files, other = expand(paths)
    names, out, why, nights, seen = sorted(files), {}, {}, set(), {}
    if other:
        why["ezt a képformátumot még nem ismerem"] = other
    fail = lambda t: why.__setitem__(t, why.get(t, 0) + 1)
    real = os.path.realpath(root)
    first, done = not con.execute("SELECT 1 FROM kepek WHERE projekt=?", (p["id"],)).fetchone(), []
    with ThreadPoolExecutor(6) as pool:
        heads = pool.map(Scanner._head, names)
        con.execute("BEGIN IMMEDIATE")
        try:
            for i, (path, h) in enumerate(zip(names, heads)):
                if tick:
                    tick(i + 1, len(names))
                if isinstance(h, Exception):
                    fail(str(h) if isinstance(h, kepfajl.FitsError) and path.lower().endswith(kepfajl.PHOTO + kepfajl.TIFF) else "hibás fájl")
                    continue
                full, (size, mtime) = os.path.realpath(path), files[path]
                rel = os.path.relpath(full, real) if full.startswith(real + os.sep) else full
                what = kind or guess(path, h)
                if kepfajl.is_stack(h):
                    done.append((rel, h))
                    continue
                if what is None or not kepfajl.is_raw(h):
                    fail("nem nyers kép")
                    continue
                if what != "light":
                    Scanner._calibration(con, rel, h, what, size, mtime)
                    out[what] = out.get(what, 0) + 1
                    continue
                try:
                    row = describe(rel, h, size, mtime)
                except (KeyError, ValueError, TypeError):
                    fail("nincs benne dátum vagy záridő")
                    continue
                old = con.execute("SELECT k.projekt, p.nev FROM kepek k JOIN projektek p ON p.id=k.projekt WHERE k.uid=? OR k.ut=?", (row["uid"], rel)).fetchone()
                if old:
                    fail("már benne van" if old["projekt"] == p["id"] else f"már a(z) {old['nev']} projektben van")
                    continue
                con.execute(INSERT, dict(row, projekt=p["id"], ivmp=scale(con, h)))
                con.execute("DELETE FROM kihagyott WHERE ut=?", (rel,))
                key = (target(path, h), "mono" if row["bayer"] == szurok.MONO else row["szuro"], *position(h))
                seen[key] = seen.get(key, 0) + 1
                nights.add((row["ejszaka"], row["eszkoz"]))
                out["light"] = out.get("light", 0) + 1
            if done and first and not seen and len(done) == 1:
                adopt(con, p, *done[0])
                out["stack"] = 1
            elif done:
                why["kész stack, nem nyers kép" if seen or not first else "kész stackből egyszerre csak egyet lehet megnyitni"] = len(done)
            if seen:
                (name, flt, ra, dec), _ = max(seen.items(), key=lambda q: q[1])
                if ra is None and p["ra"] is None and (known := objektumok.find(name)):
                    _, ra, dec = known
                if first:
                    ra, dec = (ra, dec) if ra is not None else (p["ra"], p["dec"])
                    con.execute("UPDATE projektek SET szuro=?, ra=?, dec=? WHERE id=?", (flt, ra, dec, p["id"]))
                    if p["nev"] == NEW and name.lower() not in NAMELESS:
                        rename(con, p, name, flt)
                con.execute("UPDATE projektek SET indul=0 WHERE id=? AND kezi=1", (p["id"],))
                relabel(con, p["id"])
            con.execute("COMMIT")
        except BaseException:
            con.execute("ROLLBACK")
            raise
    slug = con.execute("SELECT slug FROM projektek WHERE id=?", (p["id"],)).fetchone()[0]
    return dict(slug=slug, uj=out, kihagyva=sorted(([k, n] for k, n in why.items()), key=lambda q: -q[1]), eszlelesek=[list(q) for q in sorted(nights)])


def rename(con, p, name, flt):
    """Új név; amíg nem készült belőle semmi, a mappaneve is hozzáigazodik."""
    con.execute("UPDATE projektek SET nev=? WHERE id=?", (name, p["id"]))
    if p["ref"] or p["meret"]:
        return
    base = slug = slugify(name, flt)
    k = 2
    while con.execute("SELECT 1 FROM projektek WHERE slug=? AND id!=?", (slug, p["id"])).fetchone():
        slug, k = f"{base}-{k}", k + 1
    con.execute("UPDATE projektek SET slug=? WHERE id=?", (slug, p["id"]))
