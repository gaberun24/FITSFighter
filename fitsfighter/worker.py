"""A feldolgozó: egyszerre egy adagon dolgozik, és minden kész adag után menti az állapotot."""
import errno
import glob
import hashlib
import json
import os
import re
import signal
import sys
import time
import traceback
from collections import defaultdict, deque
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime

import cv2
import numpy as np

from . import align, config, db, eszlelesek, fajlok, felmeres, fenygorbe, fitsio, gep, halo, hibajelentes, ingest, kalibracio, katalogus, kepfajl, kisbolygo, mentes, meresek, mintazat, mozgokep, platesolve, preview, stack, stars, stilusok, szerkeszto, szurok, tarolo, ustokos, valtozas

CELL = 64


def in_window(window, now=None):
    if not window:
        return True
    a, b = (int(x[:2]) * 60 + int(x[3:]) for x in window.split("-"))
    now = now or datetime.now()
    m = now.hour * 60 + now.minute
    return a <= m < b if a <= b else m >= a or m < b


WEAK = "a gyengébbek közt van"  # a „legjobb képek aránya" miatt kimaradt, amúgy hibátlan kép


def stack_memory(size, drizzle, published=1):
    """Becsült memóriaigény GB-ban a kész kép méretéből: két gyűjtőkép-pár és a hozzájuk tartozó munkaterület."""
    if not size:
        return 0.0
    w, h = json.loads(size) if isinstance(size, str) else size
    return w * h * 1.35 * (drizzle / (published or 1)) ** 2 * 24 * 2.4 / 1e9 + 0.6


def frame_memory(w, h, n, mono=False):
    """Egy adag becsült memóriaigénye GB-ban: a nyers képek, a gyűjtőképek és a munkaterület."""
    return w * h * (2 * n + 1.25 * 4 * (6 * (1 if mono else 3) + 3 * 3)) / 1e9


class Catalog:
    """A projekt csillagkatalógusa a közös rácson. Mozaiknál menet közben bővül."""

    def __init__(self, data):
        self.d = data
        self.stars = np.array(data["csillagok"], np.float64).reshape(-1, 3)
        self.cells = {tuple(c) for c in data["cellak"]}

    @classmethod
    def new(cls, frame_id, s, exp, noise, w, h, ivmp):
        c = cls(dict(kep=frame_id, exp=exp, zaj=noise / exp, fwhm=stars.typical_fwhm(s), db=len(s), ivmp=ivmp, csillagok=[], cellak=[]))
        c.grow(s, np.eye(3), exp, 1.0, w, h)
        return c

    def grow(self, s, H, exp, trans, w, h):
        gx, gy = np.meshgrid(np.arange(CELL // 2, w, CELL), np.arange(CELL // 2, h, CELL))
        c = np.floor(align.apply(H, np.c_[gx.ravel(), gy.ravel()]) / CELL).astype(int)
        cells = set(map(tuple, c.tolist()))
        fresh = cells - self.cells
        if len(fresh) < 0.12 * len(cells):
            return False
        pos = align.apply(H, s)
        new = [i for i, k in enumerate(map(tuple, np.floor(pos / CELL).astype(int).tolist())) if k in fresh]
        rows = np.c_[pos[new], s[new, 2] / (exp * trans)]
        self.stars = np.r_[self.stars, rows]
        self.stars = self.stars[np.argsort(-self.stars[:, 2])][:4000]
        self.cells |= fresh
        return True

    def local(self, H, w, h):
        """A becsült képmező környékén lévő csillagok; becslés nélkül mind."""
        if H is None:
            return self.stars
        x0, y0, x1, y1 = stack.frame_box(H, w, h)
        s = self.stars
        near = s[(s[:, 0] > x0 - 80) & (s[:, 0] < x1 + 80) & (s[:, 1] > y0 - 80) & (s[:, 1] < y1 + 80)]
        return near if len(near) > 20 else s

    def dump(self):
        self.d["csillagok"] = np.round(self.stars, 3).tolist()
        self.d["cellak"] = sorted(map(list, self.cells))
        return json.dumps(self.d)


class Worker:
    def __init__(self, cfg):
        self.cfg = cfg
        self.con = db.connect(cfg.db)
        halo.CACHE, tarolo.FOLDER = os.path.join(cfg.cache, "_halo"), os.path.join(cfg.cache, "_reszek")
        gep.FILE = os.path.join(cfg.cache, "gep.json")
        self.scanner = ingest.Scanner(cfg)
        self.stop = False
        self.next_scan = 0.0
        self.checked = 0.0
        self.retry = {}
        self.debt = 0.0
        self.job = None
        self.fresh = None  # a most elkészült mesterkép: (fájl, tartalom), amíg a kiadása el nem viszi
        self.sky = None
        self.redo = set()
        self.calib = kalibracio.Library(self.con, str(cfg.raw), os.path.join(cfg.data, "kalibracio"))
        self.sense = 1.0  # a most feldolgozott távcső érzékenysége a viszonyítási képhez képest

    # ---- állapot és megszakítás ----

    def blocked(self):
        if self.stop:
            return "leáll"
        if db.get(self.con, "szunet", False):
            return "szünetel"
        if not in_window(db.get(self.con, "munkaido", self.cfg.window)):
            return "munkaidőn kívül"
        return None

    def state(self, text, **job):
        db.put(self.con, "dolgozo", {"ido": time.time(), "allapot": text, "varakozo": self.scanner.waiting, **job})

    def tick(self, phase=None, done=0, total=0):
        now = time.time()
        if now - self.checked < 0.7:
            return
        self.checked = now
        if self.blocked() or self.job and self.gone(self.job["projekt"]):
            raise stack.Stopped
        if self.job:
            self.state("dolgozik", **self.job, fazis=phase, kesz=done, ossz=total)

    def gone(self, slug):
        """Törölték-e közben a projektet, amelyiken épp dolgozik."""
        r = self.con.execute("SELECT torolt FROM projektek WHERE slug=?", (slug,)).fetchone()
        return r is None or bool(r[0])

    def scan_tick(self, done, total):
        now = time.time()
        if self.stop:
            raise stack.Stopped
        if now - self.checked > 0.7:
            self.checked = now
            self.state("új képek felvétele", kesz=done, ossz=total)

    def throttle(self, size):
        if self.cfg.read_mbs <= 0:
            return
        now = time.time()
        self.debt = max(self.debt, now) + size / 1e6 / self.cfg.read_mbs
        if self.debt - now > 0.5:
            time.sleep(min(self.debt - now - 0.3, 5))

    # ---- fő ciklus ----

    def run(self):
        signal.signal(signal.SIGTERM, lambda *_: setattr(self, "stop", True))
        signal.signal(signal.SIGINT, lambda *_: setattr(self, "stop", True))
        self.cleanup()
        while not self.stop:
            if not self.step():
                time.sleep(2)
        self.state("leállt")

    def step(self):
        """Egy adagnyi munka. True, ha volt mit csinálni."""
        now = time.time()
        if now >= self.next_scan:
            try:
                self.scanner.scan(self.con, tick=self.scan_tick)
                if db.get(self.con, "nas_hiba"):
                    db.put(self.con, "nas_hiba", None)
                    db.log(self.con, "A nyers mappa újra elérhető")
            except stack.Stopped:
                return False
            except OSError as e:
                if not db.get(self.con, "nas_hiba"):
                    db.log(self.con, str(e))
                db.put(self.con, "nas_hiba", str(e))
            self.next_scan = now + min(60, max(2, self.cfg.settle / 3))
        if self.erase(now):  # ez szünetben és munkaidőn kívül is megy, alig van vele munka
            return True
        why = self.blocked()
        if why:
            self.state(why)
            return False
        mentes.daily(self.con, self.cfg)  # a munka előtt, hogy több napos feldolgozás közben se maradjon el
        for p in self.con.execute("SELECT * FROM projektek WHERE torolt=0 ORDER BY sor").fetchall():
            if self.retry.get(p["id"], 0) > now or not p["indul"]:  # a saját projekt a felhasználó indítására vár
                continue
            try:
                if self.work(p):
                    if p["hiba"]:
                        self.con.execute("UPDATE projektek SET hiba=NULL WHERE id=?", (p["id"],))
                    return True
            except stack.Stopped:
                return False
            except Exception as e:
                if self.gone(p["slug"]):  # menet közben törölték, ilyenkor hiányozhat, amit keresett
                    return True
                full = isinstance(e, OSError) and e.errno in (errno.ENOSPC, errno.EDQUOT)
                text = "Betelt a tárhely" if full else str(e) if type(e) is RuntimeError else f"{type(e).__name__}: {e}"
                traceback.print_exc(file=sys.stderr)
                if type(e) is not RuntimeError:  # azt mi magunk jelezzük, érthető szöveggel
                    hibajelentes.remember(self.con, "feldolgozó", e)
                self.con.execute("UPDATE projektek SET hiba=? WHERE id=?", (text, p["id"]))
                if text != p["hiba"]:
                    db.log(self.con, f"{p['nev']}: hiba. {text}", p["id"])
                self.retry[p["id"]] = time.time() + 300
            finally:
                self.job = self.fresh = None
        self.state("üresjárat")
        return False

    def work(self, p):
        if p["csak_stack"]:
            return self.external(p) or self.survey(p) or self.redraw(p)
        if stack_memory(p["meret"], p["drizzle"], p["kesz_gen"] and self.published_scale(p)) > self.cfg.memory:
            raise RuntimeError("Ekkora képhez a drizzle nem fér el a memóriában, kapcsold ki")
        self.plan(p)
        self.recalibrate(p)
        todo = self.con.execute(f"SELECT * FROM adagok WHERE projekt=? AND allapot='var' AND NOT {eszlelesek.OFF.format('adagok.id')} ORDER BY ejszaka, id", (p["id"],)).fetchall()
        if todo:
            b, key = todo[0], f"probal:{todo[0]['id']}"
            tries = db.get(self.con, key, 0)
            if tries >= 3:  # háromszor félbeszakadt: ne induljon újra örökké
                raise RuntimeError("Egy adag feldolgozása többször megszakadt, valószínűleg kevés a memória. Más beállítással újraindul")
            db.put(self.con, key, tries + 1)
            try:
                self.batch(p, b, len(todo))
            except BaseException:
                db.put(self.con, key, tries)  # rendes hiba vagy szünet, nem összeomlás
                raise
            self.con.execute("DELETE FROM ertekek WHERE kulcs=?", (key,))
        if self.release(p) or todo:
            return True
        return self.rerank(p) or self.regroup(p) or self.pattern_ready(p) or self.locate_old(p) or self.hunt(p) or self.brightness(p) or self.measures(p) or self.survey(p) or self.redraw(p)

    def regroup(self, p):
        """Ki- vagy bekapcsolt észlelések után a mesterkép a kész éjszakák összegéből áll össze újra, a nyers képekhez nem nyúl."""
        key = f"mester:{p['id']}"
        info, want = db.get(self.con, key), eszlelesek.wanted(self.con, p)
        if not info or info["gen"] != p["gen"] or p["kesz_gen"] != p["gen"] or not want or set(info["adagok"]) == set(want):
            return False
        self.checked = 0
        self.job = dict(projekt=p["slug"], nev=p["nev"], adag=0, adagok=0)
        flt, was = self.filters(p, set(want)), info.get("szinek") or {}
        roles = szurok.roles(flt) if flt else {}
        d, have = self.folder(p["slug"]), dict(info["adagok"])
        drop, add = [k for k in have if k not in want], [k for k in want if k not in have]
        master = None
        if roles or was:
            drop, add, master = [], [], self.assemble(p, want, roles or {k: szurok.ALL for k in want})
        elif len(drop) + len(add) < len(want) and info["fajl"]:
            try:
                master = stack.load_part(os.path.join(d, info["fajl"]))
            except (OSError, ValueError):
                pass
        if master is None:  # kevesebb munka elölről összeadni
            drop, add, have = [], list(want), {}
        for i, k in enumerate(drop + add):
            self.tick("éjszakák egyesítése", i, len(drop) + len(add))
            part = stack.load_part(os.path.join(d, have[k] if k in drop else want[k]))
            master = stack.add_part(master, part, -1) if k in drop else stack.add_part(master, part)
        name = f"mester-{int(time.time() * 1000)}.bin"
        stack.save_part(os.path.join(d, name), master)
        db.put(self.con, key, {**{k: v for k, v in info.items() if k != "szinek"}, "fajl": name, "adagok": want, **({"szinek": roles} if roles else {})})
        if info["fajl"]:
            self.remove(d, info["fajl"])
        self.fresh, master = (name, master), None
        self.release(p, "a mesterkép a bekapcsolt észlelésekből újra összeállt")
        return True

    def measures(self, p):
        """Zajgörbe, határfényrend, félstackek és videó a kész projekthez; új mesterkép után újra."""
        folder = os.path.join(self.cfg.cache, p["slug"])
        info = db.get(self.con, f"mester:{p['id']}")
        try:
            made = os.path.getmtime(os.path.join(folder, "linearis.json"))
        except OSError:
            return False
        mark = (p["id"], "meres", made)
        if mark in self.redo or p["ustokos"] or p["kesz_gen"] != p["gen"] or not info or not info["fajl"]:
            return False
        if len(set((info.get("szinek") or {}).values())) > 1:  # külön szűrőkből összerakott színes képnél az éjszakák nem hasonlíthatók így össze
            return False
        try:
            with open(os.path.join(folder, "meresek.json")) as f:
                if json.load(f)["verzio"] == meresek.VERSION and os.path.getmtime(f.name) >= made:
                    return False
        except (OSError, ValueError, KeyError):
            pass
        self.redo.add(mark)
        d = self.folder(p["slug"])
        rows = self.con.execute("SELECT a.id, a.ejszaka, SUM(k.exp) s, julianday(MIN(k.ido)) t FROM adagok a JOIN kepek k ON k.adag=a.id WHERE a.projekt=? AND k.allapot='jo'"
                                " GROUP BY a.id ORDER BY a.ejszaka, a.id", (p["id"],)).fetchall()
        parts = [(os.path.join(d, info["adagok"][str(r["id"])]), float(r["s"]), r["ejszaka"], r["t"]) for r in rows if str(r["id"]) in info["adagok"]]
        if not parts:
            return False
        self.job = dict(projekt=p["slug"], nev=p["nev"], adag=0, adagok=0)
        self.checked = 0
        self.tick("mérések", 0, len(parts))
        master = stack.load_part(os.path.join(d, info["fajl"]))
        img, cover = stack.result(master)
        x, y, _, _ = box = stack.crop_box(cover)
        img, cover = img[y:box[3], x:box[2]], cover[y:box[3], x:box[2]]
        origin, scale = (x + master["x0"], y + master["y0"]), master["scale"]
        del master
        _, meta = szerkeszto.load_linear(folder)
        ref, wcs, cat = self.ref(p), json.loads(p["wcs_kep"]) if p["wcs_kep"] else None, None
        if wcs and self.tycho():
            h, w = img.shape[:2]
            ra, dec = platesolve.to_sky(wcs, w / 2, h / 2)
            date = self.con.execute("SELECT MIN(ido) FROM kepek WHERE projekt=?", (p["id"],)).fetchone()[0]
            cat = self.sky.cone(float(ra), float(dec), np.hypot(w, h) / 2 * platesolve.pixel_scale(wcs) / 3600, self.year(date))
        ok = cover > .3
        gain = meta.get("gain") or [float(g) for g in preview.white_balance(img, ok if ok.any() else np.ones(cover.shape, bool))]
        got = meresek.analyse(folder, [q[:2] for q in parts], p["nev"], img, cover, origin, gain, ref["fwhm"] * scale, wcs, cat, self.tick)
        h, w = (n // scale * scale for n in img.shape[:2])
        del img, cover
        zero = got["nulla"] - 5 * np.log10(scale) if got.get("nulla") else None  # a változásokat eredeti képpontméretben keresi
        seen = valtozas.analyse(folder, parts, (*origin, w, h, scale), ref["fwhm"] * scale, wcs, cat, zero, self.tick)
        for q in seen["uj"][:3]:
            db.log(self.con, f"{p['nev']}: változás a {q['nap']}-i éjszakán, nézd meg a projekt oldalán", p["id"])
        if seen["mozog"]:
            db.log(self.con, f"{p['nev']}: mozgó égitest lehet a képen, nézd meg a projekt oldalán", p["id"])
        if got["hatar"]:
            db.log(self.con, f"{p['nev']}: a képen {got['hatar']:.1f} magnitúdóig látszanak csillagok".replace(".", ","), p["id"])
        self.con.execute("UPDATE projektek SET frissitve=? WHERE id=?", (max(time.time(), int(p["frissitve"] or 0) + 1), p["id"]))
        return True

    def hunt(self, p):
        """Kisbolygók keresése a nyers képeken; csak akkor, ha a felhasználó kérte."""
        key = kisbolygo.key(p["id"])
        ask = db.get(self.con, key)
        if not ask:
            return False
        self.job = dict(projekt=p["slug"], nev=p["nev"], adag=0, adagok=0)
        self.checked = 0
        folder = os.path.join(self.cfg.cache, p["slug"])

        def tick(share, phase=kisbolygo.PHASE):
            if db.get(self.con, key) is None:
                raise kisbolygo.Cancelled
            self.tick(phase, round(100 * share), 100)

        old = kisbolygo.load(folder)
        if ask != "kert" and not (old and old.get("talalt")):  # közben törölték vagy új keresés kell
            self.con.execute("DELETE FROM ertekek WHERE kulcs=?", (key,))
            return False
        try:
            if ask == "nevek":
                out = kisbolygo.rename(old)
            elif ask == "film":
                out = self.films(p, old, lambda share: tick(share, mozgokep.PHASE))
            else:
                out = dict(self.asteroids(p, tick), kesz_db=p["kesz_db"])
        except (kisbolygo.Cancelled, stack.Stopped) as e:
            if isinstance(e, stack.Stopped):  # szünet vagy kilépés után elölről kezdi
                raise
            return True
        except Exception as e:
            if self.gone(p["slug"]):
                return True
            text = self.excuse(e, "kisbolygókereső", "A videó nem készült el" if ask == "film" else "A keresés nem sikerült")
            out = dict(old, filmhiba=text) if ask == "film" else dict(hiba=text, kesz_db=p["kesz_db"])
        kisbolygo.save(folder, out)
        for f in glob.glob(os.path.join(glob.escape(folder), "kisbolygo-*.npz")) if ask == "kert" else ():  # az előző keresés videói
            fajlok.remove(f)
        if ask == "kert" and out.get("talalt"):  # az eredmény már látszik, közben készülnek a videók
            db.put(self.con, key, "film")
        else:
            self.con.execute("DELETE FROM ertekek WHERE kulcs=?", (key,))
        if ask == "film":
            pass
        elif out.get("talalt"):
            names = ", ".join(kisbolygo.title(q) for q in out["talalt"][:4] if q["ismert"])
            db.log(self.con, f"{p['nev']}: {len(out['talalt'])} mozgó égitest a képeken" + (f": {names}" if names else ""), p["id"])
        elif "hiba" not in out:
            db.log(self.con, f"{p['nev']}: nem találtam mozgó égitestet", p["id"])
        self.con.execute("UPDATE projektek SET frissitve=? WHERE id=?", (max(time.time(), int(p["frissitve"] or 0) + 1), p["id"]))
        return True

    def excuse(self, e, where, default):
        """Mit írjon ki a felület, ha egy kérésre indított munka nem sikerült. A váratlan hiba a hibajelentésbe is bekerül."""
        if isinstance(e, OSError) and e.errno in (errno.ENOSPC, errno.EDQUOT):
            return "Betelt a tárhely"
        if type(e) is RuntimeError:
            return str(e)
        traceback.print_exc(file=sys.stderr)
        hibajelentes.remember(self.con, where, e)
        return default

    def raw_frames(self, rows):
        """A nyers képek sorban, a kalibráló képekkel javítva: (sor, kép). Ami nem olvasható, ott a kép None."""
        files = stack.reader([self.path(r["ut"]) for r in rows], 4)
        for r in rows:
            try:
                cfa = next(files)[1].result()[1]
            except (kepfajl.FitsError, FileNotFoundError):
                yield r, None
                continue
            self.throttle(cfa.nbytes)
            yield r, kalibracio.apply(cfa, self.calib.frames(r, self.tick)) if self.calib.signature(r) else cfa

    def films(self, p, old, tick):
        """Videó minden megtalált égitestről, a nyers képek kivágásaiból."""
        rows, folder = kisbolygo.rows(self.con, p["id"]), os.path.join(self.cfg.cache, p["slug"])
        plan = [(items, mozgokep.lots(rows, items)) for items in mozgokep.groups(old["talalt"])]
        todo, done, seen = max(sum(len(lot) for _, lots in plan for lot in lots), 1), 0, 0
        out = dict({k: v for k, v in old.items() if k != "filmhiba"}, talalt=[{k: v for k, v in q.items() if k != "film"} for q in old["talalt"]])
        for items, lots in plan:
            if not lots:
                continue
            fwhm = float(np.median([r["fwhm"] or 3 for lot in lots for r in lot]))
            grid = kisbolygo.Grid(json.loads(p["wcs"]), json.loads(p["wcs_kep"]), json.loads(p["meret"]), self.published_scale(p), fwhm, step=1)
            scenes, frames = [mozgokep.Scene(grid, q, fwhm) for q in items], self.raw_frames([r for lot in lots for r in lot])
            for lot in lots:
                for _ in lot:
                    r, cfa = next(frames)
                    done += 1
                    tick(.95 * done / todo)
                    if cfa is not None:
                        seen += 1
                        for s in scenes:
                            s.add(cfa, r)
                for s in scenes:
                    s.close(float(np.mean([kisbolygo.hours(r) for r in lot])))
            for q, s in zip(items, scenes):
                i = next(i for i, v in enumerate(old["talalt"]) if v is q)
                made = s.save(os.path.join(folder, f"kisbolygo-{i}.npz"))
                if made:
                    out["talalt"][i]["film"] = dict(made, kesz=int(time.time()))
        if not seen:
            raise RuntimeError("A nyers képek nem érhetők el, ezért nem tudok videót készíteni")
        if not any(q.get("film") for q in out["talalt"]):
            raise RuntimeError("Ehhez a részhez kevés a felvétel, ezért nem lett videó")
        return out

    def asteroids(self, p, tick):
        rows = kisbolygo.rows(self.con, p["id"])
        if not p["wcs"] or not p["wcs_kep"]:
            raise RuntimeError("Előbb meg kell találni, hová néz a kép az égen")
        wcs, image, size = json.loads(p["wcs"]), json.loads(p["wcs_kep"]), json.loads(p["meret"])
        grid = kisbolygo.Grid(wcs, image, size, self.published_scale(p), float(np.median([r["fwhm"] or 3 for r in rows])) if rows else 3.0)
        plan = kisbolygo.windows(rows, platesolve.pixel_scale(wcs), self.cfg.memory, grid.size[0] * grid.size[1])
        if not plan:
            raise RuntimeError(kisbolygo.TOO_SHORT)
        cat = None
        ra, dec = (float(q) for q in platesolve.to_sky(grid.wcs, grid.size[0] / 2, grid.size[1] / 2))
        radius = np.hypot(*grid.size) / 2 * grid.arcsec / 3600
        if self.tycho():
            cat = self.sky.cone(ra, dec, radius, self.year(rows[0]["ido"]))
        todo, done, lost, found, rest, limits, seen, named, share = sum(len(r) for w in plan for r in w), 0, 0, [], 0, [], [], True, 0
        for n, lots in enumerate(plan):
            flat, light, t = [r for lot in lots for r in lot], [], []
            source = self.raw_frames(flat)
            for lot in lots:
                frames = []
                for _ in lot:
                    done += 1
                    tick(.75 * done / todo + .25 * n / len(plan))
                    r, cfa = next(source)
                    if cfa is None:
                        lost += 1
                        continue
                    frames.append(grid.bring(stars.cool(cfa), r, np.array(json.loads(r["h"]))))
                if frames:
                    light.append(kisbolygo.combine(frames))
                    t.append(float(np.mean([kisbolygo.hours(r) for r in lot])))
            if len(light) < 6:
                continue
            base = .75 * done / todo + .25 * n / len(plan)
            field = kisbolygo.Field(grid, light, t)
            del light
            listed = kisbolygo.known(ra, dec, radius + .05, field.mid)
            got = field.find(lambda a, b: tick(base + .25 * a / max(b, 1) / len(plan)))
            got, more = kisbolygo.name(field, got, listed or [])
            zero = field.zero(cat)
            found += [kisbolygo.result(field, q, flat[0]["ejszaka"], zero) for q in got]
            rest, named = max(rest, more), named and listed is not None
            seen.append(dict(ido=round(field.mid, 4), ra=round(ra, 4), dec=round(dec, 4), sugar=round(radius + .05, 3), ora=round(float(field.t[-1] - field.t[0]), 2)))
            share = max(share, field.share)
            limits += [field.limit(zero)] if zero is not None else []
        if not seen:
            raise RuntimeError("A nyers képek nem érhetők el, ezért nem tudok keresni" if lost else kisbolygo.TOO_SHORT)
        return dict(talalt=kisbolygo.merge(found), halvany=rest, nevek=named, resz=round(share, 2), ablakok=seen, hatar=round(float(np.median(limits)), 1) if limits else None)

    def brightness(self, p):
        """Minden csillag fényének mérése a nyers képeken, a fénygörbékhez; csak akkor, ha a felhasználó kérte."""
        key = fenygorbe.key(p["id"])
        if not db.get(self.con, key):
            return False
        self.job = dict(projekt=p["slug"], nev=p["nev"], adag=0, adagok=0)
        self.checked = 0
        folder = os.path.join(self.cfg.cache, p["slug"])

        def tick(share):
            if db.get(self.con, key) is None:
                raise fenygorbe.Cancelled
            self.tick(fenygorbe.PHASE, round(100 * share), 100)

        try:
            table, out = self.photometry(p, folder, tick)
            table.save(folder)
        except fenygorbe.Cancelled:
            return True
        except stack.Stopped:
            raise
        except Exception as e:
            if self.gone(p["slug"]):
                return True
            out = dict(hiba=self.excuse(e, "fénygörbe", "A mérés nem sikerült"))
        fenygorbe.save(folder, dict(out, kesz_db=p["kesz_db"], mikor=int(time.time())))
        self.con.execute("DELETE FROM ertekek WHERE kulcs=?", (key,))
        if "hiba" not in out:
            db.log(self.con, f"{p['nev']}: {out['csillag']} csillag fényét mértem meg {out['kep']} képen" + (f", változó lehet: {len(out['valtozo'])}" if out["valtozo"] else ""), p["id"])
        self.con.execute("UPDATE projektek SET frissitve=? WHERE id=?", (max(time.time(), int(p["frissitve"] or 0) + 1), p["id"]))
        return True

    def photometry(self, p, folder, tick):
        rows = kisbolygo.rows(self.con, p["id"])
        if not p["wcs"] or not p["wcs_kep"]:
            raise RuntimeError("Előbb meg kell találni, hová néz a kép az égen")
        sets = fenygorbe.sets(rows)
        if not sets:
            raise RuntimeError(fenygorbe.FEW)
        rows = sorted((r for s in sets for r in s), key=kisbolygo.hours)
        wcs, fwhm = json.loads(p["wcs"]), float(np.median([r["fwhm"] or 3 for r in sets[0]]))
        grid = kisbolygo.Grid(wcs, json.loads(p["wcs_kep"]), json.loads(p["meret"]), self.published_scale(p), fwhm, step=1)
        try:
            xy = fenygorbe.find(szerkeszto.decode(*szerkeszto.load_linear(folder))[0], grid, fwhm)
        except FileNotFoundError:
            raise RuntimeError("Előbb el kell készülnie az összeadott képnek")
        got, done, seen = [], 0, 0
        for mine in sets:
            meter = fenygorbe.Meter(xy, float(np.median([r["fwhm"] or 3 for r in mine])))
            light, size = [], None
            with ThreadPoolExecutor(min(4, os.cpu_count() or 1)) as pool:
                waiting = deque()
                for r, cfa in self.raw_frames(mine):
                    done += 1
                    tick(.97 * done / len(rows))
                    if cfa is not None:
                        size = cfa.shape[1::-1]
                        waiting.append((r, pool.submit(meter.measure, cfa, r)))
                    if len(waiting) > 6:
                        q, job = waiting.popleft()
                        light.append((q, *job.result()))
                light += [(q, *job.result()) for q, job in waiting]
            seen += len(light)
            if len(light) >= fenygorbe.LEAST:
                made = fenygorbe.even(*(np.stack([q[k] for q in light]) for k in (1, 2, 3)), size)
                if made:
                    got.append(([q[0] for q in light], made))
        if not got:
            raise RuntimeError("Kevés a jól mérhető csillag, ezért nem tudok görbét készíteni" if seen else "A nyers képek nem érhetők el, ezért nem tudok mérni")
        ra, dec = platesolve.to_sky(wcs, xy[:, 0], xy[:, 1])
        x, y = xy.mean(0)
        mid = [float(q) for q in platesolve.to_sky(wcs, x, y)]
        cat = self.sky.cone(*mid, float(np.hypot(*(xy - (x, y)).T).max()) * platesolve.pixel_scale(wcs) / 3600 + .05, self.year(rows[0]["ido"])) if self.tycho() else []
        return fenygorbe.finish(got, ra, dec, cat, fwhm * platesolve.pixel_scale(wcs) / 3600)

    def survey(self, p):
        """Az égboltfelmérés képe a projekt helyéről, a háttér kiegyenlítéséhez. Projektenként egyszer, internet kell hozzá."""
        folder = os.path.join(self.cfg.cache, p["slug"])
        if not self.cfg.survey or not p["wcs_kep"] or not p["meret"] or not os.path.exists(os.path.join(folder, "linearis.json")):
            return False
        size, seen, key = json.loads(p["meret"]), felmeres.state(folder), ("felmeres", p["id"])
        if seen and seen["meret"] == size or self.retry.get(key, 0) > time.time():
            return False
        self.job = dict(projekt=p["slug"], nev=p["nev"], adag=0, adagok=0)
        self.checked = 0
        self.tick("égboltkép letöltése a háttérhez")
        try:
            ok = felmeres.fetch(folder, json.loads(p["wcs_kep"]), size, stilusok.dual(p["szuro"]))
        except (OSError, ValueError, kepfajl.FitsError) as e:  # nincs internet vagy nem válaszol: később újra
            self.retry[key] = time.time() + 6 * 3600
            print(f"égboltkép: {type(e).__name__}: {e}", file=sys.stderr)
            return False
        db.log(self.con, f"{p['nev']}: " + ("a háttér már az égbolthoz is mérhető a szerkesztőben" if ok else "ezt a helyet az égboltfelmérés nem fedi"), p["id"])
        return True

    # ---- az érzékelő mintázata ----

    def pool(self, p, r, own):
        """Az r képpel azonos távcső, záridő és időszak képei, amelyekből a mintázat kimérhető.
        Elsősorban más célpontokról: azokban biztosan nincs benne ennek a galaxisnak a halvány széle."""
        q = """SELECT k.id, k.ut, k.bayer, k.sik, k.h, k.projekt FROM kepek k WHERE k.allapot='jo' AND k.sik IS NOT NULL AND k.h IS NOT NULL AND COALESCE(k.kalib,'')=''
               AND k.eszkoz=? AND k.szel=? AND k.mag=? AND k.exp=? AND k.gain IS ? AND k.bayer=? AND ABS(julianday(k.ejszaka)-julianday(?))<=3 AND k.projekt{}? ORDER BY k.ido"""
        args = (r["eszkoz"], r["szel"], r["mag"], r["exp"], r["gain"], r["bayer"], r["ejszaka"], p["id"])
        rows = self.con.execute(q.format("!="), args).fetchall()
        if len(rows) < mintazat.NEED and own:
            rows = self.con.execute(q.format("="), args).fetchall()
        if len(rows) < mintazat.NEED:
            return []
        return [dict(x) for x in rows[::-(-len(rows) // mintazat.MOST)]]

    def pattern(self, p, r):
        """(mintázat, kulcs) egy képcsoporthoz. Kulcs None: még nincs elég kép; 'nincs': kimérve, de nem megbízható."""
        master = db.get(self.con, f"mester:{p['id']}")
        path = os.path.join(self.folder(p["slug"]), master["fajl"]) if master and master["fajl"] else None
        rows = self.pool(p, r, own=bool(path) and os.path.exists(path))
        if not rows:
            return None, None
        own = rows[0]["projekt"] == p["id"]
        memo = f"minta:{p['id']}:{p['gen']}:{r['eszkoz']}:{r['ejszaka']}:{r['exp']}:{r['gain']}:{int(own)}"
        d = os.path.join(self.cfg.data, "mintazat")
        key = db.get(self.con, memo)
        if key:
            f = os.path.join(d, key + ".npy")
            if key == "nincs":
                return None, key
            if os.path.exists(f):
                return np.load(f), key
        key = hashlib.sha1(json.dumps([own, [[x["id"], x["ut"]] for x in rows]]).encode()).hexdigest()[:16]
        f = os.path.join(d, key + ".npy")
        if not os.path.exists(f):
            mask = box = None
            if own:  # a saját célpont fényes és halvány részei ne kerüljenek a mintázatba
                m = stack.load_part(path)
                img, cover = stack.result(m)
                z = m["scale"]
                mask = mintazat.objects(img, cover, z)
                box = m["x0"] / z, m["y0"] / z, img.shape[1] / z, img.shape[0] / z
                del m, img, cover
            total = mintazat.Pattern()
            for i, (_, fut) in enumerate(stack.reader([self.path(x["ut"]) for x in rows])):
                self.tick("az érzékelő mintázatának mérése", i, len(rows))
                try:
                    cfa = fut.result()[1]
                except (kepfajl.FitsError, FileNotFoundError):
                    continue
                self.throttle(cfa.nbytes)
                e, ok = mintazat.residual(cfa, rows[i]["bayer"], np.array(json.loads(rows[i]["sik"]), np.float32))
                if own:
                    ok &= ~mintazat.in_frame(mask, box, json.loads(rows[i]["h"]), cfa.shape)
                total.add(e, ok)
            pat, trust = total.result()
            db.log(self.con, f"{p['nev']}: érzékelő mintázata {total.count} képből, {round(100 * trust)}% megbízhatósággal" + ("" if pat is not None else ", ezért nem használom"), p["id"])
            if pat is None:
                key = "nincs"
            else:
                os.makedirs(d, exist_ok=True)
                np.save(f + ".tmp.npy", pat)
                fajlok.replace(f + ".tmp.npy", f)
        db.put(self.con, memo, key)
        return (None if key == "nincs" else np.load(f)), key

    def clean(self, p, b, load):
        """Az adag képeiből levonja az érzékelő mintázatát. load: [(kép adatai, cfa)], helyben módosul.
        Visszaad: a használt mintázatok kulcsa, 'nincs', vagy None, ha még nincs hozzá elég kép."""
        used, missing = [], False
        for exp in sorted({r["exp"] for r, _ in load}):
            some = [i for i, (r, _) in enumerate(load) if r["exp"] == exp and not r["kalib"]]
            if not some:
                continue
            pat, key = self.pattern(p, load[some[0]][0])
            if key is None:
                missing = True
                continue
            if pat is not None:  # tényleg benne van-e ezekben a képekben
                s = n = 0
                for i in some[::max(1, len(some) // 24)]:
                    e, ok = mintazat.residual(load[i][1], load[i][0]["bayer"], np.array(json.loads(load[i][0]["sik"]), np.float32))
                    s, n = s + np.where(ok, e, 0), n + ok.astype(np.float32)
                k = mintazat.strength(s / np.maximum(n, 1), n > .3 * n.max(), pat)
                if not .6 < k < 1.5:
                    key = "nincs"
                    db.log(self.con, f"{p['nev']}: az érzékelő mintázata nem illik ezekhez a képekhez, kimarad", p["id"])
                else:
                    for i in some:
                        r, cfa = load[i]
                        load[i] = r, np.clip(cfa.astype(np.float32) - pat + .5, 0, 65535).astype(np.uint16)
            used.append(key)
        return None if missing else ",".join(used) or "nincs"

    def pattern_ready(self, p):
        """Ha az első körben még nem volt elég kép a mintázathoz, de most már van, azok az adagok egyszer újra sorra kerülnek."""
        if not p["mintazat"]:
            return False
        for b in self.con.execute("SELECT id FROM adagok WHERE projekt=? AND allapot='kesz' AND minta IS NULL AND db>0", (p["id"],)).fetchall():
            r = self.con.execute("SELECT * FROM kepek WHERE adag=? AND allapot='jo' LIMIT 1", (b["id"],)).fetchone()
            if r and self.pool(p, r, own=True):
                self.con.execute("UPDATE adagok SET allapot='var', minta='ujra' WHERE projekt=? AND allapot='kesz' AND minta IS NULL AND db>0", (p["id"],))
                db.log(self.con, f"{p['nev']}: már kimérhető az érzékelő mintázata, az adagok még egyszer sorra kerülnek", p["id"])
                return True
        return False

    # ---- plate solving ----

    def tycho(self):
        """A csillagkatalógus, ha már fent van."""
        if self.sky is None and self.cfg.catalog and os.path.exists(self.cfg.catalog):
            self.sky = katalogus.Catalog.open(self.cfg.catalog)
        return self.sky

    @staticmethod
    def year(date):
        return int(date[:4]) + (int(date[5:7]) - .5) / 12

    def locate(self, p, spots, scale, date):
        """A projekt közös rácsának égi koordinátái. A korábbi megoldásból indul, ha van."""
        if not self.tycho() or not scale or p["ra"] is None:
            return None
        old = json.loads(p["wcs"]) if p["wcs"] else None
        guess = old if old and "crval" in old else None
        look = lambda q, **k: platesolve.solve(spots, p["ra"], p["dec"], q, self.sky, self.year(date), **k)
        try:
            w = look(scale, guess=guess) or (look(scale) if guess else None)
            if not w and not guess:  # a kézzel megadott fókusz és célpont pontatlan lehet
                w = look(scale, wide=True)
        except (np.linalg.LinAlgError, ValueError):
            w = None
        if w and not guess:
            db.log(self.con, f"{p['nev']}: égi koordináták megvannak {w['db']} csillagból, {w['rms']:.1f}″ hibával".replace(".", ","), p["id"])
        elif not w and not old:
            db.log(self.con, f"{p['nev']}: az égi koordinátákat nem sikerült megállapítani", p["id"])
        return w

    def balance(self, img, wcs, year, zoom=1):
        h, w = img.shape[:2]
        ra, dec = platesolve.to_sky(wcs, w / 2, h / 2)
        cat = self.sky.cone(float(ra), float(dec), np.hypot(w, h) / 2 * platesolve.pixel_scale(wcs) / 3600, year)
        return preview.catalog_balance(img, wcs, cat, zoom) if len(cat) else None

    def locate_old(self, p):
        """Korábbi verzióval vagy a katalógus érkezése előtt elkészült mesterképek utólagos bemérése, projektenként egyszer."""
        ready = os.path.exists(os.path.join(self.cfg.cache, p["slug"], "linearis.json"))
        mark = (p["id"], self.tycho() is not None, p["ra"], p["ref"] and self.ref(p).get("ivmp"))  # a katalógus, a célpont vagy a fókusz megadása után még egyszer
        if mark in self.redo or p["kesz_gen"] != p["gen"] or (ready and (p["wcs"] or not self.tycho())):
            return False
        self.redo.add(mark)
        info = db.get(self.con, f"mester:{p['id']}")
        if not info or not info["fajl"]:
            return False
        self.job = dict(projekt=p["slug"], nev=p["nev"], adag=0, adagok=0)
        self.checked = 0
        self.tick("előnézet és égi koordináták")
        self.publish(p)
        db.put(self.con, f"kiadas:{p['id']}", dict(kep=info["fajl"], rajz=1))
        return True

    @staticmethod
    def published_scale(p):
        return p["kesz_drizzle"] or 1

    # ---- adagok kiosztása ----

    def plan(self, p):
        groups = defaultdict(list)
        for f in self.con.execute("SELECT id, ejszaka, eszkoz, szel, mag, bayer, szuro FROM kepek WHERE projekt=? AND adag IS NULL AND allapot!='hibas' ORDER BY ido", (p["id"],)):
            groups[f["ejszaka"], f["eszkoz"], f["szel"], f["mag"], f["szuro"] if f["bayer"] == szurok.MONO else None].append(f["id"])
        for (night, dev, w, h, flt), ids in groups.items():
            limit = self.cfg.batch if w * h <= 2_600_000 else max(20, self.cfg.batch // 2)
            limit = max(8, min(limit, int(self.cfg.memory * 3e8 / (2 * w * h))))  # nagy érzékelőnél kevesebb kép egyszerre
            old = self.con.execute(
                "SELECT adag, COUNT(*) n FROM kepek WHERE projekt=? AND ejszaka=? AND eszkoz=? AND szel=? AND mag=? AND (? IS NULL OR szuro=?) AND adag IS NOT NULL GROUP BY adag HAVING n+?<=? ORDER BY n LIMIT 1",
                (p["id"], night, dev, w, h, flt, flt, len(ids), limit)).fetchone()
            self.con.execute("BEGIN")
            if old:
                self.con.execute("UPDATE adagok SET allapot='var' WHERE id=?", (old["adag"],))
                self.con.executemany("UPDATE kepek SET adag=? WHERE id=?", [(old["adag"], i) for i in ids])
            else:
                for part in np.array_split(ids, -(-len(ids) // limit)):
                    b = self.con.execute("INSERT INTO adagok(projekt, ejszaka) VALUES(?,?)", (p["id"], night)).lastrowid
                    self.con.executemany("UPDATE kepek SET adag=? WHERE id=?", [(b, int(i)) for i in part])
            self.con.execute("COMMIT")

    def recalibrate(self, p):
        """Ha később érkezett dark vagy flat a már feldolgozott képekhez, az érintett adagok újra sorra kerülnek."""
        if not self.con.execute("SELECT 1 FROM kalibralok LIMIT 1").fetchone():
            return
        groups = self.con.execute("SELECT eszkoz, szel, mag, exp, gain, hofok, szuro, ejszaka, COALESCE(kalib,'') kalib FROM kepek WHERE projekt=? AND sik IS NOT NULL"
                                  " GROUP BY 1,2,3,4,5,ROUND(hofok),7,8,9", (p["id"],)).fetchall()
        for g in groups:
            if self.calib.signature(dict(g)) != g["kalib"]:
                cond = "projekt=? AND eszkoz=? AND exp=? AND gain IS ? AND ejszaka=? AND COALESCE(kalib,'')=?"
                args = (p["id"], g["eszkoz"], g["exp"], g["gain"], g["ejszaka"], g["kalib"])
                self.con.execute("BEGIN")
                self.con.execute(f"UPDATE adagok SET allapot='var' WHERE id IN (SELECT adag FROM kepek WHERE {cond})", args)
                self.con.execute(f"UPDATE kepek SET sik=NULL WHERE {cond}", args)
                self.con.execute("COMMIT")
                db.log(self.con, f"{p['nev']}: új kalibrációs képek, az érintett adagok újraszámolása", p["id"])

    # ---- egy adag ----

    def path(self, rel):
        return os.path.join(self.cfg.raw, rel)

    def reference(self, p, frames):
        """Viszonyítási kép: a minta legtöbb és legélesebb csillagú képe."""
        best = None
        for f in frames[::max(1, len(frames) // 12)]:
            self.tick("viszonyítási kép keresése")
            try:
                s, _, noise = stars.detect(kalibracio.apply(kepfajl.read(self.path(f["ut"]))[1], self.calib.frames(f, self.tick)))
            except (kepfajl.FitsError, FileNotFoundError):
                continue
            score = len(s) / max(stars.typical_fwhm(s), 1.0)
            if len(s) >= 12 and (best is None or score > best[0]):
                best = score, f, s, noise
        if best is None:
            return None
        _, f, s, noise = best
        return Catalog.new(f["id"], s, f["exp"], noise, f["szel"], f["mag"], f["ivmp"])

    def solve(self, cat, f, s, guess):
        z = f["ivmp"] / cat.d["ivmp"] if f["ivmp"] and cat.d["ivmp"] else 1.0
        P = np.diag([z, z, 1.0])
        t = s.copy()
        t[:, :2] *= z
        w, h = f["szel"] * z, f["mag"] * z
        near = cat.local(guess, w, h)
        got = align.solve(near, t, guess)
        if got is None and len(near) < len(cat.stars):
            near = cat.stars
            got = align.solve(near, t)
        if got is None:
            return None, guess
        H, (i, j), _ = got
        trans = float(np.median((s[j, 2] / f["exp"]) / near[i, 2]))
        return (H @ P, trans, len(i)), H

    def measure(self, cat, f, cfa, guess):
        s, bg, noise = stars.detect(cfa)
        got, guess = self.solve(cat, f, s, guess)
        m = dict(fwhm=stars.typical_fwhm(s), csillag=len(s), hatter=bg, zaj=noise, h=None, atlatszo=None, ok=None)
        if got is None:
            m["ok"] = "felhő, kevés csillag" if len(s) < 0.3 * cat.d["db"] else "nem illeszthető"
        else:
            H, trans, _ = got
            m.update(h=json.dumps(H.tolist()), atlatszo=trans)
            if self.sense and trans < 0.25 * self.sense:
                m["ok"] = "felhő"
            elif m["fwhm"] > 1.9 * cat.d["fwhm"]:
                m["ok"] = "életlen vagy bemozdult"
            else:
                cat.grow(s, H, f["exp"], trans, f["szel"], f["mag"])
        m["sik"] = json.dumps(np.round(stack.background_plane(cfa, f["bayer"]), 4).tolist())
        return m, guess

    def weight(self, p, cat, f):
        if p["sulyozas"] == "egyforma":
            return 1.0
        k = 1 / (f["exp"] * f["atlatszo"])
        w = (cat.d["zaj"] / (f["zaj"] * k)) ** 2
        if p["sulyozas"] == "zaj_elesseg" and f["fwhm"]:
            w *= min(1.5, max(0.3, cat.d["fwhm"] / f["fwhm"])) ** 2
        return float(w)

    def batch(self, p, b, left):
        t0 = time.time()
        rows = [dict(r) for r in self.con.execute("SELECT * FROM kepek WHERE adag=? ORDER BY ido", (b["id"],))]
        mono = bool(rows) and rows[0]["bayer"] == szurok.MONO
        if rows and (need := frame_memory(rows[0]["szel"], rows[0]["mag"], len(rows), mono)) > 1.15 * self.cfg.memory:
            raise RuntimeError(f"Ekkora képekhez ({rows[0]['szel']} × {rows[0]['mag']}) kevés a memória: {need:.1f} GB kellene".replace(".", ","))
        total = self.con.execute("SELECT COUNT(*) FROM adagok WHERE projekt=?", (p["id"],)).fetchone()[0]
        no = self.con.execute("SELECT COUNT(*) FROM adagok WHERE projekt=? AND (ejszaka, id) <= (?, ?)", (p["id"], b["ejszaka"], b["id"])).fetchone()[0]
        self.job = dict(projekt=p["slug"], nev=p["nev"], adag=no, adagok=total)
        self.checked = 0
        self.tick("képek olvasása", 0, len(rows))
        cat = Catalog(self.ref(p)) if p["ref"] else self.reference(p, rows)
        if cat is None:
            self.con.executemany("UPDATE kepek SET allapot='kizart', ok='túl kevés csillag' WHERE id=?", [(r["id"],) for r in rows])
            self.finish(p, b, None, 0, t0, no, total, len(rows))
            return
        for r in rows:  # a rangsor minden körben újra eldől, a hibátlan képek addig mind versenyben vannak
            if r["ok"] == WEAK:
                r["ok"] = None
        size0, guess, load, again = len(cat.stars), None, [], []
        other = self.other_scope(cat, rows[0])
        key = f"erzekenyseg:{p['id']}:{rows[0]['eszkoz']}" + (f":{rows[0]['szuro']}" if mono else "")
        self.sense = db.get(self.con, key) if other else 1.0
        for i, (_, fut) in enumerate(stack.reader([self.path(r["ut"]) for r in rows])):
            r = rows[i]
            self.tick("mérés és illesztés", i, len(rows))
            try:
                cfa = fut.result()[1]
            except (kepfajl.FitsError, FileNotFoundError) as e:
                r.update(allapot="hibas", ok=str(e) if isinstance(e, kepfajl.FitsError) else "a fájl eltűnt")
                self.store(r)
                continue
            self.throttle(cfa.nbytes)
            r["kalib"] = self.calib.signature(r)
            if r["kalib"]:
                cfa = kalibracio.apply(cfa, self.calib.frames(r, self.tick))
            if r["allapot"] == "uj" or not r["sik"]:
                m, guess = self.measure(cat, r, cfa, guess)
                r.update(m)
                if r["h"] is None:
                    again.append((r, cfa))
            r["allapot"] = "jo" if self.usable(r) else "kizart"
            self.store(r)
            if r["allapot"] == "jo":
                load.append((r, cfa))
        for r, cfa in again:  # mozaiknál a katalógus közben nőhetett
            if len(cat.stars) == size0 or r["ok"] != "nem illeszthető":
                break
            m, _ = self.measure(cat, r, cfa, None)
            r.update(m)
            r["allapot"] = "jo" if self.usable(r) else "kizart"
            self.store(r)
            if r["allapot"] == "jo":
                load.append((r, cfa))
        again.clear()
        if other and not self.sense:  # új távcső első adagja: előbb kiderül, mennyi a derült ég nála
            seen = [r["atlatszo"] for r in rows if r["atlatszo"]]
            if seen:
                self.sense = float(np.percentile(seen, 80))
                db.put(self.con, key, self.sense)
                for r, _ in load:
                    if r["atlatszo"] < 0.25 * self.sense:
                        r["ok"] = "felhő"
                        r["allapot"] = "jo" if self.usable(r) else "kizart"
                        self.store(r)
                load = [(r, c) for r, c in load if r["allapot"] == "jo"]
        if not p["ref"] or len(cat.stars) != size0:
            self.con.execute("UPDATE projektek SET ref=? WHERE id=?", (cat.dump(), p["id"]))
        weak = self.weak(p)
        for r in rows:
            if r["id"] in weak and r["ok"] is None:
                r["ok"] = WEAK
                r["allapot"] = "jo" if self.usable(r) else "kizart"
                self.store(r)
        load = [(r, c) for r, c in load if r["allapot"] == "jo"]
        part = comet = None
        if load:
            mark = self.clean(p, b, load) if p["mintazat"] else "nincs"
            if mark is None and b["minta"] == "ujra":
                mark = "nincs"  # a második körben sem volt meg minden záridőhöz: ne kerüljön újra és újra sorra
            self.con.execute("UPDATE adagok SET minta=? WHERE id=?", (mark, b["id"]))
            for i, (r, c) in enumerate(load):  # egyenként cserélve, hogy egyszerre ne kelljen kétszer annyi memória
                load[i] = r, stars.cool(c)
            frames = []
            for r, cfa in load:
                r["suly"] = self.weight(p, cat, r)
                self.con.execute("UPDATE kepek SET suly=? WHERE id=?", (r["suly"], r["id"]))
                frames.append(dict(cfa=cfa, plane=np.array(json.loads(r["sik"]), np.float32), H=np.array(json.loads(r["h"])),
                                   k=1 / (r["exp"] * r["atlatszo"]), w=r["suly"], noise=r["zaj"], bayer=r["bayer"], ido=r["ido"]))
            part = stack.stack_batch(frames, sigma=p["szigma"], drizzle=p["drizzle"], tick=self.tick, cfa=bool(p["szinpont"]), thorough=bool(p["alapos"]))
            if p["ustokos"] and not mono:
                comet = self.comet(p, frames)
            frames.clear()
        count, used = len(rows), len(load)
        load.clear()
        self.finish(p, b, part, used, t0, no, total, count, cat.stars if other and not mono else None, comet)

    def weak(self, p):
        """A kihagyandó képek, ha csak a legjobb N% kell. Azonos távcsövű és záridejű képek versenyeznek egymással:
        mennyi jelet adnak a zajhoz képest, és mennyire élesek. Kézzel berakott képet nem hagy ki."""
        if p["legjobb"] >= 100:
            return set()
        groups, out = defaultdict(list), set()
        for r in self.con.execute("SELECT id, eszkoz, szel, exp, atlatszo, zaj, fwhm, CASE WHEN bayer='MONO' THEN szuro END flt FROM kepek WHERE projekt=? AND h IS NOT NULL AND kezi=0"
                                  " AND (ok IS NULL OR ok=?) AND zaj>0 AND atlatszo>0 ORDER BY id", (p["id"], WEAK)):
            groups[r["eszkoz"], r["szel"], r["exp"], r["flt"]].append(r)
        for rows in groups.values():
            if len(rows) < 10:  # ennyiből nem érdemes válogatni
                continue
            mid = float(np.median([r["fwhm"] or 0 for r in rows])) or 1.0
            score = [(r["atlatszo"] / r["zaj"] * min(1.5, max(0.3, mid / (r["fwhm"] or mid)))) ** 2 for r in rows]
            drop = len(rows) * (100 - p["legjobb"]) // 100
            out |= {rows[i]["id"] for i in np.argsort(score, kind="stable")[:drop]}
        return out

    def rerank(self, p):
        """Új képek után a rangsor eltolódhat. Ha már számít, az érintett adagok újra sorra kerülnek."""
        if p["legjobb"] >= 100:
            return False
        want = self.weak(p)
        have = {r[0] for r in self.con.execute("SELECT id FROM kepek WHERE projekt=? AND ok=? AND kezi=0", (p["id"], WEAK))}
        moved = want ^ have
        total = self.con.execute("SELECT COUNT(*) FROM kepek WHERE projekt=?", (p["id"],)).fetchone()[0]
        if len(moved) <= max(2, 0.03 * total):
            return False
        self.con.execute("BEGIN")
        self.con.executemany("UPDATE adagok SET allapot='var' WHERE id=(SELECT adag FROM kepek WHERE id=?)", [(i,) for i in moved])
        self.con.execute("COMMIT")
        db.log(self.con, f"{p['nev']}: változott, melyik a legjobb {p['legjobb']}%, az érintett adagok újra sorra kerülnek", p["id"])
        return True

    def comet(self, p, frames):
        """Az adag második stackje, az üstökös magjára igazítva."""
        key = f"mag:{p['id']}:{p['gen']}"
        got = ustokos.follow(frames, db.get(self.con, key))
        if got is None:
            db.log(self.con, f"{p['nev']}: az üstökös magját nem sikerült követni ezen az adagon", p["id"])
            return None
        moved, anchor, keep = got
        db.put(self.con, key, anchor)
        return stack.stack_batch([dict(f, H=H, keep=k) for f, H, k in zip(frames, moved, keep)], sigma=min(2.2, p["szigma"]), drizzle=p["drizzle"], tick=self.tick, cfa=bool(p["szinpont"]), thorough=bool(p["alapos"]))

    def other_scope(self, cat, r):
        """Más távcsővel vagy fekete-fehér kameránál más szűrővel készült-e, mint a viszonyítási kép."""
        ref = self.con.execute("SELECT eszkoz, szuro FROM kepek WHERE id=?", (cat.d["kep"],)).fetchone()
        return bool(ref) and (ref[0] != r["eszkoz"] or r["bayer"] == szurok.MONO and ref[1] != r["szuro"])

    def ref(self, p):
        """A viszonyítási kép csillagai; a pixelmérete a képek közül jön, mert a fókuszt utólag is meg lehet adni."""
        d = json.loads(self.con.execute("SELECT ref FROM projektek WHERE id=?", (p["id"],)).fetchone()[0])
        r = self.con.execute("SELECT ivmp FROM kepek WHERE id=?", (d["kep"],)).fetchone()
        if r and r[0]:
            d["ivmp"] = r[0]
        return d

    def filters(self, p, batches):
        """{adag: szűrő} fekete-fehér kameránál, {adag: None} színesnél. None, ha nincs a projektben fekete-fehér kamera."""
        got = dict(self.con.execute("SELECT adag, MAX(CASE WHEN bayer='MONO' THEN szuro END) FROM kepek WHERE projekt=? AND adag IS NOT NULL GROUP BY adag", (p["id"],)).fetchall())
        got = {str(k): v for k, v in got.items() if str(k) in batches}
        return got if any(v is not None for v in got.values()) else None

    def assemble(self, p, files, roles):
        """A mesterkép elölről, a szűrők színei szerint. Az L-t nem adja hozzá, az a közzétételkor kerül rá."""
        master, d = None, self.folder(p["slug"])
        for i, (k, f) in enumerate(files.items()):
            self.tick("szűrők egyesítése", i, len(files))
            if roles[k] != szurok.LIGHT:
                master = stack.add_part(master, stack.load_part(os.path.join(d, f)), role=roles[k])
        return master

    @staticmethod
    def usable(r):
        if r["h"] is None or r["kezi"] < 0:
            return False
        return r["kezi"] > 0 or r["ok"] is None

    def store(self, r):
        self.con.execute("UPDATE kepek SET allapot=?, ok=?, fwhm=?, csillag=?, hatter=?, zaj=?, atlatszo=?, h=?, sik=?, kalib=? WHERE id=?",
                         [r[k] for k in ("allapot", "ok", "fwhm", "csillag", "hatter", "zaj", "atlatszo", "h", "sik", "kalib", "id")])

    # ---- mesterkép ----

    def folder(self, slug):
        d = os.path.join(self.cfg.data, slug)
        os.makedirs(d, exist_ok=True)
        return d

    def finish(self, p, b, part, used, t0, no, total, count, match=None, comet=None):
        self.checked = 0
        self.tick("mesterkép frissítése", 0, 0)
        d, gen, stamp = self.folder(p["slug"]), p["gen"], int(time.time() * 1000)
        key = f"mester:{p['id']}"
        info = db.get(self.con, key)
        master = None
        if info and info["gen"] == gen and info["fajl"]:
            try:
                master = stack.load_part(os.path.join(d, info["fajl"]))
            except (OSError, ValueError):
                info = None
        if not info or info["gen"] != gen or (info["adagok"] and master is None):
            master = None
            have = {}
            if info is None:  # sérült vagy hiányzó mesterkép: a kész részstackekből újra összerakható
                for r in self.con.execute("SELECT id, fajl FROM adagok WHERE projekt=? AND allapot='kesz' AND gen=? AND fajl IS NOT NULL AND id!=? AND NOT " + eszlelesek.OFF.format("adagok.id"), (p["id"], gen, b["id"])):
                    master = stack.add_part(master, stack.load_part(os.path.join(d, r["fajl"])))
                    have[str(r["id"])] = r["fajl"]
        else:
            have = dict(info["adagok"])
        old = have.pop(str(b["id"]), None)
        flt = self.filters(p, {*have, *([str(b["id"])] if part else [])})
        roles, was = szurok.roles(flt) if flt else {}, (info or {}).get("szinek") or {}
        if roles and (master is None or any(roles[k] != was.get(k) for k in have)):  # új szűrővel más színbe kerülhet az is, ami már megvolt
            master = self.assemble(p, have, roles)
        elif old and was.get(str(b["id"])) != szurok.LIGHT:
            master = stack.add_part(master, stack.load_part(os.path.join(d, old)), -1, role=was.get(str(b["id"])))
        name = rejected = None
        if part and match is not None and master is not None:
            f = stack.color_match(master, part, match[:600, :2])
            if f is not None:
                part["S"] *= f
                db.log(self.con, f"{p['nev']}: másik távcső színei összehangolva (piros {f[0]:.2f}×, kék {f[2]:.2f}×)".replace(".", ","), p["id"])
        if part:
            name = f"adag-{b['id']}-{stamp}.bin"
            stack.save_part(os.path.join(d, name), part)
            rejected = part["rejected"]
            if roles.get(str(b["id"])) != szurok.LIGHT:
                master = stack.add_part(master, part, own=True, role=roles.get(str(b["id"])))
            have[str(b["id"])] = name
        tail = dict((info or {}).get("ustokos") or {}) if info and info["gen"] == gen else {}
        old2 = tail.pop(str(b["id"]), None)
        if comet:
            tail[str(b["id"])] = f"adag-{b['id']}-{stamp + 1}.bin"
            stack.save_part(os.path.join(d, tail[str(b["id"])]), comet)
            comet = None
        mname = None
        if have:
            mname = f"mester-{stamp}.bin"
            stack.save_part(os.path.join(d, mname), master)
        self.con.execute("BEGIN")
        self.con.execute("UPDATE adagok SET allapot='kesz', gen=?, fajl=?, db=?, kizart=?, ido=? WHERE id=?",
                         (gen, name, used, rejected, time.time() - t0, b["id"]))
        db.put(self.con, key, dict(gen=gen, fajl=mname, adagok=have, ustokos=tail, **({"szinek": roles} if roles else {})))
        self.con.execute("COMMIT")
        gone = set(((info or {}).get("ustokos") or {}).values()) - set(tail.values())
        for f in ({b["fajl"], old, old2, info["fajl"] if info else None} | gone) - {None, name, mname}:
            self.remove(d, f)
        db.log(self.con, f"{p['nev']}: {no}. adag kész a {total} adagból, {count} képből {used} a stackben", p["id"])
        if have:
            self.fresh = mname, master  # a kiadása már a nyers képek nélkül, külön lépésben jön
        else:
            self.con.execute("UPDATE projektek SET kesz_db=0 WHERE id=?", (p["id"],))
            if not self.waiting(p):
                db.log(self.con, f"{p['nev']}: mesterkép kész, 0 kép", p["id"])

    def waiting(self, p):
        """Hány adag vár még összeadásra. A kikapcsolt észlelések nem számítanak, mert azok nem is kerülnek sorra."""
        return self.con.execute(f"SELECT COUNT(*) FROM adagok WHERE projekt=? AND allapot='var' AND NOT {eszlelesek.OFF.format('adagok.id')}", (p["id"],)).fetchone()[0]

    def contents(self, p):
        """A mesterképben lévő képek száma, összes ideje, az első és az utolsó időpontja."""
        return self.con.execute("SELECT COUNT(*) n, COALESCE(SUM(k.exp),0) s, MIN(k.ido) a, MAX(k.ido) z FROM kepek k JOIN adagok a ON a.id=k.adag"
                                " WHERE k.projekt=? AND k.allapot='jo' AND a.allapot='kesz' AND a.gen=? AND NOT " + eszlelesek.OFF.format("a.id"), (p["id"], p["gen"])).fetchone()

    def release(self, p, text=None):
        """A mesterkép kiadása, ha még nem az látszik: kép, égi koordináták, bélyegképek. Az összeadástól külön lépés: addigra a nyers képek
        felszabadulnak, és ha közben leáll a program vagy a gép, a következő indulásnál innen folytatódik."""
        p = self.con.execute("SELECT * FROM projektek WHERE id=?", (p["id"],)).fetchone()  # az adag közben változhatott
        key, info, done = f"kiadas:{p['id']}", db.get(self.con, f"mester:{p['id']}"), db.get(self.con, f"kiadas:{p['id']}") or {}
        if not info or not info["fajl"] or info["gen"] != p["gen"] or done.get("kep") == info["fajl"]:
            return False
        rest = self.waiting(p)
        if rest and p["kesz_gen"] not in (0, p["gen"]):  # teljes újraszámolás közben a régi, teljes kép látszik
            return False
        if not done and not self.fresh and p["kesz_gen"] == p["gen"] and p["kesz_db"] == self.contents(p)["n"]:  # korábbi verzióval készült, és ki is van adva
            db.put(self.con, key, dict(kep=info["fajl"]))
            return False
        tries = done.get("proba", 0) if done.get("most") == info["fajl"] else 0
        if tries >= 3:
            raise RuntimeError("Egy adag feldolgozása többször megszakadt, valószínűleg kevés a memória. Más beállítással újraindul")
        self.job = self.job or dict(projekt=p["slug"], nev=p["nev"], adag=0, adagok=0)
        self.checked = 0
        self.tick("mesterkép frissítése", 0, 0)
        db.put(self.con, key, {**done, "most": info["fajl"], "proba": tries + 1})
        try:
            self.publish(p)
        except BaseException:
            db.put(self.con, key, {**done, "most": info["fajl"], "proba": tries})  # rendes hiba vagy leállítás, nem összeomlás
            raise
        db.put(self.con, key, dict(kep=info["fajl"], **({} if rest else {"rajz": 1})))
        if not rest:
            self.styles(p)
            text = text or f"mesterkép kész, {self.contents(p)['n']} kép"
        if text:
            db.log(self.con, f"{p['nev']}: {text}", p["id"])
        halo.release()
        return True

    def redraw(self, p):
        """A kész kép az összeadás után még a zajmérés és az égboltkép nélkül rajzolódik ki, a szerkesztő viszont már azokkal számol. Ha megvannak,
        egyszer újrarajzolja a mentett szerkesztéssel, hogy a kész kép pontosan az legyen, amit a szerkesztő mutat."""
        key, folder = f"kiadas:{p['id']}", os.path.join(self.cfg.cache, p["slug"])
        done = db.get(self.con, key) or {}
        if not done.get("rajz"):
            return False
        rest = {k: v for k, v in done.items() if k != "rajz"}
        try:
            code, meta = szerkeszto.load_linear(folder)
        except (OSError, ValueError):
            meta = {}
        if done["rajz"] > 3 or not {"fedes", "zajminta", "felmeres"} & set(meta):  # háromszor félbeszakadt, vagy nincs mivel pontosítani
            db.put(self.con, key, rest)
            return False
        self.job = dict(projekt=p["slug"], nev=p["nev"], adag=0, adagok=0)
        self.checked = 0
        self.tick("mesterkép frissítése", 0, 0)
        db.put(self.con, key, {**done, "rajz": done["rajz"] + 1})
        edit = self.edits(p)
        preview.write_edited(folder, code, meta, edit)
        self.con.execute("UPDATE projektek SET frissitve=? WHERE id=?", (max(time.time(), int(p["frissitve"] or 0) + 1), p["id"]))
        db.put(self.con, key, rest if self.edits(p) == edit else {**done, "rajz": 1})  # ha közben új szerkesztést mentettek, azzal még egyszer
        halo.release()
        return True

    def publish(self, p):
        info = db.get(self.con, f"mester:{p['id']}") or {}
        name, master = self.fresh or (None, None)
        self.fresh = None
        if name != info["fajl"]:
            master = stack.load_part(os.path.join(self.folder(p["slug"]), info["fajl"]))
        roles = {k: v for k, v in (info.get("szinek") or {}).items() if k in info.get("adagok", {})}
        img, cover = stack.result(master, mono=bool(roles))
        master = {k: master[k] for k in ("x0", "y0")}  # innen már csak a helye kell, a gyűjtőképek felszabadulnak
        q = self.contents(p)
        ref = self.ref(p)
        if lights := [info["adagok"][k] for k, v in roles.items() if v == szurok.LIGHT]:
            img = self.with_light(p, master, img, cover, lights, ref)
        # 0..1 közé, a legfényesebb csillag 1,0; kis alap, hogy a háttér zaja ne legyen negatív
        out = np.moveaxis(img, 2, 0) * np.float32(ref["exp"] / 65535) + np.float32(0.01)
        np.maximum(out, 0, out=out)
        out[:, cover <= 0] = 0
        out /= max(1.0, float(out.max()))
        cards = [("OBJECT", p["nev"]), ("FILTER", p["szuro"]), ("STACKCNT", q["n"]), ("LIVETIME", float(q["s"]), "s"),
                 ("DATE-OBS", q["a"]), ("DATE-END", q["z"]), ("ROWORDER", "TOP-DOWN"), ("DRIZZLE", p["drizzle"]), ("CREATOR", "FITSFighter")]
        z, x0, y0 = p["drizzle"], master["x0"], master["y0"]
        wcs = self.locate(p, np.array(ref["csillagok"]), ref.get("ivmp"), q["a"])
        gain = None
        if wcs:
            here = platesolve.shift(wcs, x0, y0, z)
            cards += platesolve.cards(here)
            gain = self.balance(img, here, self.year(q["a"]), z)
        if roles and not szurok.true_colour(self.filters(p, set(info["adagok"])) or {}):
            gain = np.ones(3, np.float32)  # keskenysávú vagy fekete-fehér kép: a csillagok a szűrőnkénti közös fényskálán már fehérek
        if ref.get("ivmp"):
            cards.append(("PIXSCALE", platesolve.pixel_scale(wcs) / z if wcs else ref["ivmp"] / z, "arcsec/pixel"))
        fitsio.write(os.path.join(self.folder(p["slug"]), "mester.fit"), out, cards)
        del out
        tail = {k: v for k, v in (info.get("ustokos") or {}).items() if k in info.get("adagok", {})}
        if p["ustokos"] and tail:
            img, cover = self.with_comet(p, master, img, cover, tail.values(), ref, cards)
        folder = os.path.join(self.cfg.cache, p["slug"])
        code, meta, (w, h, cx, cy) = preview.write_linear(folder, img, cover, gain, ref["fwhm"] * z, self.apart(p, master, cover, info.get("adagok", {})))
        del img, cover
        preview.write_edited(folder, code, meta, self.edits(p))
        self.con.execute("UPDATE projektek SET kesz_gen=?, kesz_db=?, kesz_drizzle=?, meret=?, frissitve=?, wcs=?, wcs_kep=? WHERE id=?",
                         (p["gen"], q["n"], z, json.dumps([w, h]), time.time(), self.verdict(wcs), json.dumps(platesolve.shift(here, cx, cy)) if wcs else None, p["id"]))

    def one_filter(self, p, master, shape, files, channel=0):
        """Egyetlen szűrő képeinek stackje a mesterkép rácsán: (kép, lefedettség). channel: színes kamera részstackjéből melyik szín kell."""
        d, total = self.folder(p["slug"]), None
        for f in files:
            part = stack.load_part(os.path.join(d, f))
            total = stack.add_part(total, {**part, **{k: part[k][:, :, channel:channel + 1].copy() for k in ("S", "W")}}, own=True)
        one, cover = stack.result(dict(total, W=np.repeat(total["W"], 3, 2), S=np.repeat(total["S"], 3, 2)))
        h, w = shape
        T = np.float32([[1, 0, total["x0"] - master["x0"]], [0, 1, total["y0"] - master["y0"]]])  # egész képpontos eltolás
        return tuple(cv2.warpAffine(q, T, (w, h), flags=cv2.INTER_NEAREST) for q in (one[:, :, 0], cover))

    def with_light(self, p, master, img, cover, files, ref):
        """Az L szűrő képeinek összege adja a kép fényességét."""
        light, lc = self.one_filter(p, master, cover.shape, files)
        return szurok.with_light(img, cover, light, lc, ref["fwhm"] * p["drizzle"])

    def apart(self, p, master, cover, files):
        """A keverőnek szűrőnként külön is kell a stack: {betű: függvény, ami elkészíti}. Egyenként készülnek, hogy egyszerre csak egy legyen a memóriában.
        A piros és a zöld a folytonos fény levonásához kell, ezt színes kamera képe is adhatja. Egyetlen szűrőből nincs mit külön rétegre tenni."""
        groups = self.filters(p, set(files)) or {}
        mine = defaultdict(list)
        for b, f in groups.items():
            mine[None if f is None else szurok.letter(f) or szurok.LIGHT].append(files[b])
        if len(mine) < 2 or set(mine) <= set("RGB"):
            return {}
        jobs = {k: (v, 0) for k, v in mine.items() if k and k in "LHOSRG"}
        for c, k in enumerate("RG"):
            if None in mine and k not in jobs:
                jobs[k] = mine[None], c
        return {k: lambda v=v, c=c: self.one_filter(p, master, cover.shape, v, c)[0] for k, (v, c) in jobs.items()}

    def with_comet(self, p, master, img, cover, files, ref, cards):
        """A magra igazított stack külön FITS-be, az előnézethez pedig a két stack összerakva."""
        d, total = self.folder(p["slug"]), None
        for f in files:
            total = stack.add_part(total, stack.load_part(os.path.join(d, f)), own=True)
        h, w = img.shape[:2]
        dy, dx = total["y0"] - master["y0"], total["x0"] - master["x0"]
        c, cc = stack.result(total)
        big, bc = np.zeros_like(img), np.zeros((h, w), np.float32)
        y0, x0, y1, x1 = max(0, dy), max(0, dx), min(h, dy + c.shape[0]), min(w, dx + c.shape[1])
        big[y0:y1, x0:x1], bc[y0:y1, x0:x1] = c[y0 - dy:y1 - dy, x0 - dx:x1 - dx], cc[y0 - dy:y1 - dy, x0 - dx:x1 - dx]
        out = np.maximum(np.moveaxis(big, 2, 0) * np.float32(ref["exp"] / 65535) + np.float32(0.01), 0)
        out[:, bc <= 0] = 0
        fitsio.write(os.path.join(d, "ustokos.fit"), out / max(1.0, float(out.max())), cards)
        ok = cover > .5
        zaj = float(np.median([1.4826 * np.median(np.abs(img[:, :, k][ok][::7] - np.median(img[:, :, k][ok][::7]))) for k in range(3)])) + 1e-9
        level = np.median(big[bc > .5][::7], axis=0) if (bc > .5).any() else 0
        return ustokos.compose(img, cover, (np.where(bc[:, :, None] > 0, big - level, 0).astype(np.float32), bc), zaj, ref["fwhm"] * p["drizzle"])

    def styles(self, p):
        """A szerkesztő bélyegképei előre, hogy megnyitáskor ne kelljen rájuk várni."""
        self.checked = 0
        self.tick("bélyegképek a szerkesztőhöz")
        try:
            own = [(v["id"], v["nev"], json.loads(v["beallitas"])) for v in self.con.execute("SELECT * FROM valtozatok WHERE projekt=? ORDER BY ido", (p["id"],))]
            stilusok.items(os.path.join(self.cfg.cache, p["slug"]), p["szuro"], own=own)
        except Exception as e:  # enélkül is kész a kép, az oldal első megnyitáskor pótolja
            traceback.print_exc(file=sys.stderr)
            hibajelentes.remember(self.con, "bélyegképek", e)

    def edits(self, p):
        """A projekt mentett szerkesztése; frissen olvassa, mert menet közben is változhat."""
        r = self.con.execute("SELECT szerk FROM projektek WHERE id=?", (p["id"],)).fetchone()
        return json.loads(r[0]) if r and r[0] else None

    def verdict(self, wcs):
        """Mit írjon a projekthez: megoldás, sikertelen próba, vagy semmi, ha még nincs katalógus."""
        return json.dumps(wcs) if wcs else json.dumps({"hiba": 1}) if self.tycho() else None

    def external(self, p):
        ready = os.path.exists(os.path.join(self.cfg.cache, p["slug"], "linearis.json"))
        if not p["kulso"] or (p["meret"] and ready and (p["wcs"] or not self.tycho())):
            return False
        head, img = kepfajl.read(self.path(json.loads(p["kulso"])["ut"]))
        grey = img.ndim == 2
        img = np.repeat(img.astype(np.float32)[:, :, None], 3, 2) if grey else np.moveaxis(img.astype(np.float32), 0, 2)
        cover = cv2.erode((img.max(2) > 0).astype(np.uint8), np.ones((3, 3), np.uint8)).astype(np.float32)
        date = str(head.get("DATE-OBS") or "2025-01")
        wcs = self.locate(p, stars.detect(img[:, :, 1])[0], ingest.pixel_scale(head), date)
        gain = np.ones(3, np.float32) if grey else self.balance(img, wcs, self.year(date)) if wcs else None
        w, h, cx, cy = preview.write_all(os.path.join(self.cfg.cache, p["slug"]), img, cover, gain, self.edits(p))
        self.con.execute("UPDATE projektek SET meret=?, frissitve=?, wcs=?, wcs_kep=? WHERE id=?",
                         (json.dumps([w, h]), time.time(), self.verdict(wcs), json.dumps(platesolve.shift(wcs, cx, cy)) if wcs else None, p["id"]))
        db.put(self.con, f"kiadas:{p['id']}", dict(rajz=1))
        if not p["meret"]:
            db.log(self.con, f"{p['nev']}: kész stack beolvasva", p["id"])
            if kepfajl.stretched(head):
                db.log(self.con, f"{p['nev']}: ezt a képet már nyújtotta egy másik program, a szerkesztő a nyújtatlan stackkel ad jobb képet", p["id"])
        return True

    # ---- takarítás ----

    @staticmethod
    def remove(folder, name):
        """Csak a saját, ismert nevű munkafájljainkat törli."""
        if re.fullmatch(r"(adag-\d+|mester)-\d+\.bin", name or ""):
            try:
                os.unlink(os.path.join(folder, name))
            except FileNotFoundError:
                pass

    def erase(self, now):
        """A törölt projektek saját fájljai és adatai. A nyers képekhez nem nyúl. Az adatmappából csak a program ismert nevű fájljait
        viszi el, mert ott vannak a biztonsági mentések és a közös mintázatok is."""
        for p in self.con.execute("SELECT id, slug, nev FROM projektek WHERE torolt=1").fetchall():
            key = "torles", p["id"]
            if self.stop or self.retry.get(key, 0) > now:
                continue
            try:
                d, c = os.path.join(self.cfg.data, p["slug"]), os.path.join(self.cfg.cache, p["slug"])
                if not re.fullmatch(r"[a-z0-9][a-z0-9-]*", p["slug"]):
                    raise OSError(f"szokatlan mappanév: {p['slug']}")
                if os.path.isdir(d):
                    for f in os.listdir(d):
                        if re.fullmatch(r"((adag-\d+|mester)-\d+\.bin|(mester|ustokos)\.fit)(\.tmp)?", f):
                            fajlok.remove(os.path.join(d, f))
                    if not os.listdir(d):
                        os.rmdir(d)
                if os.path.isdir(c) and not os.path.islink(c):
                    fajlok.remove_tree(c)
            except OSError as e:  # például a NAS épp nem érhető el
                self.retry[key] = now + 300
                db.log(self.con, f"{p['nev']}: a törlés félbemaradt, később újra megpróbálom. {type(e).__name__}")
                continue
            self.con.execute("BEGIN IMMEDIATE")
            try:
                ingest.erase(self.con, p["id"])
                self.con.execute("COMMIT")
            except BaseException:
                self.con.execute("ROLLBACK")
                raise
            self.redo = {m for m in self.redo if m[0] != p["id"]}
            self.retry = {k: v for k, v in self.retry.items() if k != p["id"] and not (isinstance(k, tuple) and k[1] == p["id"])}
            db.log(self.con, f"{p['nev']}: projekt törölve, a nyers képek megmaradtak")
            return True
        return False

    def cleanup(self):
        """Áramszünet után maradt, sehol nem hivatkozott munkafájlok törlése."""
        for p in self.con.execute("SELECT id, slug FROM projektek").fetchall():
            d = os.path.join(self.cfg.data, p["slug"])
            if not os.path.isdir(d):
                continue
            keep = {r[0] for r in self.con.execute("SELECT fajl FROM adagok WHERE projekt=?", (p["id"],))}
            info = db.get(self.con, f"mester:{p['id']}") or {}
            keep |= {info.get("fajl"), *info.get("adagok", {}).values(), *(info.get("ustokos") or {}).values()}
            for f in os.listdir(d):
                if f not in keep:
                    self.remove(d, f)


def lock(path):
    """Egyszerre csak egy feldolgozó futhat; a zár a folyamat végén magától megszűnik."""
    path.parent.mkdir(parents=True, exist_ok=True)
    f = open(f"{path}.lock", "w")
    try:
        if os.name == "nt":
            import msvcrt
            msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl
            fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        sys.exit("Már fut egy feldolgozó ezzel az adatbázissal.")
    return f


def main():
    cfg = config.load()
    held = lock(cfg.db)  # noqa: F841  a változó tartja életben a zárat
    cv2.setNumThreads(max(1, os.cpu_count() or 1))
    Worker(cfg).run()


if __name__ == "__main__":
    main()
