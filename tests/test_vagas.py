import cv2
import numpy as np

from fitsfighter import szerkeszto as z, vagas


def test_legnagyobb_teglalap():
    ok = np.zeros((9, 12), bool)
    ok[1:8, 3:9] = True
    ok[4, 4] = False
    ok[5:8, 1:12] = True
    x0, y0, x1, y1 = vagas.largest(ok)
    assert ok[y0:y1, x0:x1].all() and (x1 - x0) * (y1 - y0) == 33
    assert vagas.largest(np.zeros((4, 4), bool)) is None


def test_ajanlott_keret(tmp_path):
    cover = np.full((550, 400), 1.0, np.float16)
    np.save(tmp_path / "fedes.npy", cover)
    assert vagas.suggest(str(tmp_path)) is None  # egyenletes: nincs mit levágni
    cover[:60] = .1
    cover[:, 340:] = .2
    np.save(tmp_path / "fedes.npy", cover)
    x0, y0, x1, y1 = vagas.suggest(str(tmp_path))
    assert x0 == 0 and abs(y0 - 60 / 550) < .02 and abs(x1 - .85) < .02 and y1 == 1
    assert vagas.suggest(str(tmp_path / "nincs")) is None


def test_vagas_a_retegeken():
    code = np.random.default_rng(1).integers(800, 1200, (300, 200, 3)).astype(np.uint16)
    meta = dict(lo=-12., top=900., zaj=1.0, fwhm=3.3)
    whole = z.layers(code, meta, {})[:3]
    part = z.layers(code, meta, dict(vbal=.1, vfel=.2, vjobb=.6, valul=.9))[:3]
    assert part[0].shape == (210, 100, 3)
    for a, b in zip(whole, part):
        assert (a[60:270, 20:120] == b).all()
