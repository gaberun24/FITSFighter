import json
import os
import re
import shutil
import time

import cv2
import numpy as np
import pytest
from fastapi.testclient import TestClient

import synth
from fitsfighter import db, fitsio, stack, web, worker
from fitsfighter.config import Config

SIZE = (520, 420)
SKY = synth.sky(140, SIZE)
H1 = {"X-FF": "1"}


def shoot(folder, n, start="2025-04-03T20:{:02d}:{:02d}", seed=0, name="M 51", exp=10.0, first=0, minta=None, **kw):
    folder.mkdir(parents=True, exist_ok=True)
    r = np.random.default_rng(seed)
    head = {k: kw.pop(k) for k in list(kw) if k.isupper()}
    for i in range(first, first + n):
        cfa, _ = synth.frame(SKY, SIZE, rot=np.radians(0.3 * i), shift=r.uniform(-5, 5, 2), exp=exp, seed=seed * 1000 + i, **kw)
        if minta is not None:
            cfa = np.clip(cfa + minta + .5, 0, 65535).astype(np.uint16)
        synth.save(folder / f"Light_{name}_{seed}_{i:03d}.fit", cfa, **{"OBJECT": name, "EXPTIME": exp, "RA": 202.47, "DEC": 47.2,
                                                                       "DATE-OBS": start.format(i // 60, i % 60) + f".{seed:03d}", **head})


@pytest.fixture
def env(tmp_path):
    cfg = Config(raw=tmp_path / "nyers", data=tmp_path / "stack", db=tmp_path / "ff.db", cache=tmp_path / "kep", host="", port=0,
                 settle=0, window="", read_mbs=0, batch=12)
    cfg.raw.mkdir()
    return cfg


def drain(w, limit=60):
    w.next_scan = 0
    n = 0
    while w.step():
        n += 1
        assert n < limit
    return n


def rows(w, sql, *a):
    return [tuple(r) for r in w.con.execute(sql, a)]


def master(cfg, slug="m-51-ircut"):
    return fitsio.read(cfg.data / slug / "mester.fit")


def test_teljes_folyamat(env):
    shoot(env.raw / "este1", 14)
    before = {p: p.read_bytes() for p in env.raw.rglob("*.fit")}
    w = worker.Worker(env)
    drain(w)
    assert rows(w, "SELECT nev, kesz_db FROM projektek") == [("M 51", 14)]
    head, img = master(env)
    assert head["STACKCNT"] == 14 and head["LIVETIME"] == 140 and "SITELAT" not in head
    assert img.min() >= 0 and img.max() <= 1
    assert img.shape[0] == 3 and (env.cache / "m-51-ircut" / "kep.jpg").stat().st_size > 1000
    # második este: csak az új képek adagjával dolgozik
    old = rows(w, "SELECT id, fajl FROM adagok")
    shoot(env.raw / "este2", 6, start="2025-04-04T21:{:02d}:{:02d}", seed=1)
    assert drain(w) == 3  # összeadás, mérések, és a kép pontosítása a mérésekkel
    assert rows(w, "SELECT id, fajl FROM adagok")[:len(old)] == old
    assert master(env)[0]["STACKCNT"] == 20
    # a nyers képekhez nem nyúl
    assert all(p.read_bytes() == b for p, b in before.items())


def test_nevtelen_ismetlodo_es_hibas(env):
    shoot(env.raw / "a", 5, name="Unknown", seed=2)
    shoot(env.raw / "b", 6)
    shutil.copytree(env.raw / "b", env.raw / "masolat")
    f = next((env.raw / "b").iterdir())
    (env.raw / "0rossz.fit").write_bytes(f.read_bytes()[:7000])
    (env.raw / "szemet.fit").write_bytes(b"nem fits")
    shoot(env.raw / "lp", 3, seed=3, FILTER="LP")
    w = worker.Worker(env)
    drain(w)
    assert sorted(rows(w, "SELECT nev, szuro FROM projektek")) == [("M 51", "IRCUT"), ("M 51", "LP")]
    assert rows(w, "SELECT COUNT(*) FROM kepek WHERE projekt=(SELECT id FROM projektek WHERE szuro='IRCUT') AND allapot='jo'") == [(11,)]
    assert len(rows(w, "SELECT 1 FROM kihagyott WHERE ok='ismétlődő kép'")) == 6
    assert len(rows(w, "SELECT 1 FROM kihagyott WHERE ok LIKE 'hibás fájl%'")) == 2


def test_masolas_kozben_var(env):
    env.settle = 100
    shoot(env.raw / "a", 3)
    w = worker.Worker(env)
    assert w.scanner.scan(w.con, 1000) == 0 and w.scanner.waiting == 3
    shoot(env.raw / "a", 2, first=3)
    assert w.scanner.scan(w.con, 1099) == 0
    assert w.scanner.scan(w.con, 1150) == 0
    assert w.scanner.scan(w.con, 1200) == 5


def test_felho_kizarasa_es_kezi_dontes(env):
    shoot(env.raw / "a", 10)
    shoot(env.raw / "a", 2, first=10, trans=0.12)
    w = worker.Worker(env)
    drain(w)
    assert rows(w, "SELECT COUNT(*) FROM kepek WHERE allapot='kizart'") == [(2,)]
    ref = master(env)[1]
    api = TestClient(web.create(env))
    fid = rows(w, "SELECT id FROM kepek WHERE allapot='jo' ORDER BY ido LIMIT 1")[0][0]
    assert api.post(f"/api/kep/{fid}", json={"kezi": -1}).status_code == 403
    assert api.post(f"/api/kep/{fid}", json={"kezi": -1}, headers=H1).json()["ok"]
    drain(w)
    assert master(env)[0]["STACKCNT"] == 9
    api.post(f"/api/kep/{fid}", json={"kezi": 0}, headers=H1)
    drain(w)
    back = master(env)
    assert back[0]["STACKCNT"] == 10 and np.abs(back[1] - ref).max() < 1e-4


def test_leallitas_utan_ugyanaz(env, monkeypatch):
    shoot(env.raw / "a", 20)
    w = worker.Worker(env)
    real, calls = stack.stack_batch, []

    def broken(*a, **k):
        calls.append(1)
        if len(calls) == 2:
            raise stack.Stopped
        return real(*a, **k)
    monkeypatch.setattr(stack, "stack_batch", broken)
    drain(w)
    junk = env.data / "m-51-ircut" / "adag-99-123.bin"
    junk.write_bytes(b"x")
    w2 = worker.Worker(env)
    w2.cleanup()
    assert not junk.exists()
    drain(w2)
    a = master(env)
    other = Config(**{**env.__dict__, "data": env.data.parent / "s2", "db": env.data.parent / "b.db", "cache": env.data.parent / "k2"})
    drain(worker.Worker(other))
    b = master(other)
    assert a[0]["STACKCNT"] == b[0]["STACKCNT"] == 20 and np.abs(a[1] - b[1]).max() < 1e-4


def test_drizzle_ujraszamolas(env):
    shoot(env.raw / "a", 16)
    w = worker.Worker(env)
    drain(w)
    api = TestClient(web.create(env))
    small = master(env)[1].shape
    assert api.patch("/api/projekt/m-51-ircut", json={"drizzle": 2}, headers=H1).json()["ujraszamol"]
    w.step()  # félkész újraszámolásnál még a régi kép él
    assert master(env)[1].shape == small
    drain(w)
    assert master(env)[1].shape == (3, small[1] * 2, small[2] * 2)
    p = api.get("/api/allapot").json()["projektek"][0]
    assert p["allapot"] == "kesz" and p["stackben"] == 16 and p["drizzle"] == 2 and not p["ujraszamol"]


def test_nas_kieses_es_munkaido(env):
    shoot(env.raw / "a", 4)
    w = worker.Worker(env)
    drain(w)
    env.raw.rename(env.raw.parent / "elment")
    drain(w)
    api = TestClient(web.create(env))
    s = api.get("/api/allapot").json()
    assert s["nas_hiba"] and s["projektek"][0]["db"] == 4
    (env.raw.parent / "elment").rename(env.raw)
    drain(w)
    assert api.get("/api/allapot").json()["nas_hiba"] is None
    from datetime import datetime
    at = lambda h, m: datetime(2026, 1, 1, h, m)
    assert worker.in_window("07:00-23:30", at(7, 0)) and not worker.in_window("07:00-23:30", at(23, 30))
    assert worker.in_window("22:00-06:00", at(3, 0)) and not worker.in_window("22:00-06:00", at(12, 0))


def test_csak_kesz_stack(env):
    img = np.random.default_rng(0).normal(500, 5, (3, 90, 60)).astype(np.float32)
    fitsio.write(env.raw / "Stacked_2037_M 81_10.0s.fit", img, [("OBJECT", "M 81"), ("FILTER", "IRCUT"), ("RA", 148.9), ("DEC", 69.1), ("EXPTIME", 10.0)])
    w = worker.Worker(env)
    drain(w)
    api = TestClient(web.create(env))
    p = api.get("/api/allapot").json()["projektek"][0]
    assert p["allapot"] == "csak_stack" and p["mp"] == 20370 and p["kep"]
    assert api.get("/kep/m-81-ircut/kep.jpg").status_code == 200
    assert api.get("/letoltes/m-81-ircut.fit").content[:6] == b"SIMPLE"


def test_web_hatarok(env):
    api = TestClient(web.create(env))
    assert api.get("/").status_code == 200 and "FITSFighter" in api.get("/").text
    for bad in ("/../config.py", "/web.py", "/kep/..%2F..%2Fff.db/kep.jpg", "/letoltes/nincs.fit"):
        assert api.get(bad).status_code in (404, 422), bad
    assert api.patch("/api/projekt/nincs", json={"cel": 5}, headers=H1).status_code == 404


def test_felvetel_kozben_leallithato(env):
    shoot(env.raw / "a", 3)
    w = worker.Worker(env)
    w.stop = True
    w.step()
    assert rows(w, "SELECT COUNT(*) FROM kepek") == [(0,)]


def test_csak_egy_feldolgozo(env):
    held = worker.lock(env.db)
    with pytest.raises(SystemExit):
        worker.lock(env.db)
    held.close()
    worker.lock(env.db).close()


def test_memoriavedelem(env):
    # 1080p-s projekt drizzle-lel elfér, egy mozaik nem
    assert worker.stack_memory([1090, 1920], 2) < 3 < worker.stack_memory([2730, 3654], 2)
    assert worker.stack_memory([2730, 3654], 1) < 3
    shoot(env.raw / "a", 4)
    w = worker.Worker(env)
    drain(w)
    w.con.execute("UPDATE projektek SET meret='[2730, 3654]'")
    api = TestClient(web.create(env))
    assert api.patch("/api/projekt/m-51-ircut", json={"drizzle": 2}, headers=H1).status_code == 409


def test_osszeomlas_utan_nem_indul_orokke(env):
    shoot(env.raw / "a", 4)
    w = worker.Worker(env)
    w.scanner.scan(w.con)
    p = w.con.execute("SELECT * FROM projektek").fetchone()
    w.plan(p)
    b = rows(w, "SELECT id FROM adagok")[0][0]
    db.put(w.con, f"probal:{b}", 3)  # három összeomlás nyoma
    w.next_scan = 1e12
    assert w.step() is False
    assert "megszakadt" in rows(w, "SELECT hiba FROM projektek")[0][0]
    TestClient(web.create(env)).patch("/api/projekt/m-51-ircut", json={"szigma": 4}, headers=H1)
    w.retry.clear()
    assert w.step() and rows(w, "SELECT hiba, kesz_db FROM projektek") == [(None, 4)]


def test_felbeszakadt_kiadas_folytatodik(env, monkeypatch):
    """Ha a kész összeadásból a kép rajzolása közben áll le a program, a következő indulás pótolja, és nem ragad benn a régi kép."""
    shoot(env.raw / "a", 16)
    w = worker.Worker(env)
    drain(w)
    TestClient(web.create(env)).patch("/api/projekt/m-51-ircut", json={"szigma": 4}, headers=H1)
    state = lambda: rows(w, "SELECT gen, kesz_gen, kesz_db FROM projektek")[0]
    with monkeypatch.context() as m:
        m.setattr(worker.preview, "write_edited", lambda *a: (_ for _ in ()).throw(SystemExit))
        with pytest.raises(SystemExit):
            drain(w)
    assert state() == (2, 1, 16) and rows(w, "SELECT COUNT(*) FROM adagok WHERE allapot='var'") == [(0,)]
    w.con.close()
    w = worker.Worker(env)
    seen = []
    monkeypatch.setattr(w, "batch", lambda *a: seen.append(a))
    drain(w)
    assert state() == (2, 2, 16) and not seen  # az összeadást nem kellett megismételni
    assert "mesterkép kész, 16 kép" in rows(w, "SELECT szoveg FROM naplo WHERE szoveg LIKE '%mesterkép kész%' ORDER BY id DESC")[0][0]
    assert w.fresh is None and drain(w) == 0


def test_a_kesz_kep_az_amit_a_szerkeszto_mutat(env):
    """Az összeadás végén a zajmérés még nincs meg. Ha elkészült, a mentett szerkesztés képe is azzal számol, mint a szerkesztő."""
    shoot(env.raw / "a", 16)
    w = worker.Worker(env)
    drain(w)
    api, folder = TestClient(web.create(env)), env.cache / "m-51-ircut"
    look = api.get("/api/projekt/m-51-ircut").json()["szerk"] or {}
    assert api.put("/api/projekt/m-51-ircut/szerkeszto", json={**worker.szerkeszto.DEFAULT, **look, "zaj": .9, "telit": 1.7}, headers=H1).status_code == 200
    api.patch("/api/projekt/m-51-ircut", json={"szigma": 4}, headers=H1)
    before = (folder / "kep.jpg").stat().st_mtime_ns
    drain(w)
    code, meta = worker.szerkeszto.load_linear(str(folder))
    assert "fedes" in meta and (folder / "kep.jpg").stat().st_mtime_ns > before
    want = worker.szerkeszto.render(code, meta, w.edits({"id": 1}))
    assert (cv2.cvtColor(cv2.imread(str(folder / "teljes.png")), cv2.COLOR_BGR2RGB) == want).all()
    assert "rajz" not in db.get(w.con, "kiadas:1") and drain(w) == 0  # csak egyszer
    db.put(w.con, "kiadas:1", {**db.get(w.con, "kiadas:1"), "rajz": 4})  # háromszor összeomlott közben: nem próbálja örökké
    assert drain(w) == 0 and "rajz" not in db.get(w.con, "kiadas:1")


def test_kiadas_korabbi_verzio_utan(env):
    shoot(env.raw / "a", 4)
    w = worker.Worker(env)
    drain(w)
    when = lambda: rows(w, "SELECT frissitve FROM projektek")
    old = when()
    w.con.execute("DELETE FROM ertekek WHERE kulcs='kiadas:1'")  # a korábbi verzió ezt még nem jegyezte fel
    assert drain(w) == 0 and when() == old and db.get(w.con, "kiadas:1")["kep"] == db.get(w.con, "mester:1")["fajl"]
    w.con.execute("DELETE FROM ertekek WHERE kulcs='kiadas:1'")
    w.con.execute("UPDATE projektek SET kesz_gen=0, kesz_db=0")  # korábbi verzióval félbemaradt
    assert drain(w) >= 1 and when() != old and rows(w, "SELECT kesz_gen, kesz_db FROM projektek") == [(1, 4)]


def test_kiadas_osszeomlasa_nem_indul_orokke(env):
    shoot(env.raw / "a", 4)
    w = worker.Worker(env)
    drain(w)
    db.put(w.con, "kiadas:1", {"most": db.get(w.con, "mester:1")["fajl"], "proba": 3})
    w.con.execute("UPDATE projektek SET kesz_gen=0")
    assert w.step() is False and "megszakadt" in rows(w, "SELECT hiba FROM projektek")[0][0]
    TestClient(web.create(env)).patch("/api/projekt/m-51-ircut", json={"szigma": 4}, headers=H1)
    w.retry.clear()
    drain(w)
    assert rows(w, "SELECT hiba, kesz_gen, kesz_db FROM projektek") == [(None, 2, 4)]


def test_hatralevo_ido(env):
    from datetime import datetime
    from fitsfighter import becsles
    at = lambda *a: datetime(2026, 5, *a).timestamp()
    f = lambda w, h, now: datetime.fromtimestamp(becsles.finish(w, h * 3600, now)).strftime("%d %H:%M")
    assert f("07:00-23:30", 1, at(4, 12, 0)) == "04 13:00"
    assert f("07:00-23:30", 1, at(4, 23, 0)) == "05 07:30"   # az éjszakai szünet után folytatja
    assert f("07:00-23:30", 1, at(4, 2, 0)) == "04 08:00"
    assert f("07:00-23:30", 20, at(4, 7, 0)) == "05 10:30"
    assert f("22:00-06:00", 2, at(4, 5, 0)) == "04 23:00"
    assert f("", 30, at(4, 0, 0)) == "05 06:00"

    shoot(env.raw / "a", 24)
    w = worker.Worker(env)
    api = TestClient(web.create(env))
    one = lambda: api.get("/api/allapot").json()["projektek"][0]
    w.scanner.scan(w.con)
    assert one()["hatra"] is None and one()["kesz_ekkor"] is None  # még nincs mihez mérni
    w.next_scan = 1e12
    w.step()
    w.con.execute("UPDATE adagok SET ido=60 WHERE allapot='kesz'")
    db.put(w.con, "dolgozo", {"ido": time.time(), "allapot": "üresjárat"})
    assert abs(one()["hatra"] - 60) < 1 and abs(one()["kesz_ekkor"] - time.time() - 60) < 5
    db.put(w.con, "dolgozo", {"ido": time.time(), "allapot": "dolgozik", "projekt": "m-51-ircut", "fazis": "átlag", "kesz": 0, "ossz": 12})
    assert abs(one()["hatra"] - 36) < 1
    api.post("/api/szunet", json={"be": True}, headers=H1)
    assert one()["kesz_ekkor"] is None and one()["hatra"]
    api.post("/api/szunet", json={"be": False}, headers=H1)
    drain(w)
    assert one()["hatra"] is None and one()["allapot"] == "kesz"


def test_egi_koordinatak_utolag(env):
    from astropy.io import fits
    from astropy.wcs import WCS
    from fitsfighter import katalogus, platesolve
    env.catalog = env.db.parent / "tycho2.npy"
    shoot(env.raw / "a", 6)
    w = worker.Worker(env)
    drain(w)
    assert "CRVAL1" not in master(env)[0] and rows(w, "SELECT wcs FROM projektek") == [(None,)]
    # ugyanaz az ég katalógusként: a mesterséges csillagok valódi koordinátákat kapnak
    xy, flux, _ = SKY
    q = 206.265 * 2.9 / 250 / 3600
    true = dict(crval=[202.5, 47.25], crpix=[SIZE[1] / 2, SIZE[0] / 2], cd=[[-q, 0], [0, -q]])
    ra, dec = platesolve.to_sky(true, xy[:, 0], xy[:, 1])
    zero = np.zeros(len(ra))
    np.save(env.catalog, katalogus.pack(ra, dec, zero, zero, 20 - 2.5 * np.log10(flux), zero + .7))
    drain(w)
    with fits.open(env.data / "m-51-ircut" / "mester.fit") as f:
        sky = WCS(f[0].header).celestial
        img = f[0].data[1]
    # a legfényesebb csillag a képen ott van, ahol a FITS koordinátái szerint lennie kell
    y, x = np.unravel_index(img[20:-20, 20:-20].argmax(), img[20:-20, 20:-20].shape)
    a, b = sky.all_pix2world([[x + 20, y + 20]], 0)[0]
    d = np.hypot((ra - a) * np.cos(np.radians(b)), dec - b) * 3600
    assert d.min() < 2.5
    api = TestClient(web.create(env))
    eg = api.get("/api/projekt/m-51-ircut").json()["eg"]
    assert eg["csillag"] >= 8 and [o[0] for o in eg["objektumok"]] == ["M 51", "NGC 5195"] and {q[0][:3] for q in eg["regiok"]} == {"CCM"}
    assert drain(w) == 0


def test_szerkeszto_mentese_megmarad(env):
    shoot(env.raw / "a", 6)
    w = worker.Worker(env)
    drain(w)
    api = TestClient(web.create(env))
    url = "/api/projekt/m-51-ircut/szerkeszto"
    r = api.get(url, params=dict(zaj=.5, eles=.5))
    size = int(r.headers["x-szelesseg"]) * int(r.headers["x-magassag"])
    assert r.status_code == 200 and len(r.content) == size * 6
    pic = env.cache / "m-51-ircut" / "teljes.png"
    fit, before, old = master(env)[1], pic.read_bytes(), api.get("/api/allapot").json()["projektek"][0]["kep"]
    look = dict(fekete=.1, kozep=1.1, feher=.9, zaj=.5, szin=.5, eles=.5, telit=1.5, hatter=0)
    assert api.put(url, json=look).status_code == 403
    assert api.put(url, json={**look, "feher": .05}, headers=H1).status_code == 422
    assert api.put(url, json=look, headers=H1).status_code == 200
    edited = pic.read_bytes()
    assert edited != before and (master(env)[1] == fit).all()
    assert api.get("/api/allapot").json()["projektek"][0]["kep"] > old
    saved = api.get("/api/projekt/m-51-ircut").json()["szerk"]
    assert {k: saved[k] for k in look} == look and saved["hdr"] == saved["csillag"] == 0
    # új képek után is a mentett szerkesztéssel készül az előnézet
    shoot(env.raw / "b", 4, start="2025-04-05T21:{:02d}:{:02d}", seed=4)
    drain(w)
    again = pic.read_bytes()
    api.put(url, json={}, headers=H1)
    assert api.get("/api/projekt/m-51-ircut").json()["szerk"] is None and pic.read_bytes() != again


def test_valtozatok_es_savok(env):
    shoot(env.raw / "a", 5, FILTER="LP")
    w = worker.Worker(env)
    drain(w)
    api = TestClient(web.create(env))
    get = lambda: api.get("/api/projekt/m-51-lp").json()
    assert get()["ketsavos"] and get()["valtozatok"] == []
    for name, hdr in (("Lágy", .2), ("Erős", .9), ("Lágy", .4)):
        assert api.post("/api/projekt/m-51-lp/valtozat", json=dict(nev=name, beallitas=dict(hdr=hdr)), headers=H1).status_code == 200
    v = get()["valtozatok"]
    assert sorted((x["nev"], x["beallitas"]["hdr"]) for x in v) == [("Erős", .9), ("Lágy", .4)] and get()["szerk"] is None
    assert api.post("/api/projekt/m-51-lp/valtozat", json=dict(nev="  ", beallitas={}), headers=H1).status_code == 422
    assert api.delete(f"/api/valtozat/{v[0]['id']}").status_code == 403
    assert api.delete(f"/api/valtozat/{v[0]['id']}", headers=H1).status_code == 200 and len(get()["valtozatok"]) == 1
    full = master(env, "m-51-lp")[1]
    for name, want in (("ha", full[0]), ("oiii", .6 * full[1] + .4 * full[2])):
        r = api.get(f"/letoltes/m-51-lp/{name}.fit")
        (env.cache / "x.fit").write_bytes(r.content)
        head, got = fitsio.read(env.cache / "x.fit")
        assert got.shape == want.shape and np.allclose(got, want) and head["STACKCNT"] == 5
    assert api.get("/api/projekt/m-51-lp/szerkeszto", params=dict(csak_elokeszit=True)).status_code == 204


def test_ket_tavcso_szinei(env):
    """Régi és új távcső: más színérzékenység, más képméret és lépték, négyszer gyengébb jel."""
    shoot(env.raw / "regi", 10)
    w = worker.Worker(env)
    drain(w)
    old = master(env)[1]
    big, sky = (760, 620), (SKY[0] + np.array([100, 120]), SKY[1] * .2, SKY[2])
    (env.raw / "uj").mkdir()
    r = np.random.default_rng(9)
    for i in range(12):
        cfa, _ = synth.frame(sky, big, shift=r.uniform(-4, 4, 2), exp=60, seed=700 + i, zoom=2.3 / 2.39, gains=(.6, 1, 1.6), trans=.1 if i == 5 else 1)
        synth.save(env.raw / "uj" / f"Light_{i}.fit", cfa, **{"OBJECT": "M 51", "EXPTIME": 60.0, "RA": 202.47, "DEC": 47.2, "INSTRUME": "Seestar S50 Pro",
                                                              "FOCALLEN": 2.9 * 206.265 / (2.9 * 206.265 / 250 * 2.39 / 2.3), "DATE-OBS": f"2027-02-01T22:{i:02d}:00"})
    drain(w)
    assert rows(w, "SELECT allapot, COUNT(*) FROM kepek WHERE eszkoz LIKE '%Pro%' GROUP BY 1") == [("jo", 11), ("kizart", 1)]
    head, new = master(env)
    assert head["STACKCNT"] == 21
    # ugyanazok a csillagok ugyanolyan színűek, mint a régi távcsővel
    parts = [stack.load_part(p) for p in sorted((env.data / "m-51-ircut").glob("adag-*.bin"))]
    points = json.loads(rows(w, "SELECT ref FROM projektek")[0][0])["csillagok"]
    f = stack.color_match(parts[0], parts[1], [q[:2] for q in points])
    assert np.abs(f - 1).max() < .05
    assert "összehangolva" in " ".join(x[0] for x in rows(w, "SELECT szoveg FROM naplo"))


def test_dark_es_flat(env):
    """Más távcső képei erős sötétárammal, forró pixelekkel és sarkok felé sötétedő optikával."""
    g = np.random.default_rng(3)
    h, w = SIZE
    yy, xx = np.mgrid[0:h, 0:w]
    vig = 1 - .55 * (((xx - w / 2) / (w / 2)) ** 2 + ((yy - h / 2) / (h / 2)) ** 2) / 2
    dark = 300 + 80 * (xx / w) + np.where(g.random(SIZE) < .002, 9000, 0)
    head = {"INSTRUME": "Uranus-C", "TELESCOP": "Evolux 82ED", "GAIN": 400, "CCD-TEMP": 5.0, "BAYERPAT": "RGGB"}
    noise = lambda s: g.normal(0, s, SIZE)
    put = lambda path, img, **k: synth.save(path, np.clip(img, 0, 65535).astype(np.uint16), **{**head, **k})
    d = env.raw / "evolux"
    d.mkdir()
    for i in range(8):
        cfa, _ = synth.frame(SKY, SIZE, shift=g.uniform(-5, 5, 2), exp=120, bg=60, seed=50 + i)
        put(d / f"L{i}.fits", cfa * vig + dark + noise(5), IMAGETYP="Light Frame", OBJECT="M 51", RA=202.47, DEC=47.2, EXPTIME=120.0, **{"DATE-OBS": f"2024-01-10T20:{i:02d}:00"})
    w1 = worker.Worker(env)
    drain(w1)
    raw = master(env)[1][1]
    edge = lambda im: np.median(im[200:320, 60:360]) - np.median(np.r_[im[12:60, 12:60].ravel(), im[-60:-12, -60:-12].ravel()])
    assert rows(w1, "SELECT bayer FROM kepek LIMIT 1") == [("RGGB",)]
    # a dark és a flat később érkezik: az adag magától újraszámolódik
    for i in range(6):
        put(d / f"D{i}.fits", dark + noise(5), IMAGETYP="Dark Frame", EXPTIME=120.0, **{"DATE-OBS": f"2024-01-11T01:{i:02d}:00"})
        put(d / f"F{i}.fits", 20000 * vig * (1 + .1 * i) + 250 + noise(40), IMAGETYP="Flat Field", EXPTIME=1.0, **{"DATE-OBS": f"2024-01-10T18:{i:02d}:00"})
        put(d / f"B{i}.fits", 250 + noise(5), IMAGETYP="Bias Frame", EXPTIME=0.0, **{"DATE-OBS": f"2024-01-10T17:{i:02d}:00"})
        put(d / f"X{i}.fits", dark * 9, IMAGETYP="Dark", EXPTIME=300.0, **{"DATE-OBS": f"2024-01-11T02:{i:02d}:00"})  # más idejű dark: nem illik hozzá
    drain(w1)
    head2, img = master(env)
    fine = img[1]
    assert head2["STACKCNT"] == 8 and len(rows(w1, "SELECT DISTINCT kalib FROM kepek")) == 1 and rows(w1, "SELECT kalib FROM kepek LIMIT 1")[0][0]
    assert rows(w1, "SELECT fajta, COUNT(*) FROM kalibralok GROUP BY 1 ORDER BY 1") == [("bias", 6), ("dark", 12), ("flat", 6)]
    # a csillagok a sarokban is olyan fényesek, mint középen: a flat dolgozik
    lib = w1.calib
    r = dict(w1.con.execute("SELECT * FROM kepek LIMIT 1").fetchone())
    off, div, base = lib.frames(r)
    assert abs(np.median(off) - np.median(dark)) < 3 and np.abs(div / div[260, 210] - vig / vig[260, 210]).max() < .02
    from fitsfighter import kalibracio
    clean = kalibracio.apply(np.clip(1000 * vig + dark, 0, 65535).astype(np.uint16), (off, div, base)).astype(float)
    assert np.std(clean[5:-5, 5:-5]) < 12
    n = drain(w1)
    assert n == 0


def test_kalibracios_fejlecek():
    from fitsfighter import kalibracio as k
    assert [k.kind(x) for x in ("Dark Frame", "FLAT", "Flat Field", "Bias", "Offset Frame", "DarkFlat", "Light Frame", "Master Dark", "")] == \
        ["dark", "flat", "flat", "bias", "bias", "darkflat", None, None, None]
    assert k.shift_bayer("RGGB", 0, 0) == "RGGB" and k.shift_bayer("RGGB", 1, 0) == "GRBG" and k.shift_bayer("RGGB", 0, 1) == "GBRG" and k.shift_bayer("RGGB", 1, 1) == "BGGR"


def test_ustokos_mod(env):
    """Mozgó üstökös kómával: a mag éles marad, a csillagok is pontszerűek."""
    d = env.raw / "c"
    d.mkdir()
    yy, xx = np.mgrid[0:SIZE[0], 0:SIZE[1]]
    truth = []
    for i in range(24):
        cfa, H = synth.frame(SKY, SIZE, rot=np.radians(.2 * i), shift=(i % 5 - 2, i % 3 - 1), exp=30, seed=900 + i)
        sky = np.array([150 + 4.0 * i, 300 - 2.5 * i])  # az égen 24 kép alatt kb. 110 pixelt halad
        x, y = np.linalg.solve(H, [*sky, 1])[:2]
        r = np.hypot(xx - x, yy - y)
        coma = 900 / (1 + (r / 3) ** 1.6) * (r < 60)
        synth.save(d / f"L{i:02d}.fit", np.clip(cfa + coma, 0, 65535).astype(np.uint16),
                   **{"OBJECT": "C-2023 A3", "EXPTIME": 30.0, "RA": 210.0, "DEC": -1.0, "DATE-OBS": f"2024-10-21T17:{i // 2:02d}:{30 * (i % 2):02d}"})
        truth.append(sky)
    w = worker.Worker(env)
    drain(w)
    slug, on = rows(w, "SELECT slug, ustokos FROM projektek")[0]
    assert on == 1 and "2024-10-21" in rows(w, "SELECT nev FROM projektek")[0][0]
    info = db.get(w.con, "mester:1")
    assert len(info["ustokos"]) == 2
    comet = fitsio.read(env.data / slug / "ustokos.fit")[1][1]
    star = master(env, slug)[1][1]
    y, x = np.unravel_index(synth_blur(comet).argmax(), comet.shape)
    prof = lambda im, a, b: im[a - 2:a + 3, b - 2:b + 3].mean() - np.median(im[a - 25:a + 26, b - 25:b + 26])
    assert prof(comet, y, x) > 3 * max(prof(star, y, x), 1e-6)  # a magra igazított stackben éles, a másikban elkenődik
    f = synth_blur(comet)[y - 12:y + 13, x - 12:x + 13]
    lvl = f > (f.max() + np.median(comet)) / 2
    assert 4 < 2 * np.sqrt(lvl.sum() / np.pi) < 14
    api = TestClient(web.create(env))
    assert api.get(f"/letoltes/{slug}/ustokos.fit").status_code == 200
    w2 = worker.Worker(env)
    w2.cleanup()
    assert all((env.data / slug / n).exists() for n in info["ustokos"].values())
    assert api.patch(f"/api/projekt/{slug}", json={"ustokos": 0}, headers=H1).json()["ujraszamol"]
    drain(w)
    assert not db.get(w.con, "mester:1")["ustokos"] and len(list((env.data / slug).glob("adag-*.bin"))) == 2


def synth_blur(a):
    import cv2
    return cv2.GaussianBlur(np.asarray(a, np.float32), (0, 0), 1.5)


def test_retegek_letoltese(env):
    shoot(env.raw / "a", 6)
    w = worker.Worker(env)
    drain(w)
    api = TestClient(web.create(env))
    url = "/letoltes/m-51-ircut/"
    psd = api.get(url + "retegek.psd")
    assert psd.status_code == 200 and psd.content[:4] == b"8BPS" and "m-51-ircut-retegek.psd" in psd.headers["content-disposition"]
    a = api.get(url + "csillagok.tif").content
    assert a[:4] in (b"II*\0", b"MM\0*") and api.get(url + "csillagtalan.tif").content != a
    assert api.get(url + "kesz.tif").status_code == 200
    b = api.get(url + "csillagok.tif", params=dict(csillag=1, fekete=.1, hatter=0, halo=0, paletta=0)).content  # a még el nem mentett beállításokkal
    assert b != a and api.get(url + "csillagok.tif").content == a
    assert api.get(url + "csillagok.tif", params=dict(csillag=9)).status_code == 422
    assert api.get("/letoltes/nincs/retegek.psd").status_code == 404 and api.get(url + "masik.tif").status_code == 422
    assert not (env.cache / "m-51-ircut" / "retegek.psd").exists()


def test_stilusok_belyegkeppel(env):
    shoot(env.raw / "a", 6)
    w = worker.Worker(env)
    drain(w)
    api = TestClient(web.create(env))
    url = "/api/projekt/m-51-ircut/"
    assert api.post(url + "valtozat", json=dict(nev="enyém", beallitas=dict(telit=2)), headers=H1).status_code == 200
    # a feldolgozó előre elkészítette, a saját stílus képe az első kéréskor készül el
    quick = api.get(url + "stilusok", params=dict(kepek=False)).json()
    assert quick["sablon"] == dict(nev="M 51", fajta="galaxis", alias="Örvény-galaxis")
    assert [bool(q["kep"]) for q in quick["elemek"]] == [True] * 10 + [False]
    got = api.get(url + "stilusok", params=dict(paletta=0, halo=0)).json()["elemek"]
    own, got = [s for s in got if s.get("sablon")], [s for s in got if not s.get("sablon")]
    assert [s["nev"] for s in own] == ["Galaxis", "Vörös köd", "Kék köd", "Gömbhalmaz", "Nyílthalmaz"] and all(s["kep"] and s["beallitas"]["hatter"] == 1 for s in own)
    assert api.put(url + "szerkeszto", json=own[0]["beallitas"], headers=H1).status_code == 200
    assert own[0]["beallitas"]["kulon"] == 1 and api.put(url + "szerkeszto", json={**own[0]["beallitas"], "kerek": 1}, headers=H1).status_code == 200
    assert '"m-51-ircut.png"' in api.get("/letoltes/m-51-ircut/kesz.png").headers["content-disposition"]
    r = api.get(url + "szerkeszto", params=dict(zaj=.5, hatter=1, kulon=1))
    n, size = int(r.headers["X-Csillagok"]), int(r.headers["X-Szelesseg"]) * int(r.headers["X-Magassag"])
    assert n > 0 and len(r.content) == (size * 6 + 3) // 4 * 4 + n * 10 and "X-Csillagok" not in api.get(url + "szerkeszto", params=dict(zaj=.5, hatter=1)).headers
    assert [s["nev"] for s in got] == ["Ajánlott", "Természetes", "Mély ég", "Élénk", "Eredeti", "enyém"]
    assert all(s["kep"].startswith("data:image/jpeg;base64,") for s in got) and len({s["kep"] for s in got}) >= 5
    assert got[-1]["id"] and got[-1]["beallitas"]["telit"] == 2 and got[0]["beallitas"]["telit"] == 1.8
    # a stílus elmenthető úgy, ahogy a szerver adta
    assert api.put(url + "szerkeszto", json=got[2]["beallitas"], headers=H1).status_code == 200
    used = re.findall(r'(?:src|href)="([\w.-]+\.(?:js|css|svg))"', api.get("/").text)
    assert "kevero.js" in used and [f for f in used if api.get("/" + f).status_code != 200] == []  # minden fájl elérhető, amit az oldal betölt


def test_erzekelo_mintazata(env, monkeypatch):
    """Az állandó mintázat más célpont képeiből is kimérhető, és levonva simább a háttér; idegen mintázatot nem von le."""
    from fitsfighter import mintazat
    monkeypatch.setattr(mintazat, "NEED", 20)
    fixed = np.random.default_rng(9).normal(0, 30, SIZE).astype(np.float32)
    shoot(env.raw / "a", 12, minta=fixed)
    w = worker.Worker(env)
    drain(w)
    api = TestClient(web.create(env))
    assert rows(w, "SELECT mintazat FROM projektek") == [(1,)] and rows(w, "SELECT minta FROM adagok") == [(None,)]  # még kevés a kép
    def flat():  # a háttér szomszédos pixeleinek eltérése, a csillagok hatása nélkül
        d = np.diff(master(env)[1][1][80:-80, 80:-80])
        return float(np.median(np.abs(d - np.median(d))))
    before = flat()
    # más célpont ugyanazon az éjszakán: a két projekt közül az elsőnek most már van honnan mérnie
    shoot(env.raw / "b", 24, seed=5, name="NGC 1234", minta=fixed, RA=30.0, DEC=10.0)
    drain(w)
    marks = dict(rows(w, "SELECT p.nev, a.minta FROM adagok a JOIN projektek p ON p.id=a.projekt"))
    assert len(marks["M 51"]) == 16 and flat() < .8 * before
    assert any("megbízhatósággal" in r[0] for r in rows(w, "SELECT szoveg FROM naplo"))
    assert drain(w) == 0  # nem kerül újra és újra sorra
    # kikapcsolva a régi eredmény jön vissza
    assert api.patch("/api/projekt/m-51-ircut", json={"mintazat": 0}, headers=H1).json()["ujraszamol"]
    drain(w)
    assert flat() > .95 * before
    # másik érzékelő-mintázatú képekhez nem nyúl
    other = np.random.default_rng(10).normal(0, 30, fixed.shape).astype(np.float32)
    shoot(env.raw / "c", 12, seed=7, name="M 13", minta=other, RA=250.4, DEC=36.5)
    drain(w)
    assert dict(rows(w, "SELECT p.nev, a.minta FROM adagok a JOIN projektek p ON p.id=a.projekt"))["M 13"] == "nincs"


def test_a_letoltott_fajlt_nem_cimkezi(env):
    """Háló mellett is sima nevet kap a fájl, és megjegyzés sincs benne: a szerkesztő és az adatlap írja ki, a többi a felhasználóra tartozik."""
    shoot(env.raw / "a", 6)
    w = worker.Worker(env)
    drain(w)
    api = TestClient(web.create(env))
    url = "/api/projekt/m-51-ircut/szerkeszto"
    name = lambda u, **k: api.get(u, params=k).headers["content-disposition"]
    assert "neuralis" not in name("/letoltes/m-51-ircut.png")
    assert api.get("/api/projekt/m-51-ircut/lepes").json() == {}  # épp nem számol semmit
    assert api.put(url, json=dict(haloe=1, eles=.5, hofok=-.2, kek=.4), headers=H1).status_code == 200
    assert "m-51-ircut.png" in name("/letoltes/m-51-ircut.png") and b"Neuralis" not in api.get("/letoltes/m-51-ircut.png").content
    assert "m-51-ircut-kesz.tif" in name("/letoltes/m-51-ircut/kesz.tif")
    assert api.get("/api/projekt/m-51-ircut").json()["szerk"]["hofok"] == -.2


def test_meresek_es_valtozasok(env):
    shoot(env.raw / "a", 30)
    shoot(env.raw / "b", 12, start="2025-04-04T21:{:02d}:{:02d}", seed=1)
    w = worker.Worker(env)
    drain(w)
    api = TestClient(web.create(env))
    x = api.get("/api/projekt/m-51-ircut").json()
    g = x["meres"]["gorbe"]
    assert len(g) >= 3 and g[0]["zaj"] > g[-1]["zaj"] == 1 and x["meres"]["film"]
    assert x["valtozas"]["ejszakak"] == 2 and x["valtozas"]["osszevetheto"] and x["valtozas"]["uj"] == []
    assert api.get("/kep/m-51-ircut/epul.webm").content[:4] == b"\x1aE\xdf\xa3"
    assert drain(w) == 0  # nem számolja újra, amíg a kép ugyanaz


def test_ketsavos_stilusok(env):
    shoot(env.raw / "a", 6, name="M 42", RA=83.8, DEC=-5.4, FILTER="LP")
    w = worker.Worker(env)
    drain(w)
    api = TestClient(web.create(env))
    slug = api.get("/api/allapot").json()["projektek"][0]["slug"]
    got = api.get(f"/api/projekt/{slug}/stilusok").json()
    assert got["sablon"]["fajta"] == "voroskod"
    got = [q for q in got["elemek"] if not q.get("sablon")]
    assert [q["nev"] for q in got][:3] == ["Hubble", "Hα és OIII", "Ajánlott"]
    assert [q["beallitas"]["paletta"] for q in got][:3] == [4, 1, 0] and all(q["kep"] for q in got)
    assert api.put(f"/api/projekt/{slug}/szerkeszto", json=got[0]["beallitas"], headers=H1).status_code == 200


def test_csak_a_legjobb_kepek(env):
    """A gyengébb (elmosott) képek maradnak ki, kézzel visszatehetők, és 100%-nál mind visszajön."""
    shoot(env.raw / "a", 15, fwhm=3.0)
    shoot(env.raw / "b", 5, start="2025-04-03T21:{:02d}:{:02d}", seed=1, fwhm=4.2)
    w = worker.Worker(env)
    drain(w)
    api = TestClient(web.create(env))
    url = "/api/projekt/m-51-ircut"
    left = lambda: {r[0].split("_")[-2] for r in rows(w, "SELECT ut FROM kepek WHERE allapot='kizart'")}
    n = lambda: rows(w, "SELECT COUNT(*) FROM kepek WHERE allapot='jo'")[0][0]
    assert n() == 20 and api.patch(url, json=dict(legjobb=75), headers=H1).status_code == 422
    assert api.patch(url, json=dict(legjobb=80), headers=H1).json()["ujraszamol"]
    drain(w)
    assert n() == 16 and left() == {"1"}
    assert rows(w, "SELECT DISTINCT ok FROM kepek WHERE allapot='kizart'") == [(worker.WEAK,)]
    assert w.step() is False  # magától nem kezdi újra
    x = api.get(url).json()
    p = next(q for q in api.get("/api/allapot").json()["projektek"] if q["slug"] == "m-51-ircut")
    assert p["legjobb"] == 80 and p["allapot"] == "kesz" and x["kizarva"] == [[worker.WEAK, 4]]
    one = rows(w, "SELECT id FROM kepek WHERE allapot='kizart' ORDER BY id LIMIT 1")[0][0]
    assert api.post(f"/api/kep/{one}", json=dict(kezi=1), headers=H1).status_code == 200
    drain(w)
    assert rows(w, "SELECT allapot FROM kepek WHERE id=?", one) == [("jo",)]
    assert api.patch(url, json=dict(legjobb=100), headers=H1).status_code == 200
    drain(w)
    assert n() == 20


def test_uj_kepek_utan_ujra_rangsorol(env):
    """Az első éjszaka elmosott képei közt is van „legjobb”; a második, élesebb éjszaka után azok esnek ki."""
    shoot(env.raw / "a", 12, fwhm=4.2)
    w = worker.Worker(env)
    drain(w)
    w.con.execute("UPDATE projektek SET legjobb=50, gen=gen+1")
    w.con.execute("UPDATE adagok SET allapot='var'")
    drain(w)
    assert rows(w, "SELECT COUNT(*) FROM kepek WHERE allapot='jo'") == [(6,)]
    shoot(env.raw / "b", 12, start="2025-04-04T21:{:02d}:{:02d}", seed=1, fwhm=3.0)
    drain(w)
    got = dict(rows(w, "SELECT ejszaka, COUNT(*) FROM kepek WHERE allapot='jo' GROUP BY ejszaka"))
    assert sum(got.values()) == 12 and max(got.values()) >= 11


def test_kesz_kep_letoltese(env):
    """PNG és JPG a mostani vagy a mentett beállításokkal, vágva; hálónál a név és a fájl is jelzi."""
    shoot(env.raw / "a", 6)
    w = worker.Worker(env)
    drain(w)
    api = TestClient(web.create(env))
    url, img = "/letoltes/m-51-ircut/kesz.", lambda r: cv2.imdecode(np.frombuffer(r.content, np.uint8), 1)
    a, b = api.get(url + "png"), api.get(url + "jpg")
    h, wid = img(a).shape[:2]
    assert a.status_code == 200 and img(b).shape == (h, wid, 3) and "neuralis" not in a.headers["content-disposition"]
    assert np.abs(img(a).astype(int) - img(b)).mean() < 6
    crop = dict(vbal=.25, vfel=.1, vjobb=.75, valul=.6)
    c = api.get(url + "png", params=dict(crop, zaj=.5))
    assert img(c).shape == (round(.6 * h) - round(.1 * h), round(.75 * wid) - round(.25 * wid), 3)
    n = api.get(url + "jpg", params=dict(eles=.5, haloe=1))
    assert "m-51-ircut.jpg" in n.headers["content-disposition"] and b"Neuralis" not in n.content
    assert api.get(url + "png", params=dict(vbal=.5, vjobb=.52)).status_code == 422
    # mentés után a kész kép vágott, az oldalon látszó kép és a mesterkép nem
    before = cv2.imread(str(env.cache / "m-51-ircut" / "kep.jpg")).shape
    assert api.put("/api/projekt/m-51-ircut/szerkeszto", json=dict(crop, telit=1.4), headers=H1).status_code == 200
    s = api.get(url + "png")
    assert img(s).shape == img(c).shape == img(api.get("/letoltes/m-51-ircut.png")).shape == img(api.get(url + "jpg")).shape
    assert cv2.imread(str(env.cache / "m-51-ircut" / "kep.jpg")).shape == before
    assert (img(api.get(url + "png", params=dict(crop, telit=1.4))) == img(s)).all()
    x = api.get("/api/projekt/m-51-ircut").json()
    assert x["jo_exp"] == [[10.0, 6]] and x["szerk"]["vjobb"] == .75 and "vagas" in x and not any("_" in q for q in x["tavcso"])
    assert api.get("/kivitel.js").status_code == 200 and api.get("/api/projekt/m-51-ircut/lepes").json() == {}


def test_nagyitott_kep_letoltese(env, monkeypatch):
    """Kétszeres méretű, mindig jelölt kép; ugyanazzal a beállítással másodszor már nem számol."""
    shoot(env.raw / "a", 6)
    w = worker.Worker(env)
    drain(w)
    api = TestClient(web.create(env))
    url, img = "/letoltes/m-51-ircut/", lambda r: cv2.imdecode(np.frombuffer(r.content, np.uint8), 1)
    runs = []
    monkeypatch.setattr(web.halok, "available", lambda n: True)
    monkeypatch.setattr(web.halok, "run", lambda n, x: runs.append(n) or x)
    assert "nagyit" in api.get("/api/projekt/m-51-ircut").json()["halok"]
    crop = dict(vbal=.25, vfel=.1, vjobb=.75, valul=.6)
    h, wid = img(api.get(url + "kesz.png", params=crop)).shape[:2]
    a = api.get(url + "nagyitott.png", params=crop)
    assert img(a).shape == (2 * h, 2 * wid, 3) and "m-51-ircut-nagyitott.png" in a.headers["content-disposition"]
    n = len(runs)
    assert set(runs) == {"nagyit"} and api.get(url + "nagyitott.png", params=crop).content == a.content and len(runs) == n
    monkeypatch.setattr(web.halok, "available", lambda n: False)
    assert api.get(url + "nagyitott.png").status_code == 404
