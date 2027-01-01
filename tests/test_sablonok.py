"""Sablonok: felismeri-e a program a célpontot, és ahhoz való kezdőbeállítást ad-e."""
import numpy as np
import pytest

from fitsfighter import egitestek, objektumok, sablonok, szerkeszto as z

SEEN = dict(hdr=.4, feny=.3, tipp=None)


def frame(ra, dec, minutes=(43, 77), scale=3.0):
    """Egy kép égi helye: a közepe, a mérete ívpercben és a mérete pixelben."""
    w, h = (round(v * 60 / scale) for v in minutes)
    step = scale / 3600
    return dict(crval=[ra, dec], crpix=[(w - 1) / 2, (h - 1) / 2], cd=[[-step, 0], [0, step]]), (w, h)


def test_katalogus():
    rows = egitestek.rows()
    assert len(rows) > 12000 and {q[1] for q in rows} == set(sablonok.NAMES) and all(0 <= q[2] < 360 and abs(q[3]) <= 90 for q in rows)
    assert egitestek.named("NGC 5194") is egitestek.named("M 51") and egitestek.named("M 51")[1] == "galaxis"
    assert egitestek.named("M 45")[1] == "kekkod" and egitestek.named("IC 2118")[0][0] == "NGC 1909" and egitestek.named("NGC 99999") is None
    # a rövid lista minden megszokott célpontja ugyanott van a nagy katalógusban is
    for names in objektumok.FAJTA.values():
        for n in names.split(", "):
            ra, dec = next((q[1], q[2]) for q in objektumok.LIST if q[0] == n)
            q = egitestek.named(n)
            assert q and sablonok._away(q[2], q[3], ra, dec) < .7, n


def test_minden_messier_felismerheto_nev_nelkul():
    """Csak az égi helyből: egy Seestar méretű kép közepén lévő Messier-objektum fajtája."""
    wrong = []
    for names, kind, ra, dec, _ in egitestek.rows():
        if names[0].startswith("M "):
            got = sablonok.recognise("Projekt", *frame(ra, dec))
            if not got or got["fajta"] != kind:
                wrong.append(names[0])
    assert wrong in ([], ["M 21"])  # az M 21 mellett ott a nagyobb Trifid-köd, az a kép témája


def test_felismeres():
    r = sablonok.recognise
    assert r("V569 Monocerotis", *frame(106.22, -11.08, (105, 133))) == dict(nev="IC 2177", fajta="voroskod")  # a projekt neve egy csillag, a képen a Sirály-köd van
    assert r("M 110", *frame(10.6, 41.4)) == dict(nev="M 110", fajta="galaxis")  # amit a projekt neve mond, az a téma, ha rajta van a képen
    assert r("M 13", *frame(83.82, -5.39))["nev"] == "M 42"  # ha nincs rajta, akkor az ég dönt
    assert r("Androméda-galaxis")["nev"] == "M 31" and r("Új projekt") is None
    assert r("valami", None, None, 322.5, 12.2) == dict(nev="M 15", fajta="gombhalmaz")
    empty = [q for q in ((45 + 7 * i, 75.0) for i in range(20)) if r("x", *frame(*q, (20, 20))) is None]
    assert empty  # van olyan hely, ahol nincs említésre méltó
    # a nulla óra két oldala szomszédos
    q = egitestek.named("NGC 7814")
    assert q and r("x", *frame((q[2] + 359.8) % 360, q[3]))["nev"] == "NGC 7814"


def test_celpont_keresese_a_nagy_katalogusban():
    assert objektumok.find("ngc1333")[0] == "NGC 1333" and objektumok.find("Sirály-köd")[0] == "IC 2177" and objektumok.find("szív")[0] == "IC 1805"
    assert objektumok.find("NGC 1976")[0] == "M 42" and objektumok.find("C 9") is None and objektumok.find("NGC 99999") is None


@pytest.mark.parametrize("dual", (False, True))
def test_kezdobeallitasok(dual):
    for kind in sablonok.NAMES:
        for light in (.2, .5, .95):
            p = sablonok.look(kind, dict(SEEN, feny=light), dual)
            assert set(p) <= set(z.DEFAULT) and not z.neural({**z.DEFAULT, **p})  # neurális hálót sablon soha nem kapcsol be
            assert all(0 <= v <= 1 for k, v in p.items() if k not in ("telit", "cstelit")) and 1 < p["telit"] < 2.5 and not z.redrawn(p)
            if "halmaz" in kind:
                assert not any(p.get(k) for k in ("eles", "csillag", "porsav", "kiemel", "kulon"))
            if "kod" in kind:
                assert not p.get("sima")  # az egyszínű háttér elvinné a halvány ködöt
            assert not dual or not p.get("folt") and not p.get("zoldki")
    faint, bright = (sablonok.look("voroskod", dict(SEEN, feny=f)) for f in (.25, .9))
    assert faint["kiemel"] > bright["kiemel"] and faint["eles"] < bright["eles"]


def scene(kind):
    """Előkészített részek kicsiben: csillagtalan réteg és csillagréteg."""
    rng = np.random.default_rng(3)
    a, s = np.full((380, 300, 3), .2, np.float32) + rng.normal(0, .004, (380, 300, 3)).astype(np.float32), np.zeros((380, 300, 3), np.float32)
    y, x = np.mgrid[:380, :300]
    r = np.hypot(y - 190, x - 150)
    dots = lambda n, spread: [s.__setitem__((slice(v, v + 2), slice(u, u + 2)), .6) for v, u in np.clip(rng.normal((190, 150), spread, (n, 2)), 2, 290).astype(int)]
    for v, u in zip(rng.integers(0, 378, 40), rng.integers(0, 298, 40)):
        s[v:v + 2, u:u + 2] = .6
    if kind == "voroskod":
        a += (np.exp(-(r / 40) ** 2)[:, :, None] * np.float32([.5, .2, .2])).astype(np.float32)
    elif kind == "kekkod":
        a += (np.exp(-(r / 40) ** 2)[:, :, None] * np.float32([.15, .2, .5])).astype(np.float32)
    elif kind in ("galaxis", "gombhalmaz"):
        a += (np.exp(-(r / 25) ** 2) * .7)[:, :, None].astype(np.float32)
    elif kind == "nyilthalmaz":
        a += (np.exp(-(r / 40) ** 2) * .2)[:, :, None].astype(np.float32)
    if kind == "gombhalmaz":
        dots(150, 20)
    if kind == "nyilthalmaz":
        dots(120, 30)
    return dict(a=a, s=s, empty=np.zeros((380, 300), bool))


@pytest.mark.parametrize("kind", [*sablonok.NAMES, None])
def test_tipp_a_kep_fenyeibol(kind):
    c = scene(kind)
    got = sablonok.measure(c, .3)
    assert got["tipp"] == kind and got["hdr"] == .3 and 0 < got["feny"] <= 1
    assert abs(float(np.median(c["a"])) - .2) < .01  # a mérés nem rontja el az előkészített képet
