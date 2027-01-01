"""Projekt törlése: a saját fájlok és adatok eltűnnek, a nyers képek és a közös mappák megmaradnak."""
import inspect

import pytest
from fastapi.testclient import TestClient

from fitsfighter import db, web, worker
from test_server import H1, drain, env, rows, shoot  # noqa: F401  az env közös fixture


def everything(root):
    return {p.relative_to(root).as_posix(): p.read_bytes() for p in sorted(root.rglob("*")) if p.is_file()}


def test_torles(env):
    shoot(env.raw / "m51", 8)
    shoot(env.raw / "m13", 6, name="M 13", seed=3, RA=250.4, DEC=36.5)
    w, c = worker.Worker(env), TestClient(web.create(env))
    drain(w)
    c.put("/api/projekt/m-51-ircut/szerkeszto", json=dict(zaj=.5), headers=H1)
    c.post("/api/projekt/m-51-ircut/valtozat", json=dict(nev="enyém", beallitas=dict(zaj=.5)), headers=H1)
    pid = rows(w, "SELECT id FROM projektek WHERE nev='M 51'")[0][0]
    db.put(w.con, f"minta:{pid}:1:x", "nincs"), db.put(w.con, f"mag:{pid}:1", [1, 2]), db.put(w.con, f"minta:{pid}0:1:x", "másé")
    (env.data / "m-51-ircut" / "sajat.txt").write_text("a felhasználó fájlja")
    raw, other = everything(env.raw), everything(env.data / "m-13-ircut")
    assert c.delete("/api/projekt/m-51-ircut").status_code == 403  # idegen oldalról nem megy
    assert c.delete("/api/projekt/m-51-ircut", headers=H1).status_code == 200
    # azonnal eltűnik, még mielőtt a feldolgozó eltakarítaná
    assert [p["slug"] for p in c.get("/api/allapot").json()["projektek"]] == ["m-13-ircut"] and len(c.get("/api/statisztika").json()) == 1
    assert c.get("/api/projekt/m-51-ircut").status_code == 404 and c.delete("/api/projekt/m-51-ircut", headers=H1).status_code == 404
    drain(w)
    assert everything(env.raw) == raw and everything(env.data / "m-13-ircut") == other
    assert [p.name for p in (env.data / "m-51-ircut").iterdir()] == ["sajat.txt"] and not (env.cache / "m-51-ircut").exists()
    for table in ("kepek", "adagok", "valtozatok", "eszlelesek", "naplo"):
        assert rows(w, f"SELECT COUNT(*) FROM {table} WHERE projekt=?", pid) == [(0,)], table
    assert not [k for k, in rows(w, "SELECT kulcs FROM ertekek") if f":{pid}:" in k or k.endswith(f":{pid}")] and db.get(w.con, f"minta:{pid}0:1:x") == "másé"
    assert rows(w, "SELECT nev FROM projektek") == [("M 13",)] and "törölve" in rows(w, "SELECT szoveg FROM naplo ORDER BY id DESC")[0][0]
    # a nyers mappában maradt képek maguktól nem jönnek vissza, az új képek és a kézi hozzáadás viszont működik
    drain(w)
    assert rows(w, "SELECT COUNT(*) FROM projektek") == [(1,)]
    slug = c.post("/api/projektek", headers=H1).json()["slug"]
    r = c.post(f"/api/projekt/{slug}/kepek", json=dict(utak=["m51"]), headers=H1).json()
    assert r["uj"] == {"light": 8} and not r["kihagyva"] and r["slug"] == "m-51-ircut"
    c.post(f"/api/projekt/{r['slug']}/indit", headers=H1)
    drain(w)
    p = next(q for q in c.get("/api/allapot").json()["projektek"] if q["nev"] == "M 51")
    assert p["stackben"] == 8 and not p["szerkesztve"]


@pytest.mark.parametrize("phase", ("mérés és illesztés", "összegzés", "mesterkép frissítése"))
def test_torles_munka_kozben(env, phase, monkeypatch):
    """A feldolgozó abbahagyja, hibát nem ír, és utána minden eltűnik."""
    shoot(env.raw / "a", 8)
    w, c = worker.Worker(env), TestClient(web.create(env))
    tick, done = w.tick, []

    def spy(what=None, i=0, n=0):
        if what == phase and not done:
            done.append(c.delete("/api/projekt/m-51-ircut", headers=H1).status_code)
        w.checked = 0
        tick(what, i, n)
    monkeypatch.setattr(w, "tick", spy)
    w.next_scan = 0
    for _ in range(12):
        w.step()
    assert done == [200] and rows(w, "SELECT COUNT(*) FROM projektek") == [(0,)] and rows(w, "SELECT COUNT(*) FROM adagok") == [(0,)]
    assert not (env.data / "m-51-ircut").exists() and not (env.cache / "m-51-ircut").exists()
    assert not [t for t, in rows(w, "SELECT szoveg FROM naplo") if "hiba" in t] and len(list(env.raw.rglob("*.fit"))) == 8


def test_kozos_mappa_nevu_projekt(env):
    """A „Mentés" nevű projekt mappája ugyanaz, mint a biztonsági mentéseké: azokhoz nem nyúlhat. A lemezhiba után újrapróbálja."""
    shoot(env.raw / "a", 6, name="Mentes", FILTER="")
    w, c = worker.Worker(env), TestClient(web.create(env))
    drain(w)
    slug = rows(w, "SELECT slug FROM projektek")[0][0]
    keep = env.data / slug / "fitsfighter-2025-01-01.db.gz"
    keep.parent.mkdir(exist_ok=True)
    keep.write_bytes(b"mentes")
    assert slug == "mentes" and (env.data / slug / "mester.fit").exists()
    c.delete(f"/api/projekt/{slug}", headers=H1)
    real, stack_remove = worker.fajlok.remove, []

    def broken(path):
        stack_remove.append(path)
        raise OSError(5, "nincs meg a NAS")
    worker.fajlok.remove = broken
    try:
        w.step()
    finally:
        worker.fajlok.remove = real
    assert stack_remove and rows(w, "SELECT torolt FROM projektek") == [(1,)] and "félbemaradt" in rows(w, "SELECT szoveg FROM naplo ORDER BY id DESC")[0][0]
    w.retry.clear()
    drain(w)
    assert rows(w, "SELECT COUNT(*) FROM projektek") == [(0,)] and keep.exists() and not (env.data / slug / "mester.fit").exists()


def test_kesz_stack_es_ures_projekt_torlese(env):
    from test_kepfajl import HEAD, tiff
    import numpy as np
    import synth
    from test_server import SIZE, SKY
    tiff(env.raw / "result.tif", np.stack([synth.frame(SKY, SIZE, seed=s, exp=30)[0] for s in range(3)]), HEAD.format("x"))
    w, c = worker.Worker(env), TestClient(web.create(env))
    slug = c.post("/api/projektek", headers=H1).json()["slug"]
    slug = c.post(f"/api/projekt/{slug}/kepek", json=dict(utak=["result.tif"]), headers=H1).json()["slug"]
    drain(w)
    empty = c.post("/api/projektek", headers=H1).json()["slug"]
    assert c.delete(f"/api/projekt/{slug}", headers=H1).status_code == c.delete(f"/api/projekt/{empty}", headers=H1).status_code == 200
    drain(w)
    assert rows(w, "SELECT COUNT(*) FROM projektek") == [(0,)] and (env.raw / "result.tif").exists() and not (env.cache / slug).exists()


def test_a_mintazat_kulcsa_a_fajlt_is_nezi():
    """Törlés után az új képek a régiek sorszámát kaphatják: a tárolt mintázat ettől nem cserélődhet össze."""
    assert '[x["id"], x["ut"]]' in inspect.getsource(worker.Worker.pattern)
