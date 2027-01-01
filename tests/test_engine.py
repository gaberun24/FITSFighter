import functools

import numpy as np
import pytest

import synth
from fitsfighter import align, fitsio, stack, stars


def prep(cfa, H, exp=10.0, w=1.0):
    _, bg, noise = stars.detect(cfa)
    return dict(cfa=cfa, plane=stack.background_plane(cfa), H=H, k=1 / exp, w=w, noise=noise, bayer="GRBG")


def test_fits_oda_vissza(tmp_path):
    cfa, _ = synth.frame(synth.sky())
    synth.save(tmp_path / "a.fit", cfa, OBJECT="M 51", EXPTIME=10.0)
    head, back = fitsio.read(tmp_path / "a.fit")
    assert head["OBJECT"] == "M 51" and back.dtype == np.uint16 and (back == cfa).all()
    img = np.random.default_rng(0).normal(0, 1, (3, 40, 30)).astype(np.float32)
    fitsio.write(tmp_path / "b.fit", img, [("OBJECT", "O'Hara"), ("LIVETIME", 12.5)])
    from astropy.io import fits
    with fits.open(tmp_path / "b.fit") as f:
        f.verify("exception")
        assert (f[0].data == img).all() and f[0].header["OBJECT"] == "O'Hara"


def test_csonka_fajl(tmp_path):
    cfa, _ = synth.frame(synth.sky())
    synth.save(tmp_path / "a.fit", cfa)
    raw = (tmp_path / "a.fit").read_bytes()
    (tmp_path / "a.fit").write_bytes(raw[:len(raw) // 2])
    with pytest.raises(fitsio.FitsError):
        fitsio.read(tmp_path / "a.fit")


@pytest.mark.parametrize("deg,shift", [(0, (3, -2)), (4, (40, 25)), (47, (-60, 30)), (170, (15, 80))])
def test_illesztes(deg, shift):
    s = synth.sky()
    ref, _, _ = stars.detect(synth.frame(s)[0])
    cfa, H = synth.frame(s, rot=np.radians(deg), shift=shift, seed=5)
    got = align.solve(ref, stars.detect(cfa)[0])
    assert got is not None
    corners = [[0, 0], [699, 0], [699, 899], [0, 899], [350, 450]]
    err = np.abs(align.apply(got[0], corners) - align.apply(H, corners)).max()
    assert err < 0.35, err


def test_mas_egbolt_nem_illeszkedik():
    a, _, _ = stars.detect(synth.frame(synth.sky(seed=1))[0])
    b, _, _ = stars.detect(synth.frame(synth.sky(seed=2))[0])
    assert align.solve(a, b) is None


SMALL = (520, 420)


@functools.lru_cache(None)
def _frames(n, bad):
    s = synth.sky(140, SMALL)
    r = np.random.default_rng(3)
    fr = []
    for i in range(n):
        cfa, H = synth.frame(s, SMALL, rot=np.radians(i * 0.4), shift=r.uniform(-6, 6, 2), seed=i, trail=bad and i == 7, hot=30 if bad else 0)
        fr.append(prep(stack.fix_hot_pixels(cfa, 500, 25), H))
    return fr


def _batch(n=24, bad=True, drizzle=1):
    return stack.stack_batch(_frames(n, bad), drizzle=drizzle)


def test_muhold_es_forro_pixel_eltunik():
    clean, dirty = _batch(bad=False), _batch(bad=True)
    a, ca = stack.result(clean)
    b, cb = stack.result(dirty)
    ok = (ca > 0.9) & (cb > 0.9)
    noise = 1.4826 * np.median(np.abs(a[ok] - np.median(a[ok])))
    diff = np.abs(a - b)[ok]
    assert np.percentile(diff, 99.9) < 8 * noise
    assert clean["rejected"] < 0.02


def test_zaj_gyokosen_csokken():
    def noise(p):
        img, c = stack.result(p)
        v = img[:, :, 1][c > 0.9]
        return 1.4826 * np.median(np.abs(v - np.median(v)))
    r = noise(_batch(6, False)) / noise(_batch(24, False))
    assert 1.75 < r < 2.25, r


def test_adagok_osszege_es_kivetele(tmp_path):
    s = synth.sky(140, SMALL)
    parts = []
    for b in range(3):
        fr = []
        for i in range(8):
            cfa, H = synth.frame(s, SMALL, rot=np.radians(b * 5 + i * .3), shift=(b * 20, 0), seed=b * 50 + i)
            fr.append(prep(cfa, H))
        parts.append(stack.stack_batch(fr))
    stack.save_part(tmp_path / "p.bin", parts[1])
    parts[1] = stack.load_part(tmp_path / "p.bin")
    a = stack.add_part(stack.add_part(None, parts[0]), parts[1])
    b = stack.add_part(stack.add_part(stack.add_part(None, parts[0]), parts[2]), parts[1])
    b = stack.add_part(b, parts[2], -1)
    ia, ca = stack.result(a)
    ib, cb = stack.result(b)
    dy, dx = a["y0"] - b["y0"], a["x0"] - b["x0"]
    ib = ib[dy:dy + ia.shape[0], dx:dx + ia.shape[1]]
    assert np.abs(ia - ib)[ca > 0.5].max() < 0.05


def test_drizzle_merete_es_fluxusa():
    one, two = _batch(24, False), _batch(24, True, drizzle=2)
    assert two["S"].shape[0] == 2 * one["S"].shape[0]
    a, ca = stack.result(one)
    b, _ = stack.result(two)
    small = b.reshape(a.shape[0], 2, a.shape[1], 2, 3).mean((1, 3))
    ok = ca > 0.9
    pa, pb = a[:, :, 1][ok], small[:, :, 1][ok]
    bright = pa > np.percentile(pa, 99.3)
    assert abs(pb[bright].sum() / pa[bright].sum() - 1) < 0.06
    # nem lehet eltolódás a két változat között
    yy, xx = np.nonzero((a[:, :, 1] == a[:, :, 1].max()))
    y, x = yy[0], xx[0]
    win = lambda im: im[y - 6:y + 7, x - 6:x + 7, 1].clip(0)
    g = np.arange(13)
    ce = lambda w: np.array([(w.sum(1) * g).sum(), (w.sum(0) * g).sum()]) / w.sum()
    assert np.abs(ce(win(a)) - ce(win(small))).max() < 0.15


def test_szelek_levagasa():
    cover = np.zeros((300, 200), np.float32)
    cover[10:290, 10:190] = 0.2   # kevés képpel fedett keret
    cover[40:260, 30:170] = 1.0
    x0, y0, x1, y1 = stack.crop_box(cover)
    assert abs(x0 - 30) <= 2 and abs(x1 - 170) <= 2 and abs(y0 - 40) <= 2 and abs(y1 - 260) <= 2


def test_alapos_szures_a_sok_hibas_kepet_is_kidobja():
    """Két erős hiba megnöveli a szórást, és eltakar három gyengébbet: egy kör ezeket bent hagyja, kettő nem."""
    frames = [dict(f) for f in _frames(30, False)]
    for f, extra in zip(frames, (4000, 4000, 400, 400, 400)):
        f["cfa"] = f["cfa"].copy()
        f["cfa"][240:300, 180:240] += extra
    clean, one, two = (stack.result(stack.stack_batch(fr, thorough=t))[0] for fr, t in ((_frames(30, False), False), (frames, False), (frames, True)))
    p = stack.stack_batch(frames)
    a, b = 270 - p["y0"], 210 - p["x0"]
    spot = np.s_[a - 12:a + 12, b - 12:b + 12]
    off = lambda x: float(np.median((x - clean)[spot]))
    assert off(one) > 1.5 and abs(off(two)) < .25 * off(one)


def test_szines_pontok_eredeti_meretben():
    """A közvetlen stackelés ugyanakkora képet és ugyanannyi fényt ad, mint a hagyományos."""
    frames = _frames(40, False)
    a, b = stack.stack_batch(frames), stack.stack_batch(frames, cfa=True)
    assert a["S"].shape == b["S"].shape and (a["x0"], a["y0"], a["scale"]) == (b["x0"], b["y0"], b["scale"])
    x, y = (stack.result(p)[0][110:-110, 110:-110] for p in (a, b))
    assert stack.result(b)[1][110:-110, 110:-110].min() > .3
    s = lambda v: v[:, :, 1].sum() - v[:, :, 1].size * np.median(v[:, :, 1])
    assert abs(s(y) / s(x) - 1) < .05


def test_meres_felstackbol(tmp_path):
    """A félstackek különbségéből mért zaj a valódi, akkor is, ha köd tölti ki a képet; a határfényrend is stimmel."""
    import json
    from fitsfighter import meresek, szerkeszto as z
    g = np.random.default_rng(3)
    h, w = 700, 600
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    cloud = 40 * np.exp(-((xx - 300) / 260) ** 2 - ((yy - 350) / 90) ** 2) * (1 + .4 * np.sin(xx / 9) * np.sin(yy / 11))
    pos = g.uniform((30, 30), (w - 30, h - 30), (60, 2))
    mag = g.uniform(8.6, 12, 60)
    stars = np.zeros((h, w), np.float32)
    for (x, y), m in zip(pos, mag):
        stars += 10 ** (.4 * (22 - m)) / (2 * np.pi * 1.4 ** 2) * np.exp(-((xx - x) ** 2 + (yy - y) ** 2) / (2 * 1.4 ** 2))
    truth = np.repeat((cloud + stars)[:, :, None], 3, 2)
    parts, S, W = [], 0, 0
    for i in range(6):
        wt = np.full((h, w, 3), 10., np.float32)
        s = (truth + g.normal(0, 3, truth.shape).astype(np.float32)) * wt
        f = str(tmp_path / f"p{i}.bin")
        stack.save_part(f, dict(S=s.astype(np.float32), W=wt, x0=0, y0=0, scale=1, rejected=0))
        parts.append((f, 900.0))
        S, W = S + s, W + wt
    final = (S / W).astype(np.float32)
    wcs = dict(crval=[180., 40.], crpix=[300., 350.], cd=[[-6e-4, 0], [0, 6e-4]])
    from fitsfighter import platesolve
    ra, dec = platesolve.to_sky(wcs, pos[:, 0], pos[:, 1])
    cat = np.stack([ra, dec, mag, np.full(60, .7)], 1)
    code, meta = z.save_linear(str(tmp_path), final, np.ones((h, w), np.float32), np.ones(3), 3.3)
    out = meresek.analyse(str(tmp_path), parts, "M 1", final, np.ones((h, w), np.float32), (0, 0), [1, 1, 1], 3.3, wcs, cat)
    assert [round(q["mp"]) for q in out["gorbe"]] == [900 * k for k in range(1, 7)]
    # 1/gyök(idő) szerint csökken, és négyszeres idő 0,75 magnitúdót ad
    assert abs(out["gorbe"][0]["zaj"] - 6 ** .5) < .35 and abs(out["gorbe"][3]["hatar"] - out["gorbe"][0]["hatar"] - .75) < .15
    n = np.pi * (1.1 * 3.3) ** 2
    lost = 2.5 * np.log10(1 - np.exp(-(1.1 * 3.3) ** 2 / (2 * 1.4 ** 2)))
    assert abs(out["hatar"] - (22 + lost - 2.5 * np.log10(5 * 3 / 6 ** .5 * np.sqrt(n)))) < .3
    assert out["film"] and (tmp_path / "epul.webm").stat().st_size > 5000
    d, unit = z.load_linear(str(tmp_path))[1]["zajminta"]
    assert abs(1.4826 * np.median(np.abs(d)) * unit - 3 / 6 ** .5) < .06
    assert json.loads((tmp_path / "meresek.json").read_text())["csillag"] > 20
