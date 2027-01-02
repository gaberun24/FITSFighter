"""Kisbolygóvideó: a mozgó pont ott van-e, ahol a karika, a halvány is kivehető-e, és lejátszható-e a kész fájl."""
import json
from datetime import datetime, timedelta

import cv2
import numpy as np

from fitsfighter import kisbolygo as kb, mozgokep as mk, platesolve

WCS = dict(crval=[180., 40.], crpix=[200., 150.], cd=[[-6.6e-4, 0], [0, 6.6e-4]])
W, H, FWHM = 400, 300, 3.0


def dots(points, shape):
    yy, xx = np.mgrid[0:shape[0], 0:shape[1]]
    s = FWHM / 2.3548
    return sum(f / (2 * np.pi * s * s) * np.exp(-((xx - x) ** 2 + (yy - y) ** 2) / (2 * s * s)) for x, y, f in points)


def scene(flux, bayer="GRBG", cut=None):
    """Három óra képei, ferdén mozgó ponttal. cut: ettől a képtől az érzékelő jobb széle a pont környékére ér."""
    start, r = datetime(2025, 2, 5), np.random.default_rng(3)
    hours = [3 * i / 71 for i in range(72)]
    way = lambda u: (190 + 9 * u, 150 - 4 * u)
    t0 = kb.hours(dict(ido=start.isoformat(), exp=10))
    ends = [way(u) for u in (0, 1.5, 3)]
    ra, dec = platesolve.to_sky(WCS, *(np.array(v) for v in zip(*ends)))
    q = dict(nap="2025-02-04", ido=[t0, t0 + 1.5, t0 + 3], ut=[[float(a), float(b)] for a, b in zip(ra, dec)])
    rows = [dict(ido=(start + timedelta(hours=u)).isoformat(), exp=10, ejszaka="2025-02-04", eszkoz="a", szel=W, mag=H, bayer=bayer, szuro="", hatter=500, zaj=20, atlatszo=1, fwhm=FWHM,
                 h=json.dumps([[1, 0, (-150 if cut and i >= cut else 0) + i % 3], [0, 1, 0], [0, 0, 1]])) for i, u in enumerate(hours)]
    grid = kb.Grid(WCS, WCS, (W, H), 1, FWHM, step=1)
    s = mk.Scene(grid, q, FWHM)
    fixed = [(150, 120, 9e3), (230, 190, 4e3), (215, 110, 2e4), (160, 185, 6e3)]
    assert mk.lots(rows[:0], [q]) == []
    for lot in mk.lots(rows + [dict(rows[5], eszkoz="b")], [q]):  # a másik távcső egyetlen képe nem keveredik közé
        for row in lot:
            dx = json.loads(row["h"])[0][2]
            u = kb.hours(row) - t0
            img = dots([(x - dx, y, f) for x, y, f in [*fixed, (*way(u), flux)]], (H, W)) + r.normal(500, 20, (H, W))
            s.add(np.clip(img, 0, 65535).astype(np.uint16), row)
        s.close(float(np.mean([kb.hours(v) for v in lot])))
    return s, lambda t: ((way(t - t0)[0] - s.corner[0]) * s.f, (way(t - t0)[1] - s.corner[1]) * s.f)


def contrast(img, x, y):
    """Mennyivel világosabb a hely a környékénél, a környék szórásában."""
    yy, xx = np.mgrid[0:img.shape[0], 0:img.shape[1]]
    d, g = np.hypot(xx - x, yy - y), img.mean(2)
    return (g[d < 1.6].mean() - g[(d > 6) & (d < 14)].mean()) / g[(d > 6) & (d < 14)].std()


def test_a_fenyes_egy_lepesben_is_latszik():
    s, true = scene(2500)
    img, took = s.frames()
    assert len(img) == mk.STEPS and took == 1 and img.dtype == np.uint8
    assert all(np.hypot(*(np.array(p) - true(t))) < .5 for p, t in zip(zip(*s.at(s.t)), s.t))
    c = [contrast(a, *true(t)) for a, t in zip(img, s.t)]
    assert np.mean(np.array(c) > 2.5) > .9
    assert contrast(img[0], *true(s.t[-1])) < 2 and contrast(img[-1], *true(s.t[0])) < 2  # ahol majd lesz, vagy már volt, ott nincs


def test_a_halvany_tobb_lepesbol_all_ossze():
    s, true = scene(260)
    img, took = s.frames()
    assert took > 6
    assert np.mean(np.array([contrast(a, *true(t)) for a, t in zip(img, s.t)]) > 2) > .8
    assert contrast(img[0], *true(s.t[-1])) < 2


def test_a_kep_szele_nem_fekete_es_a_fekete_feher_is_megy():
    s, true = scene(2500, cut=50)  # az éjszaka végén az érzékelő széle átvágja a kivágást
    img, _ = s.frames()
    gone = s.weight[-1] == 0
    assert gone.mean() > .1 and img[-1][gone].mean() > .4 * img[-1][~gone].mean()
    s, true = scene(2500, bayer="MONO")
    img, took = s.frames()
    assert took == 1 and contrast(img[20], *true(s.t[20])) > 2.5 and np.ptp(img[20].astype(int), axis=2).max() <= 1


def test_mp4(tmp_path):
    s, true = scene(2500)
    info = s.save(str(tmp_path / "k.npz"))
    assert info["fajl"] == "k.npz" and info["lepes"] == mk.STEPS and info["boritek"].startswith("data:image/jpeg")
    mk.film(str(tmp_path / "k.npz"), str(tmp_path / "k.mp4"), "99 Próba kisbolygó", "hu", 60)
    data = (tmp_path / "k.mp4").read_bytes()
    assert data[4:8] == b"ftyp" and b"avc1" in data and data.index(b"moov") < data.index(b"mdat")  # letöltés közben is elindul
    v, n, first, again = cv2.VideoCapture(str(tmp_path / "k.mp4")), 0, None, None
    loop = None
    while True:
        ok, f = v.read()
        if not ok:
            break
        first = f if n == 0 else first
        loop = loop or round(v.get(cv2.CAP_PROP_FRAME_COUNT) / 3)
        again = f if n == loop else again
        n += 1
    assert f is None or f.shape == (1080, 1080, 3)
    assert n == 3 * loop and v.get(cv2.CAP_PROP_FPS) == 30 and 10 < n / 30 < 25
    assert np.abs(first.astype(int) - again).max() == 0  # az ismétlés ugyanaz
    k = 1080 / s.n
    x, y = ((a + .5) * k for a in true(s.t[0]))
    ring = first[int(y) - 2:int(y) + 3, int(x + 2.6 * s.fwhm * k) - 3:int(x + 2.6 * s.fwhm * k) + 4].reshape(-1, 3).max(0)
    assert ring[2] > 200 and ring[1] > 150  # a sárga karika a pont körül


def test_hibat_jelez_ha_nem_irhato(tmp_path):
    import pytest
    with pytest.raises(RuntimeError, match="írása nem sikerült"):
        mk.encode(str(tmp_path / "nincs" / "x.mp4"), ((np.zeros((64, 64, 3), np.uint8), 2) for _ in range(40)), (64, 64))
