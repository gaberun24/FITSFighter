"""Forró pixelek sötétkép nélkül: az illesztés a csillagokra álljon, ne az érzékelő hibáira, és valódi csillag ne vesszen el."""
import numpy as np
import pytest
import synth

from fitsfighter import align, stars, worker
from test_server import SKY, drain, env, master, rows  # noqa: F401

SIZE = (900, 700)


def warm(cfa, count, seed=3, top=25000):
    """Ugyanazok a forró pixelek minden képen."""
    g = np.random.default_rng(seed)
    out = cfa.astype(np.int64)
    np.add.at(out, (g.integers(0, cfa.shape[0], count), g.integers(0, cfa.shape[1], count)), g.integers(top // 20, top, count))
    return np.clip(out, 0, 65535).astype(np.uint16)


@pytest.mark.parametrize("pattern", ("GRBG", "MONO"))
@pytest.mark.parametrize("count", (0, 700, 6000))
def test_az_illesztes_a_csillagokra_all(pattern, count):
    found = []
    for i, shift in enumerate(((0, 0), (9, -6))):
        cfa, H = synth.frame(SKY, SIZE, rot=.004 * i, shift=shift, seed=i, pattern=pattern)
        found.append((stars.detect(warm(cfa, count))[0], H))
    (a, A), (b, B) = found
    got = align.solve(a, b)
    want = np.linalg.inv(A) @ B
    p = np.float64([[100, 100], [600, 150], [350, 800]])
    assert np.hypot(*(align.apply(got[0], p) - align.apply(want, p)).T).max() < .3
    assert abs(stars.typical_fwhm(a) - stars.typical_fwhm(stars.detect(synth.frame(SKY, SIZE, pattern=pattern)[0])[0])) < .15


@pytest.mark.parametrize("fwhm", (1.2, 1.6, 2.6))
def test_a_kis_csillagok_megmaradnak(fwhm, monkeypatch):
    cfa, _ = synth.frame(SKY, SIZE, fwhm=fwhm)
    new = stars.detect(cfa)[0]
    monkeypatch.setattr(stars, "cool", lambda q: q)
    old = stars.detect(cfa)[0]
    i, _ = align.nearest(old, new, .5)
    assert len(i) >= .99 * len(old)


def test_a_kep_tobbi_resze_erintetlen():
    cfa, _ = synth.frame(SKY, SIZE)
    hot = warm(cfa, 300)
    out = stars.cool(hot)
    assert out.dtype == cfa.dtype and out is not hot and (out != cfa).mean() < 1e-3  # a forró pixelek eltűntek, más nem változott
    keep = hot == cfa
    assert (out[keep] != cfa[keep]).sum() < 15
    f = stars.cool(hot.astype(np.float32))
    assert f.dtype == np.float32 and np.abs(f - out).max() <= 1
    assert np.array_equal(stars.cool(np.zeros((40, 50), np.uint16)), np.zeros((40, 50), np.uint16))


def test_teljes_stackeles_meleg_erzekelovel(env):
    """Elcsúszó képek, 1500 állandó forró pixel, nincs sötétkép: a csillagok a stackben kicsik maradnak."""
    (env.raw / "este").mkdir()
    for i in range(8):
        cfa, _ = synth.frame(SKY, SIZE, shift=(4 * i, 3 * i), seed=i)
        synth.save(env.raw / "este" / f"k_{i}.fit", warm(cfa, 1500), **{"DATE-OBS": f"2025-04-03T21:{i:02d}:00", "OBJECT": "M 51", "EXPTIME": 10.0, "IMAGETYP": "Light", "RA": 202.47, "DEC": 47.2})
    w = worker.Worker(env)
    drain(w)
    slug, count = rows(w, "SELECT slug, kesz_db FROM projektek")[0]
    assert count == 8
    img = master(env, slug)[1][1]
    found = stars.detect((img * 60000).astype(np.float32))[0]
    assert len(found) > 40 and 2 < stars.typical_fwhm(found) < 4


def light(img, xy, r=4):
    """A csillagok fénye a saját hátterükhöz képest."""
    yy, xx = np.mgrid[-8:9, -8:9]
    d, out = np.hypot(xx, yy), []
    for x, y in np.round(xy).astype(int):
        q = img[y - 8:y + 9, x - 8:x + 9].astype(float)
        out.append((q - np.median(q[d > 6]))[d <= r].sum())
    return np.array(out)


@pytest.mark.parametrize("fwhm", (1.6, 2.2, 2.9, 4.0))
@pytest.mark.parametrize("pattern", ("GRBG", "MONO"))
def test_a_csillagok_fenye_megmarad(fwhm, pattern):
    """Az összeadás előtti szűrő korábban a közepes csillagok közepét is lecsípte; a valódi képeken a fényük 5-10%-a veszett el."""
    sky = synth.sky(200, SIZE, seed=4)
    sky = sky[0], np.linspace(2e3, 9e4, 200), sky[2]
    cfa, H = synth.frame(sky, SIZE, fwhm=fwhm, pattern=pattern)
    at = align.apply(np.linalg.inv(H), sky[0])
    at = at[(at > 12).all(1) & (at[:, 0] < SIZE[1] - 13) & (at[:, 1] < SIZE[0] - 13)]
    before, after = light(cfa, at), light(stars.cool(cfa), at)
    assert len(at) > 60 and np.median(np.abs(1 - after / before)) == 0 and (after / before < .97).mean() < .02
    hot = warm(cfa, 1500)  # meleg érzékelőn a forró képpontok eltűnnek, a csillagok itt is megmaradnak
    fixed = stars.cool(hot)
    lone = hot.astype(int) - cfa > 3000
    assert (np.abs(fixed.astype(int) - cfa)[lone] < 1500).mean() > .9
    assert (light(fixed, at) / before < .9).mean() < .04
