"""A bemutató mintaprojektje: rajzolt nyers képekből valódi feldolgozással kész kép."""
import dataclasses
import os

import numpy as np
from fastapi.testclient import TestClient

from fitsfighter import minta, web, worker
from test_server import H1, drain, env, rows  # noqa: F401


def test_mintaprojekt_vegig(env):
    cfg = dataclasses.replace(env, desktop=True)
    api = TestClient(web.create(cfg))
    assert api.post("/api/minta", json={}).status_code == 403
    slug = api.post("/api/minta", json=dict(nev="Sample galaxy"), headers=H1).json()["slug"]
    assert api.post("/api/minta", json={}, headers=H1).json()["slug"] == slug  # másodszorra ugyanaz
    p, = api.get("/api/allapot").json()["projektek"]
    assert (p["nev"], p["minta"], p["allapot"], p["db"], p["ejszakak"]) == ("Sample galaxy", True, "indithato", minta.COUNT, 2)
    assert os.path.isdir(cfg.raw / minta.FOLDER) and api.get("/api/statisztika").json() == []
    w = worker.Worker(cfg)
    drain(w)
    assert rows(w, "SELECT kesz_db FROM projektek") == [(0,)]  # magától nem indul, és a figyelő sem csinál belőle másik projektet
    assert api.post(f"/api/projekt/{slug}/indit", headers=H1).status_code == 200
    drain(w)
    assert rows(w, "SELECT COUNT(*), MAX(kesz_db) FROM projektek") == [(1, minta.COUNT - 1)]
    (bad, why), = rows(w, "SELECT ut, ok FROM kepek WHERE allapot='kizart'")
    assert bad.endswith(f"minta-{minta.CLOUD + 1:02d}.fit") and "felhő" in why  # a felhős képet kihagyja
    s = api.get(f"/api/projekt/{slug}/stilusok?kepek=false").json()
    assert s["sablon"]["fajta"] == "galaxis"
    folder = cfg.raw / minta.FOLDER
    assert api.delete(f"/api/projekt/{slug}", headers=H1).status_code == 200
    assert not folder.exists() and api.get("/api/allapot").json()["projektek"] == []
    again = api.post("/api/minta", json={}, headers=H1).json()["slug"]  # törlés után újra kérhető
    assert api.get("/api/allapot").json()["projektek"][0]["db"] == minta.COUNT and again


def test_a_szerveren_a_nyers_mappahoz_nem_nyul(env):
    os.chmod(env.raw, 0o555)
    try:
        api = TestClient(web.create(env))
        assert api.post("/api/minta", json={}, headers=H1).status_code == 200
        assert not os.listdir(env.raw) and os.path.isdir(env.cache / minta.FOLDER)
    finally:
        os.chmod(env.raw, 0o755)


def test_minden_gepen_ugyanaz(tmp_path):
    a, b = minta.sky(), minta.sky()
    assert np.array_equal(a, b) and np.array_equal(minta.frame(a, 3), minta.frame(b, 3)) and a.dtype == np.float32
