"""Saját projektek, észlelések ki-be kapcsolása, helyek és felszerelés."""
import dataclasses
import json

import numpy as np
from fastapi.testclient import TestClient

from fitsfighter import web, worker
from test_server import H1, SIZE, drain, env, master, rows, shoot  # noqa: F401  az env közös fixture


def nights(c, slug):
    return c.get(f"/api/projekt/{slug}/eszlelesek").json()


def test_eszleles_ki_es_be(env):
    """A kikapcsolt éjszaka gyorsan, a nyers képek nélkül kivehető és visszatehető, a kép pedig pontosan ugyanaz lesz."""
    shoot(env.raw / "este1", 14)
    w = worker.Worker(env)
    drain(w)
    one = master(env)[1]
    shoot(env.raw / "este2", 8, start="2025-04-04T21:{:02d}:{:02d}", seed=1)
    drain(w)
    both = master(env)
    c = TestClient(web.create(env))
    a, b = nights(c, "m-51-ircut")
    assert (a["nap"], a["db"], a["be"], b["nap"], b["db"]) == ("2025-04-03", 14, 1, "2025-04-04", 8) and both[0]["STACKCNT"] == 22
    for f in env.raw.rglob("*.fit"):  # a nyers képekhez nem nyúlhat, ezért ezek nélkül is mennie kell
        f.rename(f.with_suffix(".el"))
    w.next_scan = 1e12

    def switch(q, on):
        r = c.patch("/api/projekt/m-51-ircut/eszleles", json=dict(nap=q["nap"], eszkoz=q["eszkoz"], be=on), headers=H1)
        before = rows(w, "SELECT id, fajl, ido FROM adagok")
        while w.step():
            pass
        return r.status_code, rows(w, "SELECT id, fajl, ido FROM adagok") == before  # egy éjszakát sem számolt újra

    assert switch(b, False) == (200, True)
    head, img = master(env)
    p = c.get("/api/allapot").json()["projektek"][0]
    assert head["STACKCNT"] == 14 and p["jo"] == 14 and p["jo_mp"] == 140 and p["allapot"] == "kesz"
    h, wd = min(img.shape[1], one.shape[1]) - 60, min(img.shape[2], one.shape[2]) - 60
    assert np.corrcoef(img[1, 30:h, 30:wd].ravel(), one[1, 30:h, 30:wd].ravel())[0, 1] > .999
    assert switch(a, False)[0] == 409  # legalább egy marad
    assert switch(b, True) == (200, True)
    head, img = master(env)
    assert head["STACKCNT"] == 22 and img.shape == both[1].shape and np.abs(img - both[1]).max() < 1e-4
    assert c.patch("/api/projekt/m-51-ircut/eszleles", json=dict(nap="2020-01-01", eszkoz="x", be=True), headers=H1).status_code == 404
    assert c.patch("/api/projekt/m-51-ircut/eszleles", json=dict(nap=a["nap"], eszkoz=a["eszkoz"], be=True)).status_code == 403


def test_kikapcsolt_ejszaka_uj_kepei_varnak(env):
    shoot(env.raw / "este1", 8)
    shoot(env.raw / "este2", 6, start="2025-04-04T21:{:02d}:{:02d}", seed=1)
    w = worker.Worker(env)
    w.scanner.scan(w.con)
    w.scanner.scan(w.con)
    c = TestClient(web.create(env))
    q = nights(c, "m-51-ircut")[1]
    c.patch("/api/projekt/m-51-ircut/eszleles", json=dict(nap=q["nap"], eszkoz=q["eszkoz"], be=False), headers=H1)
    drain(w)
    assert master(env)[0]["STACKCNT"] == 8 and rows(w, "SELECT COUNT(*) FROM kepek WHERE allapot='uj'") == [(6,)]
    c.patch("/api/projekt/m-51-ircut/eszleles", json=dict(nap=q["nap"], eszkoz=q["eszkoz"], be=True), headers=H1)
    drain(w)
    assert master(env)[0]["STACKCNT"] == 14


def test_ujraszamolas_kikapcsolt_ejszakaval(env):
    """A kikapcsolt éjszaka adagjai nem kerülnek sorra, ezért az új kép nem várhat rájuk."""
    shoot(env.raw / "este1", 8)
    shoot(env.raw / "este2", 6, start="2025-04-04T21:{:02d}:{:02d}", seed=1)
    w = worker.Worker(env)
    drain(w)
    c = TestClient(web.create(env))
    q = nights(c, "m-51-ircut")[1]
    turn = lambda on: c.patch("/api/projekt/m-51-ircut/eszleles", json=dict(nap=q["nap"], eszkoz=q["eszkoz"], be=on), headers=H1)
    turn(False)
    drain(w)
    c.patch("/api/projekt/m-51-ircut", json={"szigma": 4}, headers=H1)
    drain(w)
    assert rows(w, "SELECT gen, kesz_gen, kesz_db FROM projektek") == [(2, 2, 8)] and master(env)[0]["STACKCNT"] == 8
    turn(True)
    drain(w)
    assert rows(w, "SELECT gen, kesz_gen, kesz_db FROM projektek") == [(2, 2, 14)] and master(env)[0]["STACKCNT"] == 14


def test_sajat_projekt(env, tmp_path):
    """Képek a saját helyükről, másolás nélkül; csak a felhasználó indítására kezdi el."""
    far = tmp_path / "kulso"
    shoot(far / "M51" / "lights", 9, name="M 51", FOCALLEN=250.0, XPIXSZ=2.9, SITELAT=45.123, SITELONG=21.456)
    shoot(far / "M51" / "darks", 3, seed=5, name="", IMAGETYP="Dark Frame")
    (far / "M51" / "IMG_1.NEF").write_bytes(b"x")
    cfg = dataclasses.replace(env, desktop=True)
    w, c = worker.Worker(cfg), TestClient(web.create(cfg))
    slug = c.post("/api/projektek", headers=H1).json()["slug"]
    assert c.get("/api/allapot").json()["projektek"][0]["allapot"] == "ures"
    assert c.post(f"/api/projekt/{slug}/indit", headers=H1).status_code == 409
    r = c.post(f"/api/projekt/{slug}/kepek", json=dict(utak=[str(far)]), headers=H1).json()
    assert r["uj"] == {"light": 9, "dark": 3} and r["kihagyva"] == [["ezt a nyers képet nem tudom kiolvasni", 1]] and r["slug"].startswith("m-51")
    slug = r["slug"]
    p = c.get("/api/allapot").json()["projektek"][0]
    assert (p["nev"], p["allapot"], p["db"], p["kezi"]) == ("M 51", "indithato", 9, 1)
    q = nights(c, slug)[0]
    assert q["felszereles"]["fokusz"] == 250 and q["kalib"]["dark"] == dict(db=3, nap=None) and q["fejlec_hely"] == [45.12, 21.46]
    assert drain(w) == 0
    c.post(f"/api/projekt/{slug}/indit", headers=H1)
    assert drain(w) > 0 and master(cfg, slug)[0]["STACKCNT"] == 9
    again = c.post(f"/api/projekt/{slug}/kepek", json=dict(utak=[str(far / "M51" / "lights")]), headers=H1).json()
    assert again["uj"] == {} and again["kihagyva"] == [["már benne van", 9]] and c.get("/api/allapot").json()["projektek"][0]["allapot"] == "kesz"
    # új éjszaka: megint a felhasználó indítja, a régi adagok maradnak
    old = rows(w, "SELECT id, fajl FROM adagok")
    shoot(far / "uj", 5, start="2025-05-02T21:{:02d}:{:02d}", seed=3)
    c.post(f"/api/projekt/{slug}/kepek", json=dict(utak=[str(far / "uj")]), headers=H1)
    assert c.get("/api/allapot").json()["projektek"][0]["allapot"] == "indithato" and drain(w) == 0
    c.post(f"/api/projekt/{slug}/indit", headers=H1)
    drain(w)
    assert master(cfg, slug)[0]["STACKCNT"] == 14 and rows(w, "SELECT id, fajl FROM adagok")[:len(old)] == old
    assert len(nights(c, slug)) == 2


def test_szerveren_csak_a_nyers_mappabol(env, tmp_path):
    shoot(tmp_path / "kulso", 2)
    shoot(env.raw / "egyik" / "masik", 2, seed=1)
    c = TestClient(web.create(env))
    slug = c.post("/api/projektek", headers=H1).json()["slug"]
    for bad in (str(tmp_path / "kulso"), "../kulso", "/etc"):
        assert c.post(f"/api/projekt/{slug}/kepek", json=dict(utak=[bad]), headers=H1).status_code == 403
    assert c.get("/api/mappak", params=dict(ut="../kulso")).status_code == 403
    assert c.get("/api/mappak").json() == dict(ut="", db=0, mappak=[dict(nev="egyik", db=0)])
    assert c.get("/api/mappak", params=dict(ut="egyik")).json()["mappak"] == [dict(nev="masik", db=2)]
    r = c.post(f"/api/projekt/{slug}/kepek", json=dict(utak=["egyik/masik"], fajta="flat"), headers=H1).json()
    assert r["uj"] == {"flat": 2}
    assert c.post(f"/api/projekt/{slug}/kepek", json=dict(utak=["nincs"]), headers=H1).status_code == 404


def test_helyek_es_felszereles(env):
    shoot(env.raw / "a", 3)
    w, c = worker.Worker(env), TestClient(web.create(env))
    w.scanner.scan(w.con)
    w.scanner.scan(w.con)
    a = c.post("/api/helyek", json=dict(nev="Otthon", lat=47.5, lon=19.04), headers=H1).json()["id"]
    b = c.post("/api/helyek", json=dict(nev="Zselic", lat=46.27, lon=17.74, horizont=[[350, 20], [10, 5]]), headers=H1).json()["id"]
    got = c.get("/api/helyek").json()
    assert got["alap"] == a and got["helyek"][1]["horizont"] == [[10, 5], [350, 20]] and c.get("/api/allapot").json()["hely"]["nev"] == "Otthon"
    c.post("/api/helyek", json=dict(id=b, nev="Zselic", lat=46.27, lon=17.74, horizont=[[0, 9], [90, 8.04], [180, 7]], alap=True), headers=H1)
    assert c.get("/api/allapot").json()["hely"]["horizont"] == [[0, 9], [90, 8], [180, 7]]  # a tervező innen kapja
    c.post("/api/helyek", json=dict(id=b, nev="Zselic", lat=46.27, lon=17.74, horizont=None), headers=H1)
    assert c.get("/api/allapot").json()["hely"]["horizont"] is None
    c.post("/api/helyek", json=dict(id=a, nev="Otthon", lat=47.25, lon=17.73, alap=True), headers=H1)
    q = nights(c, "m-51-ircut")[0]
    send = lambda **k: c.patch("/api/projekt/m-51-ircut/eszleles", json=dict(nap=q["nap"], eszkoz=q["eszkoz"], **k), headers=H1).status_code
    assert send(hely=b) == 200 and nights(c, "m-51-ircut")[0]["hely"] == b and send(hely=99) == 404
    assert send(be=True) == 200 and nights(c, "m-51-ircut")[0]["hely"] == b
    c.delete(f"/api/helyek/{b}", headers=H1)
    assert nights(c, "m-51-ircut")[0]["hely"] is None
    c.delete(f"/api/helyek/{a}", headers=H1)
    assert c.get("/api/helyek").json() == dict(alap=None, helyek=[]) and c.get("/api/allapot").json()["hely"] == dict(lat=47, lon=17, nev="", horizont=None)
    assert c.post("/api/helyek", json=dict(nev="x", lat=99, lon=0), headers=H1).status_code == 422
    c.put("/api/felszereles", json=dict(eszkoz=q["eszkoz"], tavcso="Evolux 82ED"), headers=H1)
    g = nights(c, "m-51-ircut")[0]["felszereles"]
    assert g["tavcso"] == "Evolux 82ED" and g["kezi"] == ["tavcso"]
    c.put("/api/felszereles", json=dict(eszkoz=q["eszkoz"]), headers=H1)
    assert nights(c, "m-51-ircut")[0]["felszereles"]["kezi"] == []


def test_gyari_szam_nem_latszik(env):
    shoot(env.raw / "a", 2, INSTRUME="Seestar S50", TELESCOP="S50_1234abcd")
    w, c = worker.Worker(env), TestClient(web.create(env))
    w.scanner.scan(w.con)
    w.scanner.scan(w.con)
    q = nights(c, "m-51-ircut")[0]
    assert "1234abcd" not in json.dumps(q["felszereles"]) and q["felszereles"]["kamera"] == "Seestar S50"


def test_statisztika(env):
    """Éjszakánként és eszközönként egy sor; a kizárt kép nem számít, a felhős külön; hely és gyári szám nem kerül bele."""
    shoot(env.raw / "a", 6, FOCALLEN=250.0, XPIXSZ=2.9, SITELAT=45.123, SITELONG=21.456, INSTRUME="Seestar S50", TELESCOP="S50_1234abcd")
    shoot(env.raw / "b", 4, start="2025-05-02T21:{:02d}:{:02d}", seed=3, exp=20.0, INSTRUME="Uranus-C", TELESCOP="Evolux 82ED", FILTER="UV/IR")
    w, c = worker.Worker(env), TestClient(web.create(env))
    assert c.get("/api/statisztika").json() == []
    w.scanner.scan(w.con)
    w.scanner.scan(w.con)
    w.con.execute("UPDATE kepek SET allapot='kizart', ok='felhő, kevés csillag' WHERE id=(SELECT MIN(id) FROM kepek)")
    text = c.get("/api/statisztika").text
    rows_ = json.loads(text)
    got = {(q["nap"], q["tavcso"], q["kamera"]): (q["mp"], q["db"], q["felho"]) for q in rows_}
    assert got == {("2025-04-03", "Seestar S50", "Seestar S50"): (50, 5, 10), ("2025-05-02", "Evolux 82ED", "Uranus-C"): (80, 4, 0)}
    assert "1234abcd" not in text and "46.1" not in text and "17.4" not in text
    c.put("/api/felszereles", json=dict(eszkoz=nights(c, rows_[1]["slug"])[0]["eszkoz"], szuro="Kétsávos"), headers=H1)
    assert c.get("/api/statisztika").json()[1]["szuro"] == "Kétsávos"
