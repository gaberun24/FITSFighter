import io
import json

import numpy as np
import pytest

from fitsfighter import felmeres as F, platesolve, szerkeszto as z

H, W = 1000, 700
WCS = dict(crval=[180., 60.], crpix=[349.5, 499.5], cd=[[-6.6e-4, 0], [0, 6.6e-4]])


def sky(xx, yy):
    """Galaxis és egy halvány, nagy derengés: ez a valódi fény."""
    return 60 * np.exp(-(((xx - 350) / 60) ** 2 + ((yy - 500) / 40) ** 2)) + 2.2 * np.exp(-(((xx - 180) / 130) ** 2 + ((yy - 760) / 110) ** 2))


def make(tmp_path_factory):
    g = np.random.default_rng(2)
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    true = sky(xx, yy)[:, :, None] * np.float32([1, .9, .7])
    bad = (3 * xx / W + 2 * yy / H + 1.6 * np.exp(-((xx - 350) / 90) ** 2))[:, :, None] * np.float32([1, .7, .5])  # átmenet és függőleges sáv
    d = str(tmp_path_factory.mktemp("felm"))
    z.save_linear(d, (true + bad + g.normal(0, 1, (H, W, 3))).astype(np.float32), np.ones((H, W), np.float32), np.ones(3), 3.2)
    k = 550 / H
    y2, x2 = np.mgrid[0:550, 0:round(W * k)]
    ref = sky((x2 + .5) / k - .5, (y2 + .5) / k - .5) * .013 + g.normal(0, .002, x2.shape) + .07
    np.save(d + "/felmeres.npy", ref[:, :, None].astype(np.float32))
    json.dump(dict(verzio=F.VERSION, van=True, kozep=[180, 60], meret=[W, H]), open(d + "/felmeres.json", "w"))
    return d, true


@pytest.fixture(scope="module")
def pic(tmp_path_factory):
    return make(tmp_path_factory)


def test_a_valodi_derenges_marad_a_sav_eltunik(pic):
    d, true = pic
    code, meta = z.load_linear(d)
    assert meta["felmeres"].shape == (550, 385, 1)
    out = {}
    for kind in (1, 2):
        info = z.prepare(code, meta, {**z.DEFAULT, "hatter": kind})
        img, _ = z.decode(np.asarray(code), meta)
        img = z.level(img, info, 0, H)
        err = (img - true)[:, :, 0]
        err = np.median((err - np.median(err)).reshape(H // 20, 20, W // 20, 20).swapaxes(1, 2).reshape(H // 20, W // 20, -1), 2)
        out[kind] = err
    glow = np.s_[33:43, 4:14]  # a halvány derengés helye
    # a kb. 1,7 fényű derengésből a sima felület többet visz el, és a sávot benne hagyja
    assert abs(out[2][glow].mean()) < .25 and abs(out[2][glow].mean()) < .75 * abs(out[1][glow].mean())
    assert out[2].std() < .45 * out[1].std()


def test_savokban_is_ugyanaz(pic, monkeypatch):
    code, meta = z.load_linear(pic[0])
    p = {**z.DEFAULT, "hatter": 2, "zaj": 1.0, "szin": 1.0}
    whole, _ = z.develop(code, meta, p)
    monkeypatch.setattr(z, "STRIP", 384)
    assert np.percentile(np.abs(z.develop(code, meta, p)[0] - whole), 99.9) < .02


def test_felmeres_nelkul_a_sima_felulet_marad(pic):
    code, meta = z.load_linear(pic[0])
    meta = {k: v for k, v in meta.items() if k != "felmeres"}
    a, b = (z.prepare(code, meta, {**z.DEFAULT, "hatter": k}) for k in (1, 2))
    assert np.allclose(a["coef"], b["coef"]) and b["rest"] is None


def test_letoltes_es_vetites(tmp_path, monkeypatch):
    """A lekért kép a projekt rácsára kerül, és csak a koordináta megy ki."""
    from fitsfighter import fitsio
    seen = []

    def fake(url, timeout):
        seen.append(url)
        yy, xx = np.mgrid[0:F.SIDE, 0:F.SIDE]
        f = str(tmp_path / "x.fits")
        fitsio.write(f, np.exp(-((xx - 349.5) ** 2 + (yy - 349.5) ** 2) / 50).astype(np.float32), [])
        return io.BytesIO(open(f, "rb").read())

    monkeypatch.setattr(F.urllib.request, "urlopen", fake)
    assert F.fetch(str(tmp_path), WCS, (W, H), False)
    ref = np.load(tmp_path / "felmeres.npy")
    y, x = np.unravel_index(ref[:, :, 0].argmax(), ref.shape[:2])
    assert abs(x - ref.shape[1] / 2) < 1.5 and abs(y - ref.shape[0] / 2) < 1.5
    assert len(seen) == 1 and "ra=179.999" in seen[0] and "vc" in seen[0]
    assert F.fetch(str(tmp_path), WCS, (W, H), True) and np.load(tmp_path / "felmeres.npy").shape[2] == 2
