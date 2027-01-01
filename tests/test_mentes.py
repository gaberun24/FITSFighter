import datetime as dt
import gzip
import json
import os
import sqlite3
import time

import pytest

from fitsfighter import db, mentes
from fitsfighter.config import Config


@pytest.fixture
def env(tmp_path):
    cfg = Config(raw=tmp_path / "nyers", data=tmp_path / "stack", db=tmp_path / "ff.db", cache=tmp_path / "kep", host="", port=0,
                 settle=0, window="", read_mbs=0, batch=10)
    cfg.data.mkdir()
    con = db.connect(cfg.db)
    con.execute("INSERT INTO projektek(slug, nev, szuro, sor, szerk) VALUES('m-42-lp', 'M 42', 'LP', 1, ?)", (json.dumps(dict(telit=1.4)),))
    con.execute("INSERT INTO valtozatok(projekt, nev, beallitas, ido) VALUES(1, 'Arany', '{\"paletta\": 4}', 1)")
    return cfg, con


def test_napi_masolat_es_visszatoltes(env):
    cfg, con = env
    now = time.mktime(dt.datetime(2026, 12, 31, 14).timetuple())
    assert mentes.daily(con, cfg, now) and not mentes.daily(con, cfg, now + 60)  # naponta egyszer
    d = mentes.folder(cfg)
    assert sorted(os.listdir(d)) == ["fitsfighter-2026-12-31.db.gz", "kidolgozasok-2026-12-31.json"] and not os.listdir(cfg.cache)
    assert db.get(con, "mentes")["nap"] == "2026-12-31"
    # elrontott kidolgozás és törölt stílus visszahozása
    con.execute("UPDATE projektek SET szerk=NULL")
    con.execute("DELETE FROM valtozatok")
    mentes.restore_look(con, os.path.join(d, "kidolgozasok-2026-12-31.json"), "m-42-lp")
    assert json.loads(con.execute("SELECT szerk FROM projektek").fetchone()[0]) == dict(telit=1.4)
    assert [tuple(r) for r in con.execute("SELECT nev FROM valtozatok")] == [("Arany",)]
    with pytest.raises(ValueError):
        mentes.restore_look(con, os.path.join(d, "kidolgozasok-2026-12-31.json"), "nincs")
    # a teljes adatbázis is kibontható, a mostanit nem írja felül
    out, n = mentes.unpack(os.path.join(d, "fitsfighter-2026-12-31.db.gz"), cfg)
    assert n == 1 and out != str(cfg.db) and sqlite3.connect(out).execute("SELECT nev FROM valtozatok").fetchone() == ("Arany",)


def test_regiek_ritkitasa(env):
    cfg, con = env
    os.makedirs(mentes.folder(cfg))
    first = dt.date(2026, 1, 1)
    for i in range(200):
        day = (first + dt.timedelta(i)).isoformat()
        for n in (f"fitsfighter-{day}.db.gz", f"kidolgozasok-{day}.json"):
            open(os.path.join(mentes.folder(cfg), n), "w").close()
    other = os.path.join(mentes.folder(cfg), "sajat-jegyzet.txt")
    open(other, "w").close()
    mentes.prune(cfg)
    left = mentes.days(cfg)
    assert left[-14:] == [(first + dt.timedelta(i)).isoformat() for i in range(186, 200)]
    assert left[:-14] == [f"2026-0{m}-01" for m in range(1, 8)] and os.path.exists(other)
    assert len(os.listdir(mentes.folder(cfg))) == 2 * len(left) + 1


def test_nas_nelkul_kesobb_ujra(env, tmp_path):
    cfg, con = env
    cfg.data.rmdir()
    now = time.time()
    assert not mentes.daily(con, cfg, now) and "mappája" in db.get(con, "mentes")["hiba"]
    cfg.data.mkdir()
    assert not mentes.daily(con, cfg, now + 60) and mentes.daily(con, cfg, now + 3700)
    assert "hiba" not in db.get(con, "mentes")


def test_asztali_programban_a_munkakonyvtarba_ment(env):
    """Friss telepítésnél a stackek mappája még nincs meg: ez ott nem hiba, a másolat elkészül."""
    cfg, con = env
    cfg.data.rmdir()
    cfg.desktop = True
    assert mentes.daily(con, cfg, time.time()) and "hiba" not in db.get(con, "mentes") and len(mentes.days(cfg)) == 1


def test_csonka_masolat_nem_kerul_a_helyere(env, monkeypatch):
    cfg, con = env
    real = gzip.open

    def cut(path, mode="rb", *a):
        f = real(path, mode, *a)
        if "w" in mode:
            write = f.write
            f.write = lambda b: write(b[: len(b) // 2])
        return f

    monkeypatch.setattr(mentes.gzip, "open", cut)
    assert not mentes.daily(con, cfg) and mentes.days(cfg) == []
    assert "csonka" in db.get(con, "mentes")["hiba"]
