"""Fénygörbe: pontos-e a mérés, kiesik-e belőle a felhő és a takarás, megtalálja-e a változó csillagot, és nem jelez-e tévesen."""
import json
from datetime import datetime, timedelta

import numpy as np
import pytest
from fastapi.testclient import TestClient

from fitsfighter import db, fenygorbe as fg, platesolve, web, worker
from test_server import H1, drain, env  # noqa: F401
import synth

WCS = dict(crval=[180., 40.], crpix=[540., 960.], cd=[[-6.6e-4, 0], [0, 6.6e-4]])
SIZE = (1080, 1920)


def image(stars, shape=(300, 260), fwhm=3.0, sky=500.0):
    yy, xx = np.mgrid[0:shape[0], 0:shape[1]]
    s = fwhm / 2.3548
    return sky + sum(f / (2 * np.pi * s * s) * np.exp(-((xx - x) ** 2 + (yy - y) ** 2) / (2 * s * s)) for x, y, f in stars)


@pytest.mark.parametrize("bayer", ["GRBG", "RGGB", "MONO"])
def test_a_fenyt_jol_meri(bayer):
    stars = [(60.0, 70.0, 1e5), (120.5, 90.3, 4e4), (200.2, 150.8, 1e5), (90.7, 220.1, 2e4)]
    m = fg.Meter(np.array([q[:2] for q in stars] + [(5., 5.)]), 3.0)
    row = dict(h=json.dumps([[1, 0, 4.0], [0, 1, -2.0], [0, 0, 1]]), bayer=bayer, exp=10)  # a kép 4 és 2 képponttal arrébb áll
    light, peak, xy = m.measure(image([(x - 4, y + 2, f) for x, y, f in stars]).astype(np.uint16), row)
    assert np.allclose(light[:4, 2] * 10, [q[2] for q in stars], rtol=.015) and np.isnan(light[4]).all()
    assert np.allclose(light[:4, 0] / light[:4, 2], light[0, 0] / light[0, 2], rtol=.02)  # a hely törtrésze nem számít
    assert np.allclose(xy[0], (56, 72)) and peak[0] > 5000


def night(n=150, stars=160, hours=3.0, seed=1, dip=None, cover=None, cloud=None, day=5, device="a", turn=40):
    """Egy éjszaka mérései képek nélkül: levegő, ferde fátyol, az érzékelő sötét széle, lassan elforduló látómező, fotonzaj."""
    r, q = np.random.default_rng(seed), np.random.default_rng(99)
    pos, mag = np.c_[q.uniform(150, 930, stars), q.uniform(200, 1700, stars)], np.sort(q.uniform(9.5, 14, stars))
    flux, t = 10 ** (.4 * (20 - mag)), np.linspace(0, hours, n)
    rows = [dict(ido=(datetime(2025, 2, day, 20) + timedelta(hours=float(u))).isoformat(), exp=10, ejszaka=f"2025-02-{day:02d}", eszkoz=device) for u in t]
    F, P, XY = np.zeros((n, stars, 3), np.float32), np.zeros((n, stars), np.float32), np.zeros((n, stars, 2), np.float32)
    for i, u in enumerate(t):
        a = np.radians(turn * (u / hours - .5) / 2)
        xy = (pos - (540, 960)) @ np.array([[np.cos(a), -np.sin(a)], [np.sin(a), np.cos(a)]]) * .9 + (540, 960) + r.normal(0, 3, 2)
        s = xy / SIZE * 2 - 1
        f = flux * 10 ** (-.4 * (.25 * np.cos(u) + .03 * u * s[:, 1])) * (1 - .12 * (s ** 2).sum(1) ** 1.5)
        if dip:
            f[dip[0]] *= 1 - dip[1] * max(0, 1 - abs(u - dip[2]) / .9)
        if cloud and i in cloud:
            f = f * .2
        if cover and i >= cover:
            f = np.where(xy[:, 0] > 1000 - 40 * (i - cover), f * .4, f)
        light = np.stack([f * k for k in (.75, .93, 1.)], 1)
        noise = np.sqrt(light * 6 + 2e4 * np.array([.3, .6, 1.2]))
        F[i], XY[i], P[i] = light + noise * r.normal(0, 1, (stars, 1)), xy, f / 9 + 500
    return rows, F, P, XY, pos, mag


def lonely(pos, first=20):
    """Egy csillag, amelyiknek nincs közeli szomszédja."""
    return next(i for i in range(first, len(pos)) if np.sort(np.hypot(*(pos - pos[i]).T))[1] > 30)


def finish(*nights):
    got = []
    for rows, F, P, XY, pos, mag in nights:
        got.append((rows, fg.even(F, P, XY, SIZE)))
    ra, dec = platesolve.to_sky(WCS, pos[:, 0], pos[:, 1])
    return fg.finish(got, ra, dec, np.c_[ra, dec, mag, mag * 0][mag < 11.5], 3 * 2.37 / 3600)


def test_a_valtozo_csillag_es_csak_az():
    star = lonely(night(n=2)[4])
    tab, out = finish(night(dip=(star, .1, 1.6)))
    assert [q["n"] for q in out["valtozo"]] == [star] and .05 < out["valtozo"][0]["hullam"] < .13 and out["nulla"]
    assert abs(out["valtozo"][0]["mag"] - night(n=2)[5][star]) < .12  # a katalógushoz igazított fényesség
    T, _, A, E, _ = tab.bins(10, [star, lonely(night(n=2)[4], star + 1)])
    u = (T - T[0]) + 5 / 60
    assert abs(np.interp(1.6, u, A[:, 0]) / np.median(A[:4, 0]) - .9) < .025  # a mélysége jó, a közelben lévők nem halványultak vele
    assert np.nanstd(A[:, 1]) < .012 and out["szoras"] < .012
    assert finish(night(seed=7))[1]["valtozo"] == [] and finish(night(seed=8, turn=0))[1]["valtozo"] == []


def test_felho_es_takaras_nem_valtozas():
    rows, F, P, XY, pos, mag = night(cover=135, cloud={40, 41, 42, 90}, seed=3)
    got = fg.even(F, P, XY, SIZE)
    assert got["bad"][[40, 41, 42, 90]].all() and got["bad"][140:].all() and got["bad"][:130].sum() < 8
    assert finish((rows, F, P, XY, pos, mag))[1]["valtozo"] == []


def test_beegett_csillag_nem_merheto():
    rows, F, P, XY, pos, mag = night()
    P[:, :2] = 65535
    P[:20, 5] = 65535  # csak néhány képen ég be: a többi jó
    tab, out = finish((rows, F, P, XY, pos, mag))
    assert tab.beegett[:2].all() and not tab.beegett[2:].any() and np.isnan(tab.mag[:2]).all()
    assert np.isnan(tab.arany[:20, 5]).all() and np.isfinite(tab.arany[30:, 5]).mean() > .9


def test_tobb_ejszaka_es_tavcso(tmp_path):
    a, b = night(n=90, hours=1.5), night(n=60, hours=1.0, day=9, seed=4, device="b")
    b = (b[0], b[1] * 3, *b[2:])  # a másik távcső háromszor annyi fényt gyűjt: a saját szintjén megy
    tab, out = finish(a, b)
    assert out["ejszaka"] == 2 and out["kep"] == 150 and abs(out["ora"] - 2.5) < .11 and out["valtozo"] == []
    tab.save(str(tmp_path))
    tab = fg.Table.open(str(tmp_path))
    g = tab.curve(20, 10)
    assert {q[1] for q in g["pont"]} == {0, 1} and len(g["szomszed"]) == 6 and all(3 <= q[4] <= 13 for q in g["pont"])
    means = [np.mean([q[2] for q in g["pont"] if q[1] == n]) for n in (0, 1)]
    assert abs(means[0] - means[1]) < .02
    assert tab.minutes(5) <= tab.minutes(150) and len(tab.curve(5, 0)["pont"]) > 130


def test_keves_kep_vagy_csillag():
    row = lambda i, **k: dict(dict(eszkoz="a", szel=10, mag=20, szuro="", i=i), **k)
    assert fg.sets([row(i) for i in range(19)]) == [] and [len(q) for q in fg.sets([row(i) for i in range(20)] + [row(i, eszkoz="b") for i in range(30)] + [row(1, szuro="Ha")])] == [30, 20]
    rows, F, P, XY, _, _ = night(n=30, stars=4)
    assert fg.even(F, P, XY, SIZE) is None


def test_gombnyomasra_mer(env, monkeypatch):  # noqa: F811
    (env.raw / "este").mkdir()
    xy, flux, color = synth.sky()
    inside = (xy > 90).all(1) & (xy[:, 0] < 610) & (xy[:, 1] < 810) & (np.sort(np.hypot(*(xy[:, None] - xy[None]).transpose(2, 0, 1)), 1)[:, 1] > 25) & (flux > 3e4) & (flux < 9e4)
    star = int(np.nonzero(inside)[0][0])
    for i in range(26):
        now = flux.copy()
        now[star] *= 1 - .35 * i / 25  # egyenletesen halványodik
        cfa, _ = synth.frame((xy, now, color), rot=np.radians(.05 * i), shift=(i % 5, -(i % 3)), seed=i)
        synth.save(env.raw / "este" / f"Light_M 51_10.0s_IRCUT_{i:03d}.fit", cfa, OBJECT="M 51", EXPTIME=10.0, **{"DATE-OBS": f"2025-04-03T20:{2 * i:02d}:00"}, RA=202.47, DEC=47.2)
    w = worker.Worker(env)
    drain(w)
    c, url = TestClient(web.create(env), headers=H1), "/api/projekt/m-51-ircut"
    assert c.post(url + "/fenygorbe").status_code == 409  # amíg nem tudni, hova néz a kép
    w.con.execute("UPDATE projektek SET wcs=?, wcs_kep=wcs_kep", (json.dumps(WCS | dict(rms=.3, db=50)),))
    size = json.loads(w.con.execute("SELECT meret FROM projektek").fetchone()[0])
    code, _ = worker.szerkeszto.load_linear(str(env.cache / "m-51-ircut"))
    assert code.shape[1::-1] == tuple(size)
    w.con.execute("UPDATE projektek SET wcs_kep=wcs")
    d = lambda: c.get(url).json()["fenygorbe"]
    assert d()["lehet"] and not d()["keres"] and c.get(url + "/fenygorbe").status_code == 404
    c.post(url + "/fenygorbe")
    assert d()["keres"] and c.delete(url + "/fenygorbe").status_code == 200 and not d()["keres"]
    c.post(url + "/fenygorbe")
    drain(w)
    got = d()
    assert not got["keres"] and "hiba" not in got and got["kep"] == 26 and got["csillag"] > 20 and not got["regi"] and db.get(w.con, fg.key(1)) is None
    found = c.get(url + "/fenygorbe").json()["csillag"]
    fade = []
    for n, *_ in found[:60]:
        p = c.get(f"{url}/fenygorbe/{n}?perc=10").json()["pont"]
        if len(p) > 3 and max(q[3] for q in p) < .05:
            fade.append((p[-1][2] - p[0][2], n))
    drop = sorted(fade)
    assert .25 < drop[-1][0] < .6 and abs(drop[-2][0]) < .15 and len(fade) > 15  # csak az az egy halványodott
    one = c.get(f"{url}/fenygorbe/{drop[-1][1]}").json()
    assert one["perc"] in fg.STEPS and len(one["napok"]) == 1 and one["szomszed"] and c.get(url + "/fenygorbe/99999").status_code == 404 and c.get(url + "/fenygorbe/0?perc=61").status_code == 422
    monkeypatch.setattr(worker.Worker, "raw_frames", lambda self, rows: ((r, None) for r in rows))  # közben eltűntek a nyers képek
    c.post(url + "/fenygorbe")
    drain(w)
    assert "nem érhetők el" in d()["hiba"]
