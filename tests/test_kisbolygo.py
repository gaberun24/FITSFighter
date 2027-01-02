"""Kisbolygókereső: megtalál-e egy olyan halvány mozgó pontot, ami egyetlen kötegen sem látszik, és nem jelez-e tévesen."""
import json
from datetime import datetime, timedelta

import cv2
import numpy as np
import pytest
from fastapi.testclient import TestClient

from fitsfighter import db, kisbolygo as kb, platesolve, web, worker
from test_server import H1, drain, env, rows  # noqa: F401
import synth

WCS = dict(crval=[180., 40.], crpix=[200., 250.], cd=[[-6.6e-4, 0], [0, 6.6e-4]])
SIZE, N = (480, 560), 30  # szélesség, magasság; kötegek


def light(x, y, f, shape, fwhm=1.7):
    yy, xx = np.mgrid[0:shape[0], 0:shape[1]]
    s = fwhm / 2.3548
    return f / (2 * np.pi * s * s) * np.exp(-((xx - x) ** 2 + (yy - y) ** 2) / (2 * s * s))


def field(movers=(), seed=5, flash=None, rough=None, parts=False):
    """Kötegek közvetlenül a kicsinyített rácson, 3 óra alatt. movers: [(x, y középen, vx, vy képpont/óra, fény)]."""
    g = kb.Grid(WCS, platesolve.shift(WCS, 10, 20), SIZE, 1, 3.2)
    shape, r, t = (g.size[1], g.size[0]), np.random.default_rng(seed), np.linspace(0, 3, N)
    q = np.random.default_rng(1)
    still = sum(light(x, y, f, shape) for x, y, f in zip(q.uniform(0, shape[1], 60), q.uniform(0, shape[0], 60), 10 ** q.uniform(1.5, 3.6, 60)))
    lots = []
    for i, u in enumerate(t - t.mean()):
        img = still + r.normal(0, 1, shape)
        for x, y, vx, vy, f in movers:
            img = img + light(x + vx * u, y + vy * u, f, shape)
        if flash and i == flash[2]:
            img = img + light(*flash[:2], 400, shape)
        if rough:  # fényes köd helye, ahol a kötegek sokkal jobban szórnak
            img[rough] += cv2.GaussianBlur(r.normal(0, 1, shape), (0, 0), 1.0)[rough] * 12
        weight = np.ones(shape, np.float32)
        if parts:  # mozaik: a bal fele az éjszaka egyik harmadában, a jobb a többiben van rajta
            weight[:, shape[1] // 2:] = i % 3 == 0
            weight[:, :shape[1] // 2] = i % 3 != 0
        lots.append(((img * weight).astype(np.float32), weight))
    return kb.Field(g, lots, 480000 + t)


def test_halvany_mozgo_pont():
    f = field([(120, 140, 5.3, -3.1, 7.)], flash=(60, 200, 7))
    single = cv2.filter2D(f.S[3] * 0 + 1, -1, f.psf)  # egy kötegen a jele a zajjal egyforma nagyságú
    assert single.shape == f.still.shape and 7 * np.sqrt((f.psf ** 2).sum()) < 3.5
    got = f.find(threads=2)
    assert len(got) == 1
    q = got[0]
    assert np.hypot(q["x"] - 120, q["y"] - 140) < 1.5 and np.hypot(q["vx"] - 5.3, q["vy"] + 3.1) < .5
    assert q["jel"] > 8 and .7 < q["feny"] / 7 < 1.3 and q["kep"].startswith("data:image/jpeg")


def test_ures_egen_nem_jelez():
    assert all(field(seed=s, flash=(100, 100, 11)).find(threads=2) == [] for s in (11, 12))


def test_a_nyugtalan_reszen_sem_jelez():
    f = field([(60, 220, 5.3, -3.1, 9.)], seed=21, rough=np.s_[60:160, 100:200])
    assert [round(q["x"] / 10) for q in f.find(threads=2)] == [6]


def test_mozaik():
    f = field([(60, 140, 3, -4, 12.)], parts=True)
    got = f.find(threads=2)
    assert len(got) == 1 and np.hypot(got[0]["x"] - 60, got[0]["y"] - 140) < 2 and got[0]["db"] <= 20 and f.share > .8


def test_fenyes_egitestbol_csak_egy_lesz():
    got = field([(120, 140, -6, 2, 120.)]).find(threads=2)
    assert len(got) == 1 and .8 < got[0]["feny"] / 120 < 1.2


def listed(f, x, y, vx, vy, mag=17.0, name="Proba", no=99):
    """Egy ismert égitest úgy, ahogy a SkyBoT megadja."""
    (ra, ra1), (dec, dec1) = (np.ravel(q) for q in platesolve.to_sky(f.grid.wcs, np.array([x, x + vx]), np.array([y, y + vy])))
    return dict(szam=no, nev=name, fajta="MB>Inner", mag=mag, hiba=.01, ra=float(ra), dec=float(dec), vra=float((ra1 - ra) * 3600 * np.cos(np.radians(dec))), vdec=float((dec1 - dec) * 3600), tav=1.5)


def test_nevek():
    f = field([(120, 140, 5.3, -3.1, 9.), (170, 70, -4, -4, 3.5)])
    got = f.find(threads=2)
    assert len(got) == 1  # a halványabbat magától nem jelzi, csak ha ismert égitest jár ott
    have = [listed(f, 121, 139, 5.2, -3.0), listed(f, 170, 70, -4, -4, 18, "Halvany", 7), listed(f, 180, 220, 3, 5, 20, "Nagyon halvany", 8), listed(f, 900, 900, 3, 5, 12, "Kint jart", 9)]
    got, rest = kb.name(f, got, have)
    assert {kb.title(q) for q in got if q.get("ismert")} == {"99 Proba", "7 Halvany"} and rest == 1
    # ugyanott, de másfelé mozog: nem ő az
    f = field([(120, 140, 5.3, -3.1, 9.)])
    got, _ = kb.name(f, f.find(threads=2), [listed(f, 120, 140, -5.3, 3.1)])
    assert len(got) == 1 and "ismert" not in got[0]


def test_eredmeny_es_osszevonas():
    f = field([(120, 140, 5.3, -3.1, 9.)])
    q = kb.result(f, f.find(threads=2)[0], "2025-04-03", 20.0)
    ra, dec = platesolve.to_sky(f.grid.wcs, 120, 140)
    assert np.hypot((q["ut"][1][0] - ra) * np.cos(np.radians(40)), q["ut"][1][1] - dec) * 3600 < 8 and abs(q["mag"] - (20 - 2.5 * np.log10(9))) < .4
    assert abs(q["sebesseg"] - np.hypot(5.3, 3.1) * f.grid.arcsec) < 3
    v = [(b - a) / 3 for a, b in zip(q["ut"][0], q["ut"][2])]  # ugyanaz az égitest négy órával később
    later = dict(q, ido=[t + 4 for t in q["ido"]], ut=[[a + v[0] * 4, b + v[1] * 4] for a, b in q["ut"]], jel=40.0, ismert=dict(szam=None, nev="2000 QJ195", fajta="MB", mag=17, tav=1))
    other = dict(q, nap="2025-04-04")
    got = kb.merge([later, other, q])
    assert len(got) == 2 and got[0]["jel"] == 40 and got[0]["ut"][0] == q["ut"][0] and got[0]["ut"][2] == later["ut"][2] and kb.title(got[0]) == "2000 QJ195"


def test_ablakok():
    row = lambda h, **k: dict(dict(ido=(datetime(2025, 4, 3, 18) + timedelta(hours=h)).isoformat(), exp=10., fwhm=3.2, ejszaka="2025-04-03", eszkoz="a", szel=1080, mag=1920), **k)
    assert kb.windows([row(i / 120) for i in range(40)], 2.37) == []  # 20 perc kevés
    one = kb.windows([row(i / 60) for i in range(150)], 2.37)
    assert len(one) == 1 and 25 <= len(one[0]) <= 35 and sum(len(q) for q in one[0]) == 150
    assert len(kb.windows([row(i / 60) for i in range(330)], 2.37)) == 2
    assert kb.windows([row(i / 60, ejszaka=str(i % 30)) for i in range(150)], 2.37) == []  # az éjszakák nem keverednek


SKYBOT = """# Flag: 1
# Num | Name | RA(h) | DE(deg) | Class | Mv | Err(arcsec) | d(arcsec) | dRA(arcsec/h) | dDEC(arcsec/h) | Dg(ua) | Dh(ua)
 99 | Proba | 09 33 0.7520 | -01 57 54.299 | MB>Hilda | 15.7 | 0.006 | 1819.738 | -22.2904 | 9.394 | 3.54 | 4.52
 - | 2099 AB1 | 09 33 0.7520 | +21 57 54.299 | NEA>Apollo | 19.1 | 1.2 | 18.7 | 5 | -3 | 0.1 | 1.1
hibas sor | x
"""


def test_skybot_valasza(monkeypatch):
    a, b = kb.parse(SKYBOT)
    assert a["szam"] == 99 and abs(a["ra"] - 143.2531) < 1e-3 and abs(a["dec"] + 1.96508) < 1e-4 and b["szam"] is None and b["tav"] == .1
    asked = []

    class Reply:
        status, text = 200, SKYBOT

        def __enter__(self):
            return self

        def __exit__(self, *_):
            return False

        def read(self, _):
            return self.text.encode()

    def opened(url, timeout):
        asked.append(url)
        if len(asked) == 1:
            raise TimeoutError
        return Reply()

    monkeypatch.setattr(kb.urllib.request, "urlopen", opened)
    assert len(kb.known(143.25, 21.5, .5, 482000.0, wait=0)) == 2 and len(asked) == 2
    assert "-loc=500" in asked[1] and "47" not in asked[1].split("-loc")[1]  # a Föld közepe megy el, nem az észlelő helye
    Reply.status, Reply.text = 204, ""  # üres ég: csak a második üres válasz után hiszi el
    asked[1:] = []
    assert kb.known(1, 2, .5, 482000.0, wait=0) == [] and len(asked) == 3
    monkeypatch.setattr(kb.urllib.request, "urlopen", lambda *a, **k: (_ for _ in ()).throw(OSError()))
    assert kb.known(1, 2, .5, 482000.0, tries=2, wait=0) is None


@pytest.fixture
def night(env):  # noqa: F811
    """Egy óra képei, köztük egy lassan vándorló pont, ami egy-egy képen nem látszik."""
    stars, folder = synth.sky(), env.raw / "este"
    folder.mkdir(parents=True)
    for i in range(48):
        u = i * 75 / 3600
        xy, flux, color = stars
        now = np.r_[xy, [[300 + 26 * (u - .5), 420 - 12 * (u - .5)]]], np.r_[flux, 420.], np.r_[color, [[1, 1, 1]]]
        cfa, _ = synth.frame(now, rot=np.radians(.05 * i), shift=(i % 5, -(i % 3)), seed=i)
        m, s = divmod(i * 75, 60)
        synth.save(folder / f"Light_M 51_10.0s_IRCUT_{i:03d}.fit", cfa, OBJECT="M 51", EXPTIME=10.0, **{"DATE-OBS": f"2025-04-03T20:{m % 60:02d}:{s:02d}" if m < 60 else f"2025-04-03T21:{m - 60:02d}:{s:02d}"}, RA=202.47, DEC=47.2)
    w = worker.Worker(env)
    drain(w)
    w.con.execute("UPDATE projektek SET wcs=?, wcs_kep=?", (json.dumps(WCS | dict(rms=.3, db=50)), json.dumps(platesolve.shift(WCS, 0, 0) | dict(rms=.3, db=50))))
    return env, w, TestClient(web.create(env), headers=H1)


def test_gombnyomasra_keres(night, monkeypatch):
    cfg, w, c = night
    d = lambda: c.get("/api/projekt/m-51-ircut").json()["kisbolygok"]
    assert d()["lehet"] and not d()["keres"] and "talalt" not in d()
    monkeypatch.setattr(kb, "known", lambda *a, **k: None)  # nincs internet
    before = c.get("/api/allapot").json()["projektek"][0]["kep"]
    assert c.post("/api/projekt/m-51-ircut/kisbolygok").status_code == 200 and d()["keres"]
    drain(w)
    got = d()
    assert not got["keres"] and got["nevek"] is False and len(got["talalt"]) == 1 and not got["regi"] and got["talalt"][0]["cim"] is None
    q = got["talalt"][0]
    assert 20 * 2.376 < q["sebesseg"] * 1 < 36 * 2.376 and c.get("/api/allapot").json()["projektek"][0]["kep"] > before
    # a videó magától elkészül a keresés után
    assert not got["filmez"] and "filmhiba" not in got and q["film"]["lepes"] >= 6
    url = "/letoltes/m-51-ircut/kisbolygo-0.mp4"
    v = c.get(url + "?felirat=99+Pr%C3%B3ba+kisbolyg%C3%B3&nyelv=de&perc=60")
    assert v.status_code == 200 and v.headers["content-type"] == "video/mp4" and v.content[4:8] == b"ftyp" and "m-51-ircut-mozgo-egitest.mp4" in v.headers["content-disposition"]
    made = list((cfg.cache / "_film").glob("*.mp4"))
    assert c.get(url + "?felirat=99+Pr%C3%B3ba+kisbolyg%C3%B3&nyelv=de&perc=60", headers={"Range": "bytes=0-99"}).status_code == 206 and list((cfg.cache / "_film").glob("*.mp4")) == made
    assert c.get(url.replace("-0", "-1")).status_code == 404 and c.get(url + "?nyelv=xx").status_code == 422
    # a nevek később is lekérhetők, új keresés nélkül
    (r0, d0), (r1, d1), t = q["ut"][0], q["ut"][2], q["ido"][2] - q["ido"][0]
    monkeypatch.setattr(kb, "known", lambda *a, **k: [dict(szam=99, nev="Proba", fajta="MB>Inner", mag=17., hiba=.1, ra=q["ut"][1][0], dec=q["ut"][1][1], vra=(r1 - r0) / t * 3600 * np.cos(np.radians(d0)), vdec=(d1 - d0) / t * 3600, tav=1.2)])
    monkeypatch.setattr(worker.Worker, "asteroids", lambda *a: pytest.fail("nem kell újra keresni"))
    c.post("/api/projekt/m-51-ircut/kisbolygok?mit=nevek")
    drain(w)
    assert d()["nevek"] is True and d()["talalt"][0]["cim"] == "99 Proba" and len(d()["talalt"][0]["hely"]) == 3 and d()["talalt"][0]["film"] == q["film"]
    # ha a nyers képek közben eltűntek, az eredmény megmarad, és látszik, miért nincs új videó
    monkeypatch.setattr(worker.Worker, "raw_frames", lambda self, rows: ((r, None) for r in rows))
    assert c.post("/api/projekt/m-51-ircut/kisbolygok?mit=film").status_code == 200 and d()["filmez"] and not d()["keres"]
    drain(w)
    assert "nem érhetők el" in d()["filmhiba"] and d()["talalt"][0]["cim"] == "99 Proba" and not d()["filmez"]


def test_megse_es_hianyzo_kepek(night, monkeypatch):
    cfg, w, c = night
    monkeypatch.setattr(kb, "known", lambda *a, **k: [])
    c.post("/api/projekt/m-51-ircut/kisbolygok")
    real = kb.Field.find
    monkeypatch.setattr(kb.Field, "find", lambda self, tick, *a: (c.delete("/api/projekt/m-51-ircut/kisbolygok"), tick(1, 2), real(self, tick)))
    drain(w)
    assert kb.load(str(cfg.cache / "m-51-ircut")) is None and db.get(w.con, kb.key(1)) is None
    monkeypatch.setattr(kb.Field, "find", real)
    moved = cfg.raw / "este"
    moved.rename(cfg.raw.parent / "elvitt")
    w.next_scan = 1e12  # a mappafigyelő még nem vette észre
    c.post("/api/projekt/m-51-ircut/kisbolygok")
    while w.step():
        pass
    assert "nem érhetők el" in c.get("/api/projekt/m-51-ircut").json()["kisbolygok"]["hiba"] and rows(w, "SELECT hiba FROM projektek") == [(None,)]
