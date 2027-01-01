import numpy as np
import pytest

from fitsfighter import katalogus, platesolve


def sky(ra0, dec0, n=5000, r=4.0, seed=1):
    g = np.random.default_rng(seed)
    x, y = g.uniform(-r, r, (2, n))
    ra, dec = katalogus.unproject(x, y, ra0, dec0)
    v = np.clip(12.2 - g.exponential(1.1, n), 4, 12.2)
    return katalogus.Catalog(katalogus.pack(ra, dec, g.normal(0, 20, n), g.normal(0, 20, n), v, g.normal(.7, .4, n)))


def picture(cat, ra, dec, scale, rot, mirror=False, size=(1080, 1920), seed=2, year=2025.3, lost=0.2, extra=150):
    g = np.random.default_rng(seed)
    q, r = scale / 3600, np.radians(rot)
    east = 1 if mirror else -1
    cd = np.array([[east * np.cos(r), -np.sin(r)], [-east * np.sin(r), -np.cos(r)]]) * q
    w = dict(crval=[ra, dec], crpix=[size[0] / 2, size[1] / 2], cd=cd.tolist())
    s = cat.cone(ra, dec, 1.4, year)
    x, y, _ = platesolve.to_pixel(w, s[:, 0], s[:, 1])
    ok = (x > 5) & (y > 5) & (x < size[0] - 5) & (y < size[1] - 5) & (g.random(len(x)) > lost)
    seen = np.c_[x[ok] + g.normal(0, .25, ok.sum()), y[ok] + g.normal(0, .25, ok.sum()), 10 ** (-.4 * (s[ok, 2] + g.normal(0, .3, ok.sum()) - 20))]
    faint = np.c_[g.uniform(0, size[0], extra), g.uniform(0, size[1], extra), 10 ** (-.4 * (g.uniform(11.5, 14, extra) - 20))]
    return w, np.r_[seen, faint]


@pytest.mark.parametrize("ra,dec,rot,mirror,err", [(202.47, 47.2, 0, False, 1.0), (10.7, 41.3, 133, False, 1.021), (83.8, -5.4, -75, True, .985), (0.05, 20, 200, False, 1.0), (37.9, 88.6, 20, False, 1.01)])
def test_megoldas(ra, dec, rot, mirror, err):
    cat = sky(ra, dec)
    true, s = picture(cat, ra, dec, 2.39 * err, rot, mirror)
    off_ra, off_dec = katalogus.unproject(.25, -.3, ra, dec)  # a fejléc iránya csak hozzávetőleges
    w = platesolve.solve(s, float(off_ra), float(off_dec), 2.39, cat, 2025.3)
    assert w and w["db"] >= 12 and w["rms"] < 1.5
    for x, y in [(540, 960), (0, 0), (1079, 1919), (1079, 0)]:
        a, b = platesolve.to_sky(true, x, y), platesolve.to_sky(w, x, y)
        dx, dy, _ = katalogus.project(b[0], b[1], *a)
        assert np.hypot(dx, dy) * 3600 < 1.5


@pytest.mark.parametrize("k", [0, 1, 2])
def test_rossz_helyen_nem_ad_hamis_megoldast(k):
    _, s = picture(sky(100, 30, seed=6), 100, 30, 2.39, 40 * k, seed=10 + k)
    assert platesolve.solve(s, 100, 30, 2.39, sky(100, 30, seed=5), 2025.3) is None


def test_szabvanyos_fits_koordinatak():
    from astropy.io.fits import Header
    from astropy.wcs import WCS
    cat = sky(202.47, 47.2)
    w, _ = picture(cat, 202.47, 47.2, 2.39, 33)
    for v in (w, platesolve.shift(w, 101, 57, 2)):
        h = Header()
        for k, x in platesolve.cards(v):
            h[k] = x
        got = WCS(h).all_pix2world([[10, 20], [900, 1500]], 0)
        mine = np.c_[platesolve.to_sky(v, np.array([10, 900]), np.array([20, 1500]))]
        assert np.abs(got - mine).max() < 1e-7
    # a kivágott, kétszeres kép ugyanazt az égi pontot ugyanoda teszi
    v = platesolve.shift(w, 101, 57, 2)
    x, y, _ = platesolve.to_pixel(w, 202.5, 47.3)
    X, Y, _ = platesolve.to_pixel(v, 202.5, 47.3)
    assert abs((x + .5) * 2 - .5 - 101 - X) < 1e-6 and abs((y + .5) * 2 - .5 - 57 - Y) < 1e-6
    x, y = platesolve.to_pixel(w, *platesolve.to_sky(w, 321.5, 77.25))[:2]
    assert abs(x - 321.5) < 1e-6 and abs(y - 77.25) < 1e-6
