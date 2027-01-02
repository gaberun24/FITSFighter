import os

import cv2
import numpy as np
import pytest

from fitsfighter import halo, szerkeszto as z

need = lambda n: pytest.mark.skipif(not halo.available(n), reason="nincs modell")


def scene(tint=(1, 1, 1), noise=.035):
    g = np.random.default_rng(3)
    yy, xx = np.mgrid[0:400, 0:520].astype(np.float32)
    r, a = np.hypot(xx - 260, yy - 200), np.arctan2(yy - 200, xx - 260)
    y = .2 + .5 * np.exp(-r / 90) * (1 + .4 * np.cos(2 * a - r / 18))
    clean = np.clip(y[:, :, None] * np.float32(tint), 0, 1)
    return clean, np.clip(clean + g.normal(0, noise, clean.shape), 0, 1).astype(np.float32)


@need("zaj")
def test_zajszuro_halo_simit_es_a_szint_megtartja():
    for tint in ((1, 1, 1), (1.35, .75, .7), (.7, 1, 1.3)):
        clean, noisy = scene(tint)
        out = halo.run("zaj", noisy)
        assert out.shape == noisy.shape and np.mean((out - clean) ** 2) < .12 * np.mean((noisy - clean) ** 2)
        assert np.abs(out[150:250, 200:320].mean((0, 1)) - clean[150:250, 200:320].mean((0, 1))).max() < .012


@need("zaj")
def test_csempek_hataran_nincs_varrat(monkeypatch):
    _, noisy = scene()
    a = halo.run("zaj", noisy)
    monkeypatch.setattr(halo, "TILE", 128)
    assert np.abs(a - halo.run("zaj", noisy)).max() < .01


@need("eles")
def test_elesito_halo_csillagtalan_kepen():
    """Elmosott, zajos galaxiskar csomókkal és porsávval, csillagok nélkül, mindkét rácson: a rajzolata közelebb kerül a valódihoz, nem túlzottan
    erős, és a háttér zajából nem lesznek pöttyök."""
    g = np.random.default_rng(5)
    yy, xx = np.mgrid[0:320, 0:320].astype(np.float32)
    mid = yy - 160 - 40 * np.sin(xx / 60)
    lin = 25 * np.exp(-mid ** 2 / 90)
    for x in range(20, 310, 11):
        lin += 40 * np.exp(-((xx - x) ** 2 + (yy - 158 - 40 * np.sin(x / 60) - 4 * np.sin(x)) ** 2) / (2 * 1.6 ** 2))
    lin *= 1 - .7 * np.exp(-(mid - 8) ** 2 / 8)
    for f, k in ((3.25, 1), (6.5, 2)):
        b = lambda a, w: cv2.GaussianBlur(cv2.resize(a, None, fx=k, fy=k, interpolation=cv2.INTER_CUBIC), (0, 0), w / 2.355)
        meta = dict(zaj=1.0, top=2500.0, fwhm=f)
        st = lambda a: z.stretch(np.repeat(a[:, :, None], 3, 2).astype(np.float32), meta)
        noise = cv2.GaussianBlur(g.normal(0, 1, b(lin, 1).shape), (0, 0), .8)
        soft, sharp = st(b(lin, f) + .4 * noise / noise.std()), st(b(lin, .5 * f))
        out, sel, dark = z.net_sharp(soft, meta), b(lin, f) > 6, b(lin, 4 * f) < .3
        fine = lambda a: (cv2.GaussianBlur(a[:, :, 1], (0, 0), .3 * k) - cv2.GaussianBlur(a[:, :, 1], (0, 0), k))[sel]
        like = lambda a: np.corrcoef(fine(a), fine(sharp))[0, 1]
        assert out.shape == soft.shape and like(out) > like(soft) + .02 and .7 < fine(out).std() / fine(sharp).std() < 1.6
        grain = lambda a: (a - cv2.GaussianBlur(a, (0, 0), 3 * k))[dark].std()
        assert grain(out) < .3 * grain(soft)


@need("nagyit")
def test_nagyito_halo_elesit_es_nem_visz_be_zajt():
    """Elmosott, zajos csillagok és egy galaxiskar: közelebb kerül a valódihoz, mint az elmosott kép, a sima háttér pedig sima marad."""
    g = np.random.default_rng(2)
    yy, xx = np.mgrid[0:320, 0:320].astype(np.float32)
    lin = 25 * np.exp(-((yy - 160 - 40 * np.sin(xx / 60)) ** 2) / 60)
    for _ in range(25):
        x, y = g.uniform(15, 305, 2)
        lin += g.uniform(8, 60) * np.exp(-((xx - x) ** 2 + (yy - y) ** 2) / 2)
    b = lambda a, f: cv2.GaussianBlur(a, (0, 0), np.sqrt(f * f - 2.355 ** 2) / 2.355)
    meta = dict(zaj=1.0, top=2500.0, fwhm=6.5)
    st = lambda a: z.stretch(np.repeat(a[:, :, None], 3, 2).astype(np.float32), meta)
    noise = cv2.GaussianBlur(g.normal(0, 1, lin.shape), (0, 0), .8)
    soft, sharp = st(b(lin, 6.5) + .4 * noise / noise.std()), st(b(lin, 3.0))
    out = z.net_sharp(soft, meta, stars=True)
    err = lambda a: np.sqrt(((a - sharp) ** 2).mean())
    assert err(out) < .6 * err(soft)
    dark = b(lin, 12) < .3
    grain = lambda a: (a - cv2.GaussianBlur(a, (0, 0), 3))[dark].std()
    assert grain(out) < grain(soft)


def test_hianyzo_modellnel_a_hagyomanyos_dolgozik(monkeypatch, tmp_path):
    monkeypatch.setattr(halo, "FOLDER", str(tmp_path))
    g = np.random.default_rng(0)
    code, meta = z.save_linear(str(tmp_path), g.normal(0, 1, (300, 300, 3)).astype(np.float32), np.ones((300, 300), np.float32), np.ones(3), 3.0)
    p = {**z.DEFAULT, "zaj": 1.0, "szin": 1.0, "eles": .5}
    a, _ = z.develop(code, meta, {**p, "halo": 1})
    b, _ = z.develop(code, meta, {**p, "halo": 0})
    assert (a == b).all()


class Fake:
    """Megszámolja, hányszor fut; a kép kissé világosabb lesz tőle."""
    runs = 0

    def setInput(self, x):
        Fake.runs += 1
        self.x = x

    def forward(self):
        return self.x * .9 + .03


@pytest.fixture
def fake(tmp_path, monkeypatch):
    for n in ("zaj", "nagyit"):
        (tmp_path / f"{n}.onnx").write_bytes(n.encode())
    monkeypatch.setattr(halo, "FOLDER", str(tmp_path))
    monkeypatch.setattr(halo, "_nets", {n: Fake() for n in ("zaj", "nagyit")})
    monkeypatch.setattr(halo, "CACHE", str(tmp_path / "tar"))
    Fake.runs = 0
    return tmp_path


def test_egyszerre_egy_halo_van_a_memoriaban(fake, monkeypatch):
    """Darabonként 300 MB-ot foglalnak: négy együtt nagy mozaiknál már nem fért el."""
    monkeypatch.setattr(halo, "_nets", {})
    monkeypatch.setattr(halo.gep, "run", lambda *a: None)
    monkeypatch.setattr(halo.cv2.dnn, "readNetFromONNX", lambda path: Fake())
    st = np.random.default_rng(1).random((90, 70, 3)).astype(np.float32)
    for n in ("zaj", "nagyit", "zaj"):
        halo.run(n, st)
        assert list(halo._nets) == [n] or n == "zaj"  # a második zajszűrés a tárolt eredményt kapja
    halo.release()
    assert not halo._nets


def test_ugyanarra_a_kepre_csak_egyszer_fut(fake, monkeypatch):
    st = np.random.default_rng(1).random((300, 700, 3)).astype(np.float32)
    a = halo.run("zaj", st)
    n = Fake.runs
    b = halo.run("zaj", st.copy())
    assert n == 2 and Fake.runs == n and (a == b).all()  # bitre ugyanaz, háló nélkül
    monkeypatch.setattr(halo, "CACHE", None)
    assert (halo.run("zaj", st) == a).all() and Fake.runs == 2 * n  # tárolás nélkül is ugyanaz a kép
    monkeypatch.setattr(halo, "CACHE", str(fake / "tar"))
    st[5, 5, 0] += .01  # más kép, másik háló vagy új modell: újra kell
    halo.run("zaj", st)
    assert Fake.runs == 3 * n
    halo.run("nagyit", st)
    assert Fake.runs == 4 * n
    (fake / "zaj.onnx").write_bytes(b"ujabb modell")
    halo.run("zaj", st)
    assert Fake.runs == 5 * n


def test_a_tar_nem_no_tul_es_hibas_fajl_nem_baj(fake, monkeypatch):
    pics = [np.full((64, 64, 3), v, np.float32) for v in (.1, .2, .3, .4)]
    monkeypatch.setattr(halo, "LIMIT", 60_000)  # két kép fér bele
    for k, p in enumerate(pics[:2]):
        halo.run("zaj", p)
        for f in (fake / "tar").iterdir():
            os.utime(f, (k + 1, k + 1)) if f.stat().st_mtime > 100 else None
    halo.run("zaj", pics[0])  # a legutóbb használt marad
    halo.run("zaj", pics[2])
    n = Fake.runs
    halo.run("zaj", pics[0])
    assert Fake.runs == n and len(list((fake / "tar").iterdir())) == 2
    halo.run("zaj", pics[1])
    assert Fake.runs == n + 1
    for f in (fake / "tar").iterdir():
        f.write_bytes(b"csonka")
    good = halo.run("zaj", pics[1])
    assert Fake.runs == n + 2 and np.abs(good - .21).max() < 1e-4
    monkeypatch.setattr(halo, "CACHE", str(fake / "zaj.onnx" / "nem mappa"))  # ide nem lehet írni: a kép akkor is elkészül
    assert np.abs(halo.run("zaj", pics[3]) - .39).max() < 1e-4
