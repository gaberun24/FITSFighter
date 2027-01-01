import os

import numpy as np
import pytest

from fitsfighter import szerkeszto as z, tarolo

H, W = 2000, 300  # két sáv


@pytest.fixture
def pic(tmp_path, monkeypatch):
    g = np.random.default_rng(5)
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    img = 60 * np.exp(-((xx - 150) ** 2 + (yy - 900) ** 2) / 9000)[:, :, None] * np.float32([1, .8, .6]) + g.normal(0, 1, (H, W, 3)).astype(np.float32)
    for x, y, f in ((60, 300, 300), (200, 1000, 500), (100, 1500, 250)):
        img += (f * np.exp(-((xx - x) ** 2 + (yy - y) ** 2) / 4))[:, :, None]
    folder = str(tmp_path / "kep")
    os.makedirs(folder)
    z.save_linear(folder, img, np.ones((H, W), np.float32), np.ones(3), 3.3)
    monkeypatch.setattr(tarolo, "FOLDER", None)
    calls = []
    real = z.components
    monkeypatch.setattr(z, "components", lambda *a: calls.append(1) or real(*a))
    return folder, tmp_path, calls


LOOK = {**z.DEFAULT, "zaj": .6, "szin": .8, "eles": .5, "hdr": .3, "csillag": .4, "hatter": 1, "telit": 1.3}


def render(folder, p):
    return z.render(*z.load_linear(folder), p)


def test_masodszorra_csak_kever_es_a_kep_ugyanaz(pic, monkeypatch):
    folder, tmp, calls = pic
    moved = {**LOOK, "zaj": .9, "eles": .2, "csillag": .1, "kiemel": .5, "vbal": .1}
    plain = [render(folder, p) for p in (LOOK, moved)]
    layers = z.layers(*z.load_linear(folder), LOOK)[:3]
    monkeypatch.setattr(tarolo, "FOLDER", str(tmp / "tar"))
    calls.clear()
    assert (render(folder, LOOK) == plain[0]).all() and len(calls) == 2
    assert (render(folder, LOOK) == plain[0]).all() and (render(folder, moved) == plain[1]).all()  # más csúszkaállás is
    for a, b in zip(z.layers(*z.load_linear(folder), LOOK), layers):  # a TIFF és a PSD is ebből készül
        assert (a == b).all()
    assert len(calls) == 2
    assert z.is_default(z.DEFAULT) and (render(folder, z.DEFAULT) == render(folder, z.DEFAULT)).all()


def test_ujra_szamol_ha_kell(pic, monkeypatch):
    folder, tmp, calls = pic
    monkeypatch.setattr(tarolo, "FOLDER", str(tmp / "tar"))
    n = lambda p: (calls.clear(), render(folder, p), len(calls))[2]
    assert n(LOOK) == 2 and n(LOOK) == 0
    assert n({**LOOK, "hatter": 0}) == 2 and n(LOOK) == 0  # másik háttér külön tárolódik
    assert n({**LOOK, "porsav": .5}) == 2  # eddig nem számolt rész kell hozzá
    assert n(LOOK) == 0 and n({**LOOK, "porsav": .2}) == 0  # és onnantól mindkettőhöz jó
    monkeypatch.setattr(tarolo, "PROGRAM", "ujabb valtozat")
    assert n(LOOK) == 2 and n(LOOK) == 0
    f = os.path.join(folder, "linearis.npy")
    os.utime(f, (1, 1))  # új mesterkép
    assert n(LOOK) == 2


def test_serult_vagy_betelt_tarolo_nem_rontja_el(pic, monkeypatch):
    folder, tmp, calls = pic
    good = render(folder, LOOK)
    monkeypatch.setattr(tarolo, "FOLDER", str(tmp / "tar"))
    render(folder, LOOK)
    one = next(os.scandir(tmp / "tar")).path
    with open(os.path.join(one, "1.npz"), "r+b") as f:
        f.truncate(5000)
    assert (render(folder, LOOK) == good).all() and not os.listdir(tmp / "tar")
    calls.clear()
    assert (render(folder, LOOK) == good).all() and (render(folder, LOOK) == good).all() and len(calls) == 2  # újra teljes
    monkeypatch.setattr(tarolo, "SPARE", 10 ** 18)  # nincs elég hely
    calls.clear()
    assert (render(folder, {**LOOK, "hatter": 0}) != 0).any() and (render(folder, LOOK) == good).all()
    assert len(os.listdir(tmp / "tar")) == 1 and not [n for n in os.listdir(tmp / "tar") if n.endswith(".tmp")]


def test_a_regit_torli(pic, monkeypatch):
    folder, tmp, calls = pic
    monkeypatch.setattr(tarolo, "FOLDER", str(tmp / "tar"))
    render(folder, LOOK)
    size = sum(f.stat().st_size for f in os.scandir(next(os.scandir(tmp / "tar")).path))
    monkeypatch.setattr(tarolo, "LIMIT", int(2.5 * size))
    for h in (0, 1, 2):
        for d in os.scandir(tmp / "tar"):
            t = os.stat(os.path.join(d.path, "kesz.json")).st_mtime - 100
            os.utime(os.path.join(d.path, "kesz.json"), (t, t))
        render(folder, {**LOOK, "hatter": h, "paletta": h})
    assert len(os.listdir(tmp / "tar")) == 2


def test_szerkesztes_kozben_nem_tarol(pic, monkeypatch):
    folder, tmp, calls = pic
    monkeypatch.setattr(tarolo, "FOLDER", str(tmp / "tar"))
    code, meta = z.load_linear(folder)
    mini, m, k = z.small(code, meta, 500)
    z.develop(mini, m, LOOK)
    assert k < 1 and not os.path.exists(tmp / "tar")
