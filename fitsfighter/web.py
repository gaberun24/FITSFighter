"""Webszerver: az oldal, az adatok és a beállítások."""
import ctypes
import hashlib
import io
import json
import os
import re
import shutil
import threading
import time
import uuid
import zipfile
from pathlib import Path
from typing import Annotated, Literal, Optional

import cv2
import numpy as np
import uvicorn
from fastapi import Depends, FastAPI, Header, HTTPException, Query, Request
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, Response, StreamingResponse
from pydantic import BaseModel, Field
from starlette.background import BackgroundTask
from starlette.concurrency import run_in_threadpool

from . import __version__, becsles, config, db, eszlelesek, fajlok, felmeres, fenygorbe, fitsio, gep, halo as halok, hibajelentes, ingest, kepfajl as fajtak, kevero, kisbolygo, lepes, minta, mozgokep, objektumok, platesolve, preview, retegfajl, retegforras, sablonok, stilusok, szerkeszto, tarolo, telepules, vagas
from .worker import WEAK, in_window, stack_memory

HERE = Path(__file__).parent / "web"
UPLOAD = 1 << 30  # a keverőhöz feltöltött képfájl legnagyobb mérete
class ProjectEdit(BaseModel):
    cel: Optional[float] = Field(None, gt=0, le=1000)
    drizzle: Optional[Literal[1, 2]] = None
    szigma: Optional[float] = Field(None, ge=1.5, le=8)
    sulyozas: Optional[Literal["zaj_elesseg", "zaj", "egyforma"]] = None
    ustokos: Optional[Literal[0, 1]] = None
    mintazat: Optional[Literal[0, 1]] = None
    szinpont: Optional[Literal[0, 1]] = None
    alapos: Optional[Literal[0, 1]] = None
    legjobb: Optional[Literal[100, 90, 80, 70, 60, 50]] = None


class Look(BaseModel):
    """A szerkesztő beállításai."""
    fekete: float = Field(0, ge=0, le=0.9)
    kozep: float = Field(1, ge=0.2, le=5)
    feher: float = Field(1, ge=0.05, le=1)
    zaj: float = Field(0, ge=0, le=1)
    szin: float = Field(0, ge=0, le=1)
    eles: float = Field(0, ge=0, le=1)
    telit: float = Field(1, ge=0, le=4)
    hatter: int = Field(0, ge=0, le=2)
    hdr: float = Field(0, ge=0, le=1)
    csillag: float = Field(0, ge=0, le=1)
    csszin: float = Field(0, ge=0, le=1)
    paletta: int = Field(0, ge=0, le=4)
    halo: int = Field(0, ge=0, le=1)
    sima: float = Field(0, ge=0, le=1)
    vilag: float = Field(0.05, ge=0, le=0.3)
    valodi: float = Field(0, ge=0, le=1)
    kiemel: float = Field(0, ge=0, le=1)
    hofok: float = Field(0, ge=-1, le=1)
    arny: float = Field(0, ge=-1, le=1)
    voros: float = Field(0, ge=-1, le=1)
    sarga: float = Field(0, ge=-1, le=1)
    zold: float = Field(0, ge=-1, le=1)
    cian: float = Field(0, ge=-1, le=1)
    kek: float = Field(0, ge=-1, le=1)
    bibor: float = Field(0, ge=-1, le=1)
    zoldki: float = Field(0, ge=0, le=1)
    porsav: float = Field(0, ge=0, le=1)
    haloe: int = Field(0, ge=0, le=1)
    halocs: int = Field(0, ge=0, le=1)
    halk: float = Field(0, ge=0, le=1)
    folt: float = Field(0, ge=0, le=1)
    kulon: int = Field(0, ge=0, le=1)
    csero: float = Field(.7, ge=0, le=1)
    cstelit: float = Field(1.3, ge=0, le=3)
    kerek: int = Field(0, ge=0, le=1)
    csmeret: float = Field(1, ge=.4, le=2)
    cslagy: float = Field(0, ge=0, le=1)
    udvar: int = Field(1, ge=0, le=1)
    kobj: float = Field(1, ge=0, le=1.5)
    kcs: float = Field(1, ge=0, le=1.5)
    kr: float = Field(1, ge=0, le=1.5)
    kg: float = Field(1, ge=0, le=1.5)
    kb: float = Field(1, ge=0, le=1.5)
    kmod: int = Field(0, ge=0, le=2)
    k_l: float = Field(0, ge=0, le=1.5)
    k_ha: float = Field(0, ge=0, le=1.5)
    k_o3: float = Field(0, ge=0, le=1.5)
    k_s2: float = Field(0, ge=0, le=1.5)
    k_1: float = Field(0, ge=0, le=1.5)
    k_2: float = Field(0, ge=0, le=1.5)
    k_3: float = Field(0, ge=0, le=1.5)
    s_ha: int = Field(kevero.DEFAULT["s_ha"], ge=0, le=0xffffff)
    s_o3: int = Field(kevero.DEFAULT["s_o3"], ge=0, le=0xffffff)
    s_s2: int = Field(kevero.DEFAULT["s_s2"], ge=0, le=0xffffff)
    s_1: int = Field(0xffffff, ge=0, le=0xffffff)
    s_2: int = Field(0xffffff, ge=0, le=0xffffff)
    s_3: int = Field(0xffffff, ge=0, le=0xffffff)
    vbal: float = Field(0, ge=0, le=0.95)
    vfel: float = Field(0, ge=0, le=0.95)
    vjobb: float = Field(1, ge=0.05, le=1)
    valul: float = Field(1, ge=0.05, le=1)


class Variant(BaseModel):
    nev: str = Field(min_length=1, max_length=40)
    beallitas: Look


class Layer(BaseModel):
    """Réteg egy másik projektből."""
    projekt: str = Field(max_length=200)
    fajta: Literal["ha", "o3", "kep", "csillag"]


class LayerEdit(BaseModel):
    levon: Optional[bool] = None


class Sample(BaseModel):
    nev: str = Field("Mintagalaxis", min_length=1, max_length=40)


class FrameEdit(BaseModel):
    kezi: Literal[-1, 0, 1]


class Pause(BaseModel):
    be: bool


class Device(BaseModel):
    mod: Literal["auto", "cpu", "gpu"]


class Server:
    """Processzor és memória a /proc alapján; ahol ez nincs (Mac), ott üres."""

    def __init__(self):
        self.last = None

    def read(self, cfg):
        out = {}
        try:
            v = [int(x) for x in Path("/proc/stat").read_text().split("\n", 1)[0].split()[1:9]]
            now = (sum(v), v[3] + v[4])
            if self.last and now[0] > self.last[0]:
                out["cpu"] = round(100 * (1 - (now[1] - self.last[1]) / (now[0] - self.last[0])))
            if not self.last or now[0] - self.last[0] > 150:
                self.last = now
            m = dict(re.findall(r"^(\w+):\s+(\d+)", Path("/proc/meminfo").read_text(), re.M))
            total, free = int(m["MemTotal"]) / 1048576, int(m["MemAvailable"]) / 1048576
            out.update(ram=round(total - free, 2), ram_ossz=round(total, 2))
        except (OSError, KeyError, ValueError, IndexError):
            pass
        try:
            d = shutil.disk_usage(cfg.data if cfg.data.exists() else cfg.data.parent)
            out.update(hely=round(d.free / 1e9), hely_ossz=round(d.total / 1e9))
        except OSError:
            pass
        return out


class Session(BaseModel):
    nap: str = Field(max_length=10)
    eszkoz: str = Field(max_length=200)
    be: Optional[bool] = None
    hely: Optional[int] = None


class Gear(BaseModel):
    eszkoz: str = Field(min_length=1, max_length=200)
    kamera: Optional[str] = Field(None, max_length=80)
    tavcso: Optional[str] = Field(None, max_length=80)
    szuro: Optional[str] = Field(None, max_length=80)
    fokusz: Optional[float] = Field(None, ge=4, le=20000)
    pixel: Optional[float] = Field(None, ge=1, le=50)


class Report(BaseModel):
    szoveg: str = Field(min_length=1, max_length=300_000)
    slug: Optional[str] = Field(None, max_length=200)


class Target(BaseModel):
    szoveg: str = Field(min_length=1, max_length=80)


class Bring(BaseModel):
    utak: list[str] = Field(min_length=1, max_length=20000)
    fajta: Literal["auto", "light", "dark", "flat", "bias", "darkflat"] = "auto"


class Place(BaseModel):
    id: Optional[int] = None
    nev: str = Field(min_length=1, max_length=60)
    leiras: Optional[str] = Field(None, max_length=120)
    lat: float = Field(ge=-90, le=90)
    lon: float = Field(ge=-180, le=180)
    horizont: Optional[list[tuple[float, float]]] = Field(None, max_length=720)
    alap: bool = False


PAGES = ("index.html", "logo.svg", "nyelv.js", "app.js", "galeria.js", "eszleles.js", "beallitas.js", "hiba.js", "statisztika.js", "kisbolygo.js", "fenygorbe.js", "tejut.jpg", "csillagok.json", "kivitel.js", "szerkeszto.js", "kevero.js", "sugo.js", "egbolt.js", "tervezo.js", "style.css")


def create(cfg):
    app = FastAPI(title="FITSFighter", docs_url=None, redoc_url=None, openapi_url=None)
    local = threading.local()
    server = Server()
    session, saving, sampling, filming, measured = szerkeszto.Session(), threading.Lock(), threading.Lock(), threading.Lock(), {}
    halok.CACHE, tarolo.FOLDER = str(cfg.cache / "_halo"), str(cfg.cache / "_reszek")
    gep.FILE = str(cfg.cache / "gep.json")

    def con():
        if not hasattr(local, "con"):
            local.con = db.connect(cfg.db)
        return local.con

    def ours(x_ff: Optional[str] = Header(None)):
        """Módosítás csak a saját oldalunkról: idegen weboldal ezt a fejlécet nem tudja elküldeni."""
        if x_ff != "1":
            raise HTTPException(403, "Hiányzó fejléc")

    def project(slug):
        p = con().execute("SELECT * FROM projektek WHERE slug=? AND torolt=0", (slug,)).fetchone()
        if not p:
            raise HTTPException(404, "Nincs ilyen projekt")
        return p

    def extra(p, name):
        """A feldolgozó utólagos mérései, ha már ehhez a mesterképhez készültek."""
        f, base = cfg.cache / p["slug"] / name, cfg.cache / p["slug"] / "linearis.json"
        try:
            return json.loads(f.read_text()) if f.stat().st_mtime >= base.stat().st_mtime else None
        except (OSError, ValueError):
            return None

    def place(c, pid=None):
        """Az alapértelmezett észlelési hely; amíg nincs, a szerver beállításából."""
        r = c.execute("SELECT * FROM helyek WHERE id=?", (pid or db.get(c, "alaphely", 0),)).fetchone()
        return dict(lat=r["lat"], lon=r["lon"], nev=r["nev"], horizont=json.loads(r["horizont"]) if r["horizont"] else None) if r else dict(lat=float(os.environ.get("FF_LAT", 47)), lon=float(os.environ.get("FF_LON", 17)), nev="", horizont=None)

    def dual(p):
        return stilusok.dual(p["szuro"])

    def sky(p):
        """Égi koordináták és feliratok az előnézeti képhez, a teljes méretű kép pixeleiben."""
        if not p["wcs_kep"] or not p["meret"]:
            return None
        w, (width, height) = json.loads(p["wcs_kep"]), json.loads(p["meret"])
        scale = platesolve.pixel_scale(w)

        def inside(items):
            out = []
            for name, ra, dec, size in items:
                x, y, ok = platesolve.to_pixel(w, ra, dec)
                if ok and 0 <= x < width and 0 <= y < height:
                    out.append([name, round(float(x), 1), round(float(y), 1), round(size * 30 / scale, 1)])
            return out

        return dict(**{k: w[k] for k in ("crval", "crpix", "cd")}, ivmp=scale, csillag=w["db"], hiba=w["rms"], objektumok=inside(objektumok.LIST), regiok=inside(objektumok.REGIOK))

    def movers(p):
        """A kisbolygókeresés állapota és eredménye, a mostani kép képpontjaiban."""
        c, got = con(), kisbolygo.load(str(cfg.cache / p["slug"])) or {}
        if p["csak_stack"] or p["kulso"] or not p["wcs_kep"] or not p["meret"]:
            return None
        w, fit = json.loads(p["wcs_kep"]), True
        if not got:
            fit = bool(kisbolygo.windows(kisbolygo.rows(c, p["id"]), platesolve.pixel_scale(json.loads(p["wcs"] or p["wcs_kep"]))))
        ask = db.get(c, kisbolygo.key(p["id"]))
        for q in got.get("talalt", []):
            x, y, _ = platesolve.to_pixel(w, np.array([u[0] for u in q["ut"]]), np.array([u[1] for u in q["ut"]]))
            q.update(hely=[[round(float(a), 1), round(float(b), 1)] for a, b in zip(x, y)], cim=kisbolygo.title(q) if q["ismert"] else None, biztos=bool(q["ismert"]) or q["jel"] >= kisbolygo.SURE)
        return dict({k: v for k, v in got.items() if k not in ("verzio", "ablakok")}, ora=round(sum(q["ora"] for q in got.get("ablakok", [])), 1), lehet=fit, keres=ask in ("kert", "nevek"), filmez=ask == "film", regi=bool(got) and got.get("kesz_db") != p["kesz_db"])

    def light(p):
        """A fénygörbék állapota: mikor, mennyi csillag, és melyik változott. A görbék külön kérésre jönnek."""
        if p["csak_stack"] or p["kulso"] or not p["wcs_kep"] or not p["meret"]:
            return None
        c, got = con(), fenygorbe.load(str(cfg.cache / p["slug"])) or {}
        fit = bool(got) or bool(fenygorbe.sets(kisbolygo.rows(c, p["id"])))
        for q in got.get("valtozo", []):
            x, y, _ = platesolve.to_pixel(json.loads(p["wcs_kep"]), np.array([q["ra"]]), np.array([q["dec"]]))
            q.update(x=round(float(x[0]), 1), y=round(float(y[0]), 1))
        return dict({k: v for k, v in got.items() if k != "verzio"}, lehet=fit, keres=db.get(c, fenygorbe.key(p["id"])) is not None, regi=bool(got) and got.get("kesz_db") != p["kesz_db"])

    def curves(p):
        """A projekt megmért csillagai. Egyszerre egy tábla van a memóriában, mert egymás után több csillagra is kattintanak."""
        path = cfg.cache / p["slug"] / "fenygorbe.npz"
        try:
            mark = (p["slug"], path.stat().st_mtime_ns)
            if measured.get("jel") != mark:
                measured.update(tabla=fenygorbe.Table.open(str(path.parent)), jel=mark)
            return measured["tabla"]
        except (OSError, KeyError, ValueError):
            raise HTTPException(404, "Ehhez a projekthez még nincs megmérve a csillagok fénye")

    def summary():
        c, out = con(), []
        sample = db.get(c, minta.KEY, 0)
        stats = {r["projekt"]: r for r in c.execute(
            "SELECT kepek.projekt, COUNT(*) db, SUM(exp) mp, SUM(allapot!='uj') kesz, SUM(allapot='jo' AND COALESCE(be,1)=1) jo, SUM(CASE WHEN allapot='jo' AND COALESCE(be,1)=1 THEN exp ELSE 0 END) jo_mp,"
            " SUM(allapot IN ('kizart','hibas')) kizart, SUM(allapot='kizart' AND kezi=0 AND ok=?) gyenge, COUNT(DISTINCT kepek.ejszaka) ejszakak FROM kepek LEFT JOIN eszlelesek e ON e.projekt=kepek.projekt AND e.ejszaka=kepek.ejszaka AND e.eszkoz=kepek.eszkoz GROUP BY kepek.projekt", (WEAK,))}
        parts = {r["projekt"]: r for r in c.execute(f"SELECT projekt, COUNT(*) n, SUM(allapot='var') var FROM adagok WHERE NOT {eszlelesek.OFF.format('adagok.id')} GROUP BY projekt")}
        exps = {}
        for r in c.execute("SELECT projekt, exp, COUNT(*) n FROM kepek GROUP BY projekt, exp ORDER BY exp DESC"):
            exps.setdefault(r["projekt"], []).append([r["exp"], r["n"]])
        work = db.get(c, "dolgozo", {})
        running = work.get("allapot") == "dolgozik" and time.time() - work.get("ido", 0) < 60
        need = becsles.estimate(c, work, running)
        window, paused, before = db.get(c, "munkaido", cfg.window), db.get(c, "szunet", False), 0.0
        order = c.execute("SELECT * FROM projektek WHERE torolt=0 ORDER BY sor").fetchall()
        if running:  # a futó adagot akkor is befejezi, ha közben más került a sor elejére
            order.sort(key=lambda p: p["slug"] != work.get("projekt"))
        eta = {}
        for p in order:
            if need.get(p["id"]) and not p["hiba"]:
                before += need[p["id"]]
                eta[p["id"]] = None if paused else becsles.finish(window, before)
        for p in sorted(order, key=lambda p: p["sor"]):
            s, a = stats.get(p["id"]), parts.get(p["id"])
            ext = json.loads(p["kulso"]) if p["kulso"] else None
            new = (s["db"] - s["kesz"]) if s else 0
            wait = (a["var"] if a else 0) or new
            state = "csak_stack" if p["csak_stack"] else "hiba" if p["hiba"] else "fut" if running and work.get("projekt") == p["slug"] else ("sor" if p["indul"] else "indithato") if wait else "ures" if p["kezi"] and not s else "kesz"
            why = p["hiba"]
            if state == "kesz" and s and s["db"] >= 20 and s["kizart"] - s["gyenge"] > 0.25 * s["db"]:  # amit a felhasználó hagyat ki, az nem gond
                state, why = "figyelem", f"A képek {round(100 * (s['kizart'] - s['gyenge']) / s['db'])}%-a kimaradt"
            out.append(dict(
                slug=p["slug"], nev=p["nev"], minta=p["id"] == sample, kezi=p["kezi"], szerkesztve=bool(p["szerk"]), alias=objektumok.ALIAS.get(p["nev"], ""), szuro=p["szuro"], ra=p["ra"], dec=p["dec"], cel=p["cel"], allapot=state, miert=why,
                db=s["db"] if s else (ext or {}).get("db", 0), mp=s["mp"] if s else (ext or {}).get("mp", 0), kesz=s["kesz"] if s else 0, jo=s["jo"] if s else 0,
                jo_mp=s["jo_mp"] if s else 0, kizart=s["kizart"] if s else 0, ejszakak=s["ejszakak"] if s else 0, exp=exps.get(p["id"], [[ext["exp"], ext["db"]]] if ext else []),
                adagok=a["n"] if a else 0, adag_var=a["var"] if a else 0, stackben=p["kesz_db"], kep=int(p["frissitve"] or 0) if p["meret"] else 0,
                meret=json.loads(p["meret"]) if p["meret"] else None, drizzle=p["drizzle"], szigma=p["szigma"], sulyozas=p["sulyozas"], ustokos=p["ustokos"], mintazat=p["mintazat"], szinpont=p["szinpont"], alapos=p["alapos"], legjobb=p["legjobb"], drizzle_fer=stack_memory(p["meret"], 2, p["kesz_drizzle"]) <= cfg.memory, ujraszamol=0 < p["kesz_gen"] < p["gen"],
                hatra=need.get(p["id"]), kesz_ekkor=eta.get(p["id"])))
        return out, {**work, "resz": becsles.batch_share(work) if running else 0}

    @app.get("/api/allapot")
    def allapot():
        projects, work = summary()
        c = con()
        window = db.get(c, "munkaido", cfg.window)
        alive = time.time() - work.get("ido", 0) < 90
        return dict(verzio=__version__, projektek=projects, dolgozo=work if alive else {**work, "allapot": "nem fut"}, szunet=db.get(c, "szunet", False), munkaido=window,
                    munkaidoben=in_window(window), nas_hiba=db.get(c, "nas_hiba"), mentes=db.get(c, "mentes"), szerver=server.read(cfg), hely=place(c), asztali=cfg.desktop,
                    naplo=[[r["ido"], r["szoveg"]] for r in c.execute("SELECT ido, szoveg FROM naplo ORDER BY id DESC LIMIT 60")])

    @app.get("/api/projekt/{slug}")
    def reszletek(slug: str):
        p, c = project(slug), con()
        nights = {}
        for r in c.execute("SELECT ejszaka, exp, COUNT(*) n, SUM(allapot='jo') jo, MIN(ido) a, MAX(ido) z FROM kepek WHERE projekt=? GROUP BY ejszaka, exp ORDER BY ejszaka, exp DESC", (p["id"],)):
            n = nights.setdefault(r["ejszaka"], dict(nap=r["ejszaka"], a=r["a"], z=r["z"], exp=[], mp=0, jo_mp=0))
            n["exp"].append([r["exp"], r["n"]])
            n["mp"] += r["exp"] * r["n"]
            n["jo_mp"] += r["exp"] * r["jo"]
            n["a"], n["z"] = min(n["a"], r["a"]), max(n["z"], r["z"])
        why = [[r["ok"], r["n"]] for r in c.execute("SELECT COALESCE(CASE WHEN kezi<0 THEN 'kézi döntés' END, ok) ok, COUNT(*) n FROM kepek WHERE projekt=? AND allapot IN ('kizart','hibas') GROUP BY 1 ORDER BY 2 DESC", (p["id"],))]
        ext = json.loads(p["kulso"]) if p["kulso"] else None
        # a távcső neve sorozatszám nélkül, mert a letöltött adatlapra is rákerül
        scopes = sorted({re.sub(r"\s*\S+_\S*$", "", r[0]).strip() or "Seestar" for r in c.execute("SELECT DISTINCT eszkoz FROM kepek WHERE projekt=? AND eszkoz>''", (p["id"],))})
        good = [[r[0], r[1]] for r in c.execute("SELECT exp, COUNT(*) FROM kepek WHERE projekt=? AND allapot='jo' GROUP BY exp ORDER BY exp DESC", (p["id"],))]
        return dict(ejszakak=list(nights.values()), jo_exp=good, kizarva=why, forras=ext["ut"] if ext else None, eg=sky(p),
                    szerk=json.loads(p["szerk"]) if p["szerk"] else None, szerkesztheto=(cfg.cache / p["slug"] / "linearis.json").is_file(), ketsavos=dual(p), halok=[n for n in ("zaj", "nagyit", "csillag") if halok.available(n)], meres=extra(p, "meresek.json"), valtozas=extra(p, "valtozas.json"), kisbolygok=movers(p), fenygorbe=light(p), vagas=vagas.suggest(str(cfg.cache / p["slug"])), tavcso=scopes, felmeres=bool((felmeres.state(cfg.cache / p["slug"]) or {}).get("van")),
                    valtozatok=[dict(id=r["id"], nev=r["nev"], beallitas=json.loads(r["beallitas"])) for r in c.execute("SELECT * FROM valtozatok WHERE projekt=? ORDER BY ido", (p["id"],))])

    @app.exception_handler(Exception)
    def varatlan_hiba(request: Request, e: Exception):
        """A felhasználó csak annyit lát, hogy hiba volt; a részletek megmaradnak a hibajelentéshez."""
        try:
            hibajelentes.remember(con(), f"weboldal, {request.method} {getattr(request.scope.get('route'), 'path', '?')}", e)
        except Exception:  # noqa: S110  a hiba följegyzése ne okozzon újabb hibát
            pass
        return JSONResponse({"detail": "A program hibát jelzett"}, 500)

    @app.get("/api/gep")
    def gep_allapot():
        """Min futnak a neurális hálók: a választás, a mért idők és az éppen használt eszköz."""
        return gep.info()

    @app.put("/api/gep", dependencies=[Depends(ours)])
    def gep_valasztas(e: Device):
        gep.choose(e.mod)
        return gep.info()

    @app.post("/api/gep/meres", dependencies=[Depends(ours)])
    def gep_meres():
        """Ugyanaz a próbakép a processzoron és a videokártyán; néhány másodperc."""
        if not halok.available("zaj"):
            raise HTTPException(404, "Nincs háló, amivel mérni lehetne")
        with saving:  # ha közben egy kép készül, a mérés hamis lenne
            gep.measure(os.path.join(halok.FOLDER, "zaj.onnx"))
        return gep.info()

    @app.get("/api/hibajelentes")
    def hibajelentes_szoveg(slug: Optional[str] = None):
        """A jelentés részei, kitakarva. Az oldal ebből állítja össze a szöveget, és a felhasználó ezt látja elküldés előtt."""
        return hibajelentes.report(con(), cfg, project(slug) if slug else None)

    @app.post("/api/hibajelentes.zip", dependencies=[Depends(ours)])
    def hibajelentes_keppel(e: Report):
        """Pontosan a látott szöveg, mellette a projekt kész képe."""
        pic, out = cfg.cache / project(e.slug)["slug"] / "kep.jpg" if e.slug else None, io.BytesIO()
        with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
            z.writestr("hibajelentes.txt", e.szoveg)
            if pic and pic.is_file():
                z.write(pic, "kep.jpg")
        return Response(out.getvalue(), media_type="application/zip")

    @app.post("/api/projektek", dependencies=[Depends(ours)])
    def uj_projekt():
        return dict(slug=ingest.new_project(con())["slug"])

    @app.post("/api/minta", dependencies=[Depends(ours)])
    def mintaprojekt(e: Sample):
        """A bemutató mintaprojektje rajzolt nyers képekkel; ha már megvan, a meglévő."""
        with sampling, lepes.watch(minta.KEY):
            lepes.tell("Nyers képek rajzolása")
            return dict(slug=minta.create(con(), cfg, e.nev.strip() or "Mintagalaxis", lambda i, n: lepes.tell("Nyers képek rajzolása", i, n)))

    @app.get("/api/minta/lepes")
    def minta_lepes():
        return lepes.now(minta.KEY)

    @app.delete("/api/projekt/{slug}", dependencies=[Depends(ours)])
    def projekt_torles(slug: str):
        """A projekt törlése. A nyers képekhez nem nyúl, csak a program által készített fájlokat és beállításokat törli."""
        p, c = project(slug), con()
        c.execute("BEGIN IMMEDIATE")
        try:
            ingest.discard(c, p["id"])
            c.execute("COMMIT")
        except BaseException:
            c.execute("ROLLBACK")
            raise
        session.drop(str(cfg.cache / p["slug"]))
        minta.forget(c, cfg, p["id"])
        return dict(ok=True)

    @app.get("/api/projekt/{slug}/eszlelesek")
    def eszlelesek_lista(slug: str):
        return eszlelesek.listing(con(), project(slug), str(cfg.raw))

    @app.patch("/api/projekt/{slug}/eszleles", dependencies=[Depends(ours)])
    def eszleles_modosit(slug: str, e: Session):
        p, c = project(slug), con()
        if e.hely and not c.execute("SELECT 1 FROM helyek WHERE id=?", (e.hely,)).fetchone():
            raise HTTPException(404, "Nincs ilyen hely")
        try:
            eszlelesek.switch(c, p, e.nap, e.eszkoz, e.be, e.hely if "hely" in e.model_fields_set else -1)
        except LookupError as x:
            raise HTTPException(404, str(x))
        except ValueError as x:
            raise HTTPException(409, str(x))
        return dict(ok=True)

    @app.put("/api/felszereles", dependencies=[Depends(ours)])
    def felszereles(g: Gear):
        """Kézzel megadott felszerelés; ugyanannál az eszköznél legközelebb is ez érvényes."""
        new = {k: v.strip() if isinstance(v, str) else v for k, v in g.model_dump(exclude={"eszkoz"}).items()}
        eszlelesek.set_gear(con(), g.eszkoz, {k: v for k, v in new.items() if v}, str(cfg.raw))
        return dict(ok=True)

    @app.patch("/api/projekt/{slug}/celpont", dependencies=[Depends(ours)])
    def celpont(slug: str, e: Target):
        project(slug)
        got = eszlelesek.settle(con(), slug, e.szoveg)
        if not got:
            raise HTTPException(404, "Ezt a célpontot nem ismerem. Írd be a koordinátáit, például: 5h35m17s -5°23'28\"")
        return dict(slug=got[0], nev=got[1])

    @app.post("/api/projekt/{slug}/kepek", dependencies=[Depends(ours)])
    def kepek_hozzaadasa(slug: str, e: Bring):
        """Képek a projektbe a helyükről, másolás nélkül. A szerveren csak a nyers mappából, az asztali programban bárhonnan."""
        p, root = project(slug), os.path.realpath(cfg.raw)
        if p["csak_stack"]:
            raise HTTPException(409, "Ebből csak kész stack van, nyers képpel nem bővíthető.")
        paths = [os.path.realpath(os.path.join(root, u)) for u in e.utak]
        if not cfg.desktop and any(q != root and not q.startswith(root + os.sep) for q in paths):
            raise HTTPException(403, "Csak a nyers mappából lehet képet hozzáadni.")
        if missing := [u for u, q in zip(e.utak, paths) if not os.path.exists(q)]:
            raise HTTPException(404, f"Nem található: {os.path.basename(missing[0])}")
        with lepes.watch(slug):
            lepes.tell("Képek beolvasása")
            return ingest.bring(con(), root, p, paths, None if e.fajta == "auto" else e.fajta, lepes.part)

    @app.get("/api/mappak")
    def mappak(ut: str = ""):
        """A nyers mappa almappái, a képeik számával; a szerveren ebből választ a felhasználó."""
        root = os.path.realpath(cfg.raw)
        here = os.path.realpath(os.path.join(root, ut))
        if here != root and not here.startswith(root + os.sep):
            raise HTTPException(403, "Ez a mappa nem érhető el.")
        try:
            items = sorted((d for d in os.scandir(here) if d.is_dir() and not d.name.startswith((".", "@", "#"))), key=lambda d: d.name.lower())
            count = lambda q: sum(n.lower().endswith(fajtak.KNOWN) for n in os.listdir(q))
            return dict(ut="" if here == root else os.path.relpath(here, root), db=count(here), mappak=[dict(nev=d.name, db=count(d.path)) for d in items[:500]])
        except OSError:
            raise HTTPException(404, "Ez a mappa nem érhető el.")

    @app.post("/api/projekt/{slug}/indit", dependencies=[Depends(ours)])
    def indit(slug: str):
        p, c = project(slug), con()
        if not c.execute("SELECT 1 FROM kepek WHERE projekt=?", (p["id"],)).fetchone():
            raise HTTPException(409, "Előbb kellenek a nyers képek.")
        c.execute("UPDATE projektek SET indul=1, hiba=NULL, sor=(SELECT MIN(sor) FROM projektek)-1 WHERE id=?", (p["id"],))
        db.log(c, f"{p['nev']}: a feldolgozás elindítva", p["id"])
        return dict(ok=True)

    @app.post("/api/projekt/{slug}/kisbolygok", dependencies=[Depends(ours)])
    def kisbolygok(slug: str, mit: Literal["kert", "nevek", "film"] = "kert"):
        """Keresés indítása, vagy csak a nevek újbóli lekérése, vagy a videók elkészítése. A feldolgozó végzi el."""
        p, c = project(slug), con()
        if p["csak_stack"] or p["kulso"] or not p["kesz_db"] or not p["wcs_kep"]:
            raise HTTPException(409, "Előbb össze kell adni a nyers képeket, és meg kell találni, hová néz a kép.")
        db.put(c, kisbolygo.key(p["id"]), mit)
        return dict(ok=True)

    @app.delete("/api/projekt/{slug}/kisbolygok", dependencies=[Depends(ours)])
    def kisbolygok_megse(slug: str):
        con().execute("DELETE FROM ertekek WHERE kulcs=?", (kisbolygo.key(project(slug)["id"]),))
        return dict(ok=True)

    @app.post("/api/projekt/{slug}/fenygorbe", dependencies=[Depends(ours)])
    def csillagfeny_meres(slug: str):
        """A csillagok fényének mérése a nyers képeken. A feldolgozó végzi el."""
        p, c = project(slug), con()
        if p["csak_stack"] or p["kulso"] or not p["kesz_db"] or not p["wcs_kep"]:
            raise HTTPException(409, "Előbb össze kell adni a nyers képeket, és meg kell találni, hová néz a kép.")
        db.put(c, fenygorbe.key(p["id"]), "kert")
        return dict(ok=True)

    @app.delete("/api/projekt/{slug}/fenygorbe", dependencies=[Depends(ours)])
    def csillagfeny_megse(slug: str):
        con().execute("DELETE FROM ertekek WHERE kulcs=?", (fenygorbe.key(project(slug)["id"]),))
        return dict(ok=True)

    @app.get("/api/projekt/{slug}/fenygorbe")
    def megmert_csillagok(slug: str):
        """Melyik csillagra lehet kattintani: [sorszám, x, y, magnitúdó] a mostani kép képpontjaiban. A beégett csillagnak nincs magnitúdója."""
        p = project(slug)
        tab = curves(p)
        x, y, ok = platesolve.to_pixel(json.loads(p["wcs_kep"]), tab.ra, tab.dec)
        return dict(csillag=[[i, round(float(x[i]), 1), round(float(y[i]), 1), round(float(tab.mag[i]), 1) if np.isfinite(tab.mag[i]) else None] for i in np.nonzero(ok & (np.isfinite(tab.mag) | tab.beegett))[0].tolist()])

    @app.get("/api/projekt/{slug}/fenygorbe/{n}")
    def egy_fenygorbe(slug: str, n: int, perc: Annotated[int, Query(ge=-1, le=60)] = -1):
        """Egy csillag görbéje. perc: ennyi perc átlaga egy pont; 0: minden kép külön; -1: a program választ."""
        tab = curves(project(slug))
        if not 0 <= n < len(tab.mag) or not np.isfinite(tab.mag[n]):
            raise HTTPException(404, "Nincs ilyen csillag")
        m = tab.minutes(n) if perc < 0 else perc
        return dict(n=n, ra=float(tab.ra[n]), dec=float(tab.dec[n]), mag=round(float(tab.mag[n]), 2), perc=m, kozel=bool(tab.kozel[n]), napok=[str(q) for q in tab.napok], **tab.curve(n, m))

    @app.get("/api/statisztika")
    def statisztika():
        c = con()
        sample = (minta.find(c) or {"slug": None})["slug"]  # a rajzolt mintakép nem észlelés
        return [r for r in eszlelesek.statistics(c, str(cfg.raw), objektumok.ALIAS) if r["slug"] != sample]

    @app.get("/api/telepulesek")
    def telepulesek(q: str = Query("", max_length=60)):
        """Településkereső az észlelési helyhez; a gépen lévő listából, internet nélkül."""
        return telepules.search(q)

    @app.get("/api/helyek")
    def helyek():
        c = con()
        return dict(alap=db.get(c, "alaphely"), helyek=[dict(id=r["id"], nev=r["nev"], leiras=r["leiras"], lat=r["lat"], lon=r["lon"], horizont=json.loads(r["horizont"]) if r["horizont"] else None)
                                                        for r in c.execute("SELECT * FROM helyek ORDER BY id")])

    @app.post("/api/helyek", dependencies=[Depends(ours)])
    def hely_mentes(h: Place):
        c = con()
        line = json.dumps(sorted([round(a % 360, 1), round(b, 1)] for a, b in h.horizont)) if h.horizont else None
        if h.id:
            if not c.execute("UPDATE helyek SET nev=?, leiras=?, lat=?, lon=?, horizont=? WHERE id=?", (h.nev.strip(), h.leiras, h.lat, h.lon, line, h.id)).rowcount:
                raise HTTPException(404, "Nincs ilyen hely")
            pid = h.id
        else:
            pid = c.execute("INSERT INTO helyek(nev, leiras, lat, lon, horizont) VALUES(?,?,?,?,?)", (h.nev.strip(), h.leiras, h.lat, h.lon, line)).lastrowid
        if h.alap or db.get(c, "alaphely") is None:
            db.put(c, "alaphely", pid)
        return dict(id=pid)

    @app.delete("/api/helyek/{pid}", dependencies=[Depends(ours)])
    def hely_torles(pid: int):
        c = con()
        if not c.execute("DELETE FROM helyek WHERE id=?", (pid,)).rowcount:
            raise HTTPException(404, "Nincs ilyen hely")
        c.execute("UPDATE eszlelesek SET hely=NULL WHERE hely=?", (pid,))
        if db.get(c, "alaphely") == pid:
            r = c.execute("SELECT MIN(id) FROM helyek").fetchone()[0]
            db.put(c, "alaphely", r)
        return dict(ok=True)

    @app.get("/api/projekt/{slug}/kepek")
    def kepek(slug: str, tol: int = Query(0, ge=0), csak: Literal["mind", "kizart"] = "mind"):
        p, c = project(slug), con()
        cond = "projekt=?" + (" AND allapot IN ('kizart','hibas')" if csak == "kizart" else "")
        total = c.execute(f"SELECT COUNT(*) FROM kepek WHERE {cond}", (p["id"],)).fetchone()[0]
        rows = c.execute(f"SELECT id, ido, exp, fwhm, csillag, hatter, atlatszo, suly, allapot, ok, kezi, h IS NOT NULL illesztve FROM kepek WHERE {cond} ORDER BY ido LIMIT 25 OFFSET ?", (p["id"], tol))
        return dict(ossz=total, kepek=[dict(r) for r in rows])

    @app.get("/api/projekt/{slug}/szerkeszto")
    def szerkeszto_kep(slug: str, zaj: float = Query(0, ge=0, le=1), szin: float = Query(0, ge=0, le=1), eles: float = Query(0, ge=0, le=1), hatter: int = Query(0, ge=0, le=2),
                       hdr: float = Query(0, ge=0, le=1), csillag: float = Query(0, ge=0, le=1), csszin: float = Query(0, ge=0, le=1), paletta: int = Query(0, ge=0, le=4), halo: int = Query(0, ge=0, le=1), sima: float = Query(0, ge=0, le=1), porsav: float = Query(0, ge=0, le=1), haloe: int = Query(0, ge=0, le=1), halocs: int = Query(0, ge=0, le=1), halk: float = Query(0, ge=0, le=1), folt: float = Query(0, ge=0, le=1), kulon: int = Query(0, ge=0, le=1), kerek: int = Query(0, ge=0, le=1), csmeret: float = Query(1, ge=.4, le=2), cslagy: float = Query(0, ge=0, le=1), udvar: int = Query(1, ge=0, le=1), csak_elokeszit: bool = False):
        """A szűrt, nyújtott kép 16 biten; a szinteket és a telítettséget a böngésző teszi rá."""
        p = project(slug)
        try:
            folder = cfg.cache / p["slug"]
            with lepes.watch(slug):
                version = (folder / "linearis.npy").stat().st_mtime_ns
                img, scale, need = session.blend(str(folder), version, look := dict(szerkeszto.DEFAULT, zaj=max(zaj, 0.01) if csak_elokeszit else zaj, szin=szin, eles=eles, hatter=hatter, hdr=hdr, csillag=csillag, csszin=csszin, paletta=paletta, halo=halo, sima=sima, porsav=porsav, haloe=haloe, halocs=halocs, halk=halk, folt=folt, kulon=kulon, kerek=kerek, csmeret=csmeret, cslagy=cslagy, udvar=udvar))
                stars = None if csak_elokeszit else session.stars(str(folder), version, look)
        except FileNotFoundError:
            raise HTTPException(404, "Ehhez a projekthez még nincs szerkeszthető kép")
        extra = {} if need is None else {"X-Hdr": f"{need:.2f}"}
        if csak_elokeszit:
            return Response(status_code=204, headers=extra)
        body = [img.tobytes()]
        if stars:  # a kép után, néggyel osztható helyen: a csillagos pontok sorszáma, majd a fényük
            at, light, f = stars
            extra |= {"X-Csillagok": str(len(at)), "X-Nyujtas": f"{f:.6f}"}
            body += [b"\0" * (-len(body[0]) % 4), at.tobytes(), light.tobytes()]
        return Response(b"".join(body), media_type="application/octet-stream",
                        headers={"X-Szelesseg": str(img.shape[1]), "X-Magassag": str(img.shape[0]), "X-Kicsinyites": f"{scale:.4f}", "Cache-Control": "no-store", **extra})

    @app.get("/api/projekt/{slug}/lepesek.jpg")
    def lepesek_kepei(slug: str, look: Annotated[Look, Query()]):
        """A lépéssor kis képei egymás alatt. 409, amíg a szerkesztő nagy képe el nem készült."""
        folder = cfg.cache / project(slug)["slug"]
        try:
            img = session.steps(str(folder), (folder / "linearis.npy").stat().st_mtime_ns, {**szerkeszto.DEFAULT, **look.model_dump()})
        except FileNotFoundError:
            raise HTTPException(404, "Ehhez a projekthez még nincs szerkeszthető kép")
        if img is None:
            raise HTTPException(409, "Előbb a nagy képnek kell elkészülnie")
        return Response(cv2.imencode(".jpg", img[:, :, ::-1], [cv2.IMWRITE_JPEG_QUALITY, 86])[1].tobytes(), media_type="image/jpeg", headers={"Cache-Control": "no-store"})

    # ---- a keverő rétegei ----

    def layer_folder(slug):
        p = project(slug)
        folder = cfg.cache / p["slug"]
        if not (folder / "linearis.npy").is_file():
            raise HTTPException(404, "Ehhez a projekthez még nincs szerkeszthető kép")
        return p, folder

    def layer_list(p, folder):
        keep = ("nev", "forras", "fajta", "projekt", "levon", "hiba")
        mine = retegforras.items(str(folder), dual(p))
        rows = con().execute("SELECT slug, nev, szuro FROM projektek WHERE torolt=0 AND id!=? AND kesz_db>0 ORDER BY nev!=?, nev, szuro", (p["id"], p["nev"])).fetchall()
        return dict(retegek=[dict(hely=s, **{k: mine[s][k] for k in keep if mine[s].get(k) is not None}) for s in kevero.SLOTS if s in mine],
                    projektek=[dict(slug=r["slug"], nev=r["nev"], szuro=r["szuro"], azonos=r["nev"] == p["nev"], ketsavos=dual(r)) for r in rows if (cfg.cache / r["slug"] / "linearis.npy").is_file()])

    def attach(p, folder, item):
        try:
            with lepes.watch(p["slug"]):
                slot = retegforras.attach(str(folder), item)
        except retegforras.LayerError as e:
            raise HTTPException(422, str(e))
        return dict(hely=slot, **layer_list(p, folder))

    @app.get("/api/projekt/{slug}/retegek")
    def retegek_lista(slug: str):
        """A keverőben használható rétegek, és a projektek, amelyekből még hozható."""
        return layer_list(*layer_folder(slug))

    @app.post("/api/projekt/{slug}/retegek", dependencies=[Depends(ours)])
    def reteg_projektbol(slug: str, e: Layer):
        p, folder = layer_folder(slug)
        other, _ = layer_folder(e.projekt)
        if other["id"] == p["id"]:
            raise HTTPException(422, "Ez ugyanaz a projekt")
        if e.fajta in ("ha", "o3") and not dual(other):
            raise HTTPException(422, "Ez a projekt nem kétsávos szűrővel készült")
        item = dict(nev=" ".join(filter(None, (other["nev"], other["szuro"]))), forras="projekt", projekt=other["slug"], mappa=other["slug"], fajta=e.fajta)
        if p["wcs_kep"] and other["wcs_kep"]:
            item |= dict(wcs=json.loads(p["wcs_kep"]), wcs2=json.loads(other["wcs_kep"]))
        if e.fajta == "kep" and other["szerk"]:
            item["szerk"] = json.loads(other["szerk"])
        return attach(p, folder, item)

    @app.post("/api/projekt/{slug}/retegek/fajl", dependencies=[Depends(ours)])
    async def reteg_fajlbol(slug: str, request: Request, nev: str = Query(min_length=1, max_length=200)):
        """Képfájl a kérés törzsében."""
        p, folder = await run_in_threadpool(layer_folder, slug)
        name = os.path.basename(nev.replace("\\", "/"))
        ext = os.path.splitext(name)[1].lower()
        if ext not in (".tif", ".tiff", ".png", ".jpg", ".jpeg", ".fit", ".fits", ".fts"):
            raise HTTPException(422, "TIFF, FITS, PNG vagy JPG kép adható hozzá")
        (folder / kevero.FOLDER).mkdir(exist_ok=True)
        tmp, size = folder / kevero.FOLDER / f"feltoltes-{uuid.uuid4().hex}{ext}", 0
        try:
            with open(tmp, "wb") as f:
                async for part in request.stream():
                    size += len(part)
                    if size > UPLOAD:
                        raise HTTPException(413, "Ez a fájl túl nagy")
                    f.write(part)
            return await run_in_threadpool(attach, p, folder, dict(nev=name, forras="fajl", fajl=str(tmp)))
        finally:
            tmp.unlink(missing_ok=True)

    @app.patch("/api/projekt/{slug}/retegek/{hely}", dependencies=[Depends(ours)])
    def reteg_modositas(slug: str, hely: Literal["1", "2", "3"], e: LayerEdit):
        """levon: le kell-e vonni a galaxis rendes fényét a hidrogén- vagy oxigénrétegből; null: a program dönt."""
        p, folder = layer_folder(slug)
        retegforras.change(str(folder), hely, levon=e.levon)
        return layer_list(p, folder)

    @app.delete("/api/projekt/{slug}/retegek/{hely}", dependencies=[Depends(ours)])
    def reteg_torlese(slug: str, hely: Literal["1", "2", "3"]):
        p, folder = layer_folder(slug)
        retegforras.detach(str(folder), hely)
        return layer_list(p, folder)

    @app.get("/api/projekt/{slug}/reteg/{hely}")
    def reteg_kepe(slug: str, hely: Literal["l", "ha", "o3", "s2", "1", "2", "3"], w: int = Query(ge=8, le=8000), h: int = Query(ge=8, le=8000)):
        """Egy réteg 8 biten, az előnézet méretében. Ha még nincs kész, most készül el; közben a /lepes mutatja, hol tart."""
        p, folder = layer_folder(slug)
        retegforras.items(str(folder), dual(p))
        with lepes.watch(slug):
            m = kevero.Maps(str(folder), (w, h)).get(hely)
        if m is None:
            raise HTTPException(422, (kevero.read_list(str(folder)).get(hely) or {}).get("hiba") or "Nincs ilyen réteg")
        return Response(((np.asarray(m, np.uint32) + 128) // 257).astype(np.uint8).tobytes(), media_type="application/octet-stream",
                        headers={"X-Csatorna": str(1 if m.ndim == 2 else 3), "Cache-Control": "no-store"})

    @app.get("/api/celpontok")
    def celpontok():
        """Ajánlható célpontok az esti tervezőhöz."""
        return objektumok.targets(objektumok.ALIAS)

    @app.get("/api/projekt/{slug}/lepes")
    def most_ezt_szamolja(slug: str):
        """Hol tart a szerkesztő számolása; üres, ha épp nem számol semmit."""
        return lepes.now(slug)

    @app.get("/api/projekt/{slug}/stilusok")
    def stilusok_lista(slug: str, paletta: int = Query(0, ge=0, le=4), halo: int = Query(0, ge=0, le=1), kepek: bool = True):
        """Választható kiindulások bélyegképpel a saját fotóról: a célpont fajtájához való sablonok, a stílusok és a mentett változatok."""
        p = project(slug)
        own = [(v["id"], v["nev"], json.loads(v["beallitas"])) for v in con().execute("SELECT * FROM valtozatok WHERE projekt=? ORDER BY ido", (p["id"],))]
        try:
            return stilusok.items(cfg.cache / p["slug"], p["szuro"], paletta, halo, own, kepek, sablonok.theme(p))
        except FileNotFoundError:
            raise HTTPException(404, "Ehhez a projekthez még nincs szerkeszthető kép")

    @app.put("/api/projekt/{slug}/szerkeszto", dependencies=[Depends(ours)])
    def szerkeszto_mentes(slug: str, look: Look):
        p, c, folder = project(slug), con(), cfg.cache / slug
        check(look)
        try:
            code, meta = szerkeszto.load_linear(str(folder))
        except FileNotFoundError:
            raise HTTPException(404, "Ehhez a projekthez még nincs szerkeszthető kép")
        edit = look.model_dump()
        with saving:
            c.execute("UPDATE projektek SET szerk=? WHERE id=?", (None if szerkeszto.is_default(edit) else json.dumps(edit), p["id"]))
            with lepes.watch(slug):
                preview.write_edited(str(folder), code, meta, edit)
            c.execute("UPDATE projektek SET frissitve=? WHERE id=?", (max(time.time(), int(p["frissitve"] or 0) + 1), p["id"]))
        return dict(ok=True)

    @app.post("/api/projekt/{slug}/valtozat", dependencies=[Depends(ours)])
    def valtozat_mentes(slug: str, v: Variant):
        p, c, name = project(slug), con(), v.nev.strip()
        if not name:
            raise HTTPException(422, "Adj nevet a változatnak")
        c.execute("BEGIN IMMEDIATE")
        c.execute("DELETE FROM valtozatok WHERE projekt=? AND nev=?", (p["id"], name))  # azonos névvel felülírás
        c.execute("INSERT INTO valtozatok(projekt, nev, beallitas, ido) VALUES(?,?,?,?)", (p["id"], name, json.dumps(v.beallitas.model_dump()), time.time()))
        c.execute("COMMIT")
        return dict(ok=True)

    @app.delete("/api/valtozat/{vid}", dependencies=[Depends(ours)])
    def valtozat_torles(vid: int):
        if not con().execute("DELETE FROM valtozatok WHERE id=?", (vid,)).rowcount:
            raise HTTPException(404, "Nincs ilyen változat")
        return dict(ok=True)

    @app.patch("/api/projekt/{slug}", dependencies=[Depends(ours)])
    def modosit(slug: str, e: ProjectEdit):
        p, c = project(slug), con()
        if e.cel is not None:
            c.execute("UPDATE projektek SET cel=? WHERE id=?", (e.cel, p["id"]))
        new = {k: v for k, v in dict(drizzle=e.drizzle, szigma=e.szigma, sulyozas=e.sulyozas, ustokos=e.ustokos, mintazat=e.mintazat, szinpont=e.szinpont, alapos=e.alapos, legjobb=e.legjobb).items() if v is not None and v != p[k]}
        if new.get("drizzle") == 2 and stack_memory(p["meret"], 2, p["kesz_drizzle"]) > cfg.memory:
            raise HTTPException(409, "Ekkora képhez a drizzle nem fér el a gép memóriájában.")
        if new and not p["csak_stack"]:
            c.execute("BEGIN IMMEDIATE")
            for k, v in new.items():
                c.execute(f"UPDATE projektek SET {k}=? WHERE id=?", (v, p["id"]))
            c.execute("UPDATE projektek SET gen=gen+1, hiba=NULL WHERE id=?", (p["id"],))
            c.execute("DELETE FROM ertekek WHERE kulcs IN (SELECT 'probal:' || id FROM adagok WHERE projekt=?)", (p["id"],))
            c.execute("UPDATE adagok SET allapot='var', minta=NULL WHERE projekt=?", (p["id"],))
            db.log(c, f"{p['nev']}: új beállítások, teljes újraszámolás", p["id"])
            c.execute("COMMIT")
        return dict(ok=True, ujraszamol=bool(new))

    @app.post("/api/kep/{fid}", dependencies=[Depends(ours)])
    def kep(fid: int, e: FrameEdit):
        c = con()
        f = c.execute("SELECT * FROM kepek WHERE id=?", (fid,)).fetchone()
        if not f:
            raise HTTPException(404, "Nincs ilyen kép")
        if e.kezi > 0 and (f["allapot"] == "hibas" or (f["sik"] and not f["h"])):
            raise HTTPException(409, "Ezt a képet nem lehet illeszteni, ezért nem vehető vissza.")
        if e.kezi != f["kezi"]:
            c.execute("BEGIN IMMEDIATE")
            c.execute("UPDATE kepek SET kezi=? WHERE id=?", (e.kezi, fid))
            if f["adag"]:
                c.execute("UPDATE adagok SET allapot='var' WHERE id=?", (f["adag"],))
            c.execute("COMMIT")
        return dict(ok=True)

    @app.post("/api/sor/{slug}/elore", dependencies=[Depends(ours)])
    def elore(slug: str):
        p, c = project(slug), con()
        c.execute("UPDATE projektek SET sor=(SELECT MIN(sor) FROM projektek)-1 WHERE id=?", (p["id"],))
        return dict(ok=True)

    @app.post("/api/szunet", dependencies=[Depends(ours)])
    def szunet(e: Pause):
        c = con()
        db.put(c, "szunet", e.be)
        db.log(c, "Szünet bekapcsolva" if e.be else "Szünet vége, folytatódik a munka")
        return dict(ok=True)

    @app.get("/kep/{slug}/{name}")
    def kepfajl(slug: str, name: Literal["kep.jpg", "nyers.jpg", "kicsi.jpg", "epul.webm"]):
        p = project(slug)
        f = cfg.cache / p["slug"] / name
        if not f.is_file():
            raise HTTPException(404, "Még nincs kép")
        return FileResponse(f, headers={"Cache-Control": "private, max-age=31536000, immutable"})

    @app.get("/letoltes/{slug}/ustokos.fit")
    def ustokos_fit(slug: str):
        p = project(slug)
        f = cfg.data / p["slug"] / "ustokos.fit"
        if not p["ustokos"] or not f.is_file():
            raise HTTPException(404, "Ehhez a projekthez nincs üstökösre igazított stack")
        return FileResponse(f, filename=f"{p['slug']}-ustokos.fit", media_type="application/fits")

    @app.get("/letoltes/{slug}/{sav}.fit")
    def savok(slug: str, sav: Literal["ha", "oiii"]):
        """A kétsávos szűrő két csatornája külön, fekete-fehér FITS-ben, az égi koordinátákkal."""
        p = project(slug)
        src = cfg.data / p["slug"] / "mester.fit"
        if not dual(p) or not src.is_file():
            raise HTTPException(404, "Ehhez a projekthez nincs ilyen sáv")
        out = cfg.cache / p["slug"] / f"{sav}.fit"
        if not out.is_file() or out.stat().st_mtime < src.stat().st_mtime:
            head, img = fitsio.read(src)
            keep = [(k, v) for k, v in head.items() if k not in ("SIMPLE", "BITPIX", "FILTER") and not k.startswith("NAXIS")]
            fitsio.write(str(out), img[0] if sav == "ha" else 0.6 * img[1] + 0.4 * img[2], [("FILTER", "Ha" if sav == "ha" else "OIII"), *keep])
        return FileResponse(out, filename=f"{p['slug']}-{sav}.fit", media_type="application/fits")

    @app.get("/letoltes/{slug}/kisbolygo-{n}.mp4")
    def kisbolygo_film(slug: str, n: int, felirat: Annotated[str, Query(max_length=80)] = "", nyelv: Literal["hu", "en", "de", "fr", "es"] = "hu", perc: Annotated[int, Query(ge=-900, le=900)] = 0):
        """Videó egy megtalált kisbolygóról. felirat: a címe; perc: a helyi idő eltérése a világidőtől, ezt a böngésző tudja."""
        p = project(slug)
        folder, found = cfg.cache / p["slug"], (kisbolygo.load(str(cfg.cache / p["slug"])) or {}).get("talalt", [])
        q = found[n] if 0 <= n < len(found) else {}
        src = folder / q["film"]["fajl"] if q.get("film") else None
        if not src or not src.is_file():
            raise HTTPException(404, "Ehhez még nincs videó")
        name = kisbolygo.title(q) if q["ismert"] else "mozgo-egitest"
        out = cfg.cache / "_film"
        with filming:  # a felirat és a nyelv a megnyitáskor derül ki, ezért itt készül el, és egy ideig megmarad
            path = out / (hashlib.sha1(json.dumps([str(src), src.stat().st_mtime_ns, felirat, nyelv, perc, mozgokep.VERSION]).encode()).hexdigest() + ".mp4")
            if not path.is_file():
                out.mkdir(parents=True, exist_ok=True)
                for f in sorted(out.glob("*.mp4"), key=lambda f: f.stat().st_mtime)[:-11]:
                    fajlok.remove(f)
                tmp = out / "keszul.tmp.mp4"
                mozgokep.film(str(src), str(tmp), felirat or name, nyelv, perc)
                fajlok.replace(tmp, path)
        return FileResponse(path, filename=f"{p['slug']}-{ingest.slugify(name, ingest.NO_FILTER)}.mp4", media_type="video/mp4")

    def check(look):
        if look.feher <= look.fekete:
            raise HTTPException(422, "A fehérpontnak a feketepont fölött kell lennie")
        if look.vjobb - look.vbal < .049 or look.valul - look.vfel < .049:
            raise HTTPException(422, "A vágókeret túl kicsi")

    @app.get("/letoltes/{slug}/kesz.png")
    @app.get("/letoltes/{slug}/kesz.jpg")
    def kesz_kep(slug: str, look: Annotated[Look, Query()], request: Request):
        """A kész kép teljes méretben, vágva, a megadott, vagy ha nincs megadva, a mentett beállításokkal."""
        p, ext = project(slug), request.url.path[-3:]
        check(look)
        folder = cfg.cache / p["slug"]
        saved = {**szerkeszto.DEFAULT, **json.loads(p["szerk"] or "{}")}
        edit = {**szerkeszto.DEFAULT, **look.model_dump()} if request.query_params else saved
        ready, name = folder / "teljes.png", f"{p['slug']}.{ext}"
        media = "image/png" if ext == "png" else "image/jpeg"
        if edit == saved and ext == "png" and ready.is_file():
            return FileResponse(ready, filename=name, media_type=media)
        out = cfg.cache / "_kesz"
        with saving, lepes.watch(slug):
            try:
                key = json.dumps([p["slug"], (folder / "linearis.npy").stat().st_mtime_ns, edit, *kevero.stamp(str(folder), edit)], sort_keys=True)
                if not (out / "kulcs").is_file() or (out / "kulcs").read_text() != key:
                    shutil.rmtree(out, ignore_errors=True)
                    out.mkdir(parents=True)
                    if edit == saved and ready.is_file():
                        full = cv2.cvtColor(cv2.imread(str(ready)), cv2.COLOR_BGR2RGB)
                    else:
                        full = vagas.cut(szerkeszto.render(*szerkeszto.load_linear(str(folder)), edit), edit)
                    lepes.tell("Kép mentése")
                    for e, q in (("png", 0), ("jpg", 95)):
                        preview.save(str(out / f"kesz.{e}"), full, q)
                    (out / "kulcs").write_text(key)
            except FileNotFoundError:
                raise HTTPException(404, "Ehhez a projekthez még nincs szerkeszthető kép")
            data = (out / f"kesz.{ext}").read_bytes()
        return Response(data, media_type=media, headers={"Content-Disposition": f'attachment; filename="{name}"'})

    @app.get("/letoltes/{slug}/nagyitott.png")
    def nagyitott_kep(slug: str, look: Annotated[Look, Query()], request: Request):
        """Neurális hálóval kétszeresre nagyított és élesített kész kép. Első alkalommal több perc."""
        p = project(slug)
        check(look)
        if not halok.available("nagyit"):
            raise HTTPException(404, "A nagyító háló nincs telepítve")
        folder, out = cfg.cache / p["slug"], cfg.cache / "_nagy"
        edit = {**szerkeszto.DEFAULT, **(look.model_dump() if request.query_params else json.loads(p["szerk"] or "{}"))}
        with saving, lepes.watch(slug):
            try:
                key = json.dumps([tarolo.PROGRAM, tarolo.ident(str(folder)), edit, *kevero.stamp(str(folder), edit)], sort_keys=True)
                if not (out / "kulcs").is_file() or (out / "kulcs").read_text() != key:
                    code, meta = szerkeszto.load_linear(str(folder))
                    shutil.rmtree(out, ignore_errors=True)
                    out.mkdir(parents=True)
                    full = szerkeszto.enlarge(code, meta, edit)
                    lepes.tell("Kép mentése")
                    preview.save(str(out / "nagy.png"), full, 0)
                    (out / "kulcs").write_text(key)
            except FileNotFoundError:
                raise HTTPException(404, "Ehhez a projekthez még nincs szerkeszthető kép")
            f = open(out / "nagy.png", "rb")  # megnyitva akkor is végig letölthető, ha közben új készül
        return StreamingResponse(iter(lambda: f.read(1 << 20), b""), background=BackgroundTask(f.close), media_type="image/png",
                                 headers={"Content-Length": str(os.fstat(f.fileno()).st_size), "Content-Disposition": f'attachment; filename="{p["slug"]}-nagyitott.png"'})

    @app.get("/letoltes/{slug}/{reteg}")
    def retegek_letoltese(slug: str, reteg: Literal["retegek.psd", "csillagok.tif", "csillagtalan.tif", "kesz.tif"], look: Annotated[Look, Query()], request: Request):
        """A kész kép rétegei a megadott, vagy ha nincs megadva, a mentett beállításokkal. Egyszerre egy projekté marad meg a lemezen."""
        p = project(slug)
        try:
            code, meta = szerkeszto.load_linear(str(cfg.cache / p["slug"]))
        except FileNotFoundError:
            raise HTTPException(404, "Ehhez a projekthez még nincs szerkeszthető kép")
        check(look)
        edit = look.model_dump() if request.query_params else json.loads(p["szerk"] or "{}")
        out = cfg.cache / "_retegek"
        folder = cfg.cache / p["slug"]
        key = json.dumps([p["slug"], (folder / "linearis.npy").stat().st_mtime_ns, edit, *kevero.stamp(str(folder), edit)], sort_keys=True)
        with saving:
            if not (out / "kulcs").is_file() or (out / "kulcs").read_text() != key:
                shutil.rmtree(out, ignore_errors=True)
                out.mkdir(parents=True)
                with lepes.watch(slug):
                    final, plain, stars, more = szerkeszto.layers(code, meta, edit)
                names = kevero.read_list(str(folder))
                retegfajl.write_tiff(str(out / "kesz.tif"), final)
                retegfajl.write_tiff(str(out / "csillagtalan.tif"), plain)
                retegfajl.write_tiff(str(out / "csillagok.tif"), stars)
                retegfajl.write_psd(str(out / "retegek.psd"), final, [("Objektum" + (" (neurális hálóval)" if szerkeszto.neural(edit) else ""), b"norm", plain), ("Csillagok" + (" (újrarajzolva)" if szerkeszto.redrawn(edit) else ""), b"scrn", stars),
                                                                          *((names.get(s, {}).get("nev") or s, (b"scrn", b"lddg", b"lite")[int(edit.get("kmod", 0))], m) for s, m in more)])
                (out / "kulcs").write_text(key)
            f = open(out / reteg, "rb")  # megnyitva akkor is végig letölthető, ha közben új készül
        size = os.fstat(f.fileno()).st_size
        return StreamingResponse(iter(lambda: f.read(1 << 20), b""), background=BackgroundTask(f.close),
                                 media_type="image/tiff" if reteg.endswith("tif") else "image/vnd.adobe.photoshop",
                                 headers={"Content-Length": str(size), "Content-Disposition": f'attachment; filename="{p["slug"]}-{reteg}"'})

    @app.get("/letoltes/{slug}.{ext}")
    def letoltes(slug: str, ext: Literal["fit", "png"]):
        p = project(slug)
        if ext == "png":
            f = cfg.cache / p["slug"] / "teljes.png"
        elif p["csak_stack"] and p["kulso"]:
            f = cfg.raw / json.loads(p["kulso"])["ut"]
        else:
            f = cfg.data / p["slug"] / "mester.fit"
        if not f.is_file():
            raise HTTPException(404, "Még nincs kész mesterkép")
        kind = {".tif": ("tif", "image/tiff"), ".tiff": ("tif", "image/tiff")}.get(f.suffix.lower()) if ext == "fit" else None  # kész stack TIFF-ben
        if kind:
            return FileResponse(f, filename=f"{p['slug']}.{kind[0]}", media_type=kind[1])
        return FileResponse(f, filename=f"{p['slug']}.{ext}", media_type="image/png" if ext == "png" else "application/fits")

    @app.get("/nyelv/{lang}.json")
    def nyelv(lang: Literal["en", "de", "fr", "es"]):
        return FileResponse(HERE / "nyelv" / f"{lang}.json", headers={"Cache-Control": "no-cache"})

    @app.get("/licenc/{name}.txt")
    def licenc(name: Literal["licenc", "jogok", "masok"]):
        """A program licence, a kiegészítései és a felhasznált könyvtárak listája."""
        return FileResponse(HERE.parent / "licencek" / f"{name}.txt", media_type="text/plain; charset=utf-8", headers={"Cache-Control": "no-cache"})

    @app.get("/sugo/{name}")
    def sugo(name: str):
        """A súgó szövege nyelvenként, és a képei."""
        f = HERE / "sugo" / name
        if not re.fullmatch(r"[a-z]+\.(md|jpg)", name) or not f.is_file():
            raise HTTPException(404, "Nincs ilyen oldal")
        return FileResponse(f, media_type="text/markdown; charset=utf-8" if name.endswith("md") else "image/jpeg", headers={"Cache-Control": "no-cache"})

    @app.get("/{name}")
    @app.get("/")
    def oldal(name: str = "index.html"):
        if name not in PAGES:
            return JSONResponse({"detail": "Nincs ilyen oldal"}, 404)
        if name == "index.html" and cfg.desktop:  # az asztali program a gép nyelvén indul, a szerver oldala magyarul
            return HTMLResponse((HERE / name).read_text(encoding="utf-8").replace('<html lang="hu">', '<html lang="hu" data-asztali>', 1), headers={"Cache-Control": "no-cache"})
        return FileResponse(HERE / name, headers={"Cache-Control": "no-cache"})

    return app


def thrifty():
    """Linuxon a nagy tömbök helye felszabadításkor azonnal menjen vissza a rendszernek. Enélkül a szerkesztő után több gigabájt
    maradna lefoglalva, és a feldolgozónak nem jutna elég."""
    try:
        ctypes.CDLL(None).mallopt(-3, 1 << 20)  # M_MMAP_THRESHOLD
    except (AttributeError, OSError, TypeError):  # más rendszeren nincs ilyen, és nem is kell
        pass


def main():
    thrifty()
    cfg = config.load()
    # leálláskor a futó kérésekre legfeljebb 10 másodpercet vár: egy félbehagyott képszámolásért nem érdemes percekig állni,
    # a mentett fájlok pedig mindig egyben cserélődnek
    uvicorn.run(create(cfg), host=cfg.host, port=cfg.port, log_level="warning", timeout_graceful_shutdown=10)
    os._exit(0)


if __name__ == "__main__":
    main()
