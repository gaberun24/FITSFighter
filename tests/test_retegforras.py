"""A keverő máshonnan hozott rétegei mesterséges képeken: ismert hidrogénfény, másik távcső, elforgatás, más csillagméret, zaj."""
import json
import os

import cv2
import numpy as np
import pytest

from fitsfighter import kevero, retegforras as r, szerkeszto as z

H, W = 760, 900


def stars(rng, n=170, h=H, w=W):
    flux = np.exp(rng.uniform(np.log(.05), np.log(6), n))
    color = rng.uniform(.7, 1.35, n)
    return np.stack([rng.uniform(15, w - 15, n), rng.uniform(15, h - 15, n), flux, color], 1)


def draw(shape, at, flux, fwhm):
    img = np.zeros(shape, np.float32)
    s = fwhm / 2.3548
    n = int(5 * s) + 2
    for (x, y), f in zip(at, flux):
        a, b = int(round(x)), int(round(y))
        if not (n <= a < shape[1] - n and n <= b < shape[0] - n):
            continue
        gy, gx = np.mgrid[b - n:b + n + 1, a - n:a + n + 1]
        img[b - n:b + n + 1, a - n:a + n + 1] += f * np.exp(-((gx - x) ** 2 + (gy - y) ** 2) / (2 * s * s)).astype(np.float32)
    return img


def sky(rng):
    """(galaxis folytonos fénye, hidrogéncsomók) ugyanazon a rácson."""
    y, x = np.mgrid[0:H, 0:W].astype(np.float32)
    dx, dy = x - W / 2, (y - H / 2) * 1.35
    d = np.hypot(dx, dy)
    arm = 1 + .55 * np.cos(2 * np.arctan2(dy, dx) - d / 34)
    galaxy = .55 * np.exp(-d / 14) + .05 * np.exp(-d / 85) * arm
    ha = np.zeros((H, W), np.float32)
    for _ in range(42):
        q, t = rng.uniform(45, 190), rng.uniform(0, 2 * np.pi)
        cx, cy, s = W / 2 + q * np.cos(t), H / 2 + q * np.sin(t) / 1.35, rng.uniform(3.2, 7.5)
        ha += (rng.uniform(.02, .07) * np.exp(-((x - cx) ** 2 + (y - cy) ** 2) / (2 * s * s))).astype(np.float32)
    return galaxy.astype(np.float32), ha


def turned(angle, scale, shift):
    c, s = scale * np.cos(np.radians(angle)), scale * np.sin(np.radians(angle))
    return np.float64([[c, -s, shift[0]], [s, c, shift[1]], [0, 0, 1]])


def write(folder, img, fwhm):
    os.makedirs(folder, exist_ok=True)
    z.save_linear(str(folder), img, np.ones(img.shape[:2], np.float32), np.ones(3, np.float32), fwhm)


@pytest.fixture(scope="module")
def pair(tmp_path_factory):
    """Egy rendes színes galaxiskép és ugyanaz kétsávos szűrővel, elforgatva, más léptékkel és lágyabb csillagokkal."""
    home, rng = tmp_path_factory.mktemp("par"), np.random.default_rng(4)
    galaxy, ha = sky(rng)
    st = stars(rng)
    G = lambda q, s: cv2.GaussianBlur(q, (0, 0), s)
    wide = np.dstack([G(galaxy * 1.0 + .25 * ha, 1.2) + draw((H, W), st[:, :2], .12 * st[:, 2] * st[:, 3], 3.0),
                      G(galaxy * .95, 1.2) + draw((H, W), st[:, :2], .12 * st[:, 2], 3.0),
                      G(galaxy * .85 + .05 * ha, 1.2) + draw((H, W), st[:, :2], .12 * st[:, 2] / st[:, 3], 3.0)])
    write(home / "rgb", wide + rng.normal(0, .0016, wide.shape).astype(np.float32), 3.0)
    M = turned(23, .82, (190, -90))
    h, w = 800, 860
    there = (np.c_[st[:, :2], np.ones(len(st))] @ M.T)[:, :2]
    go = lambda q: cv2.warpPerspective(q, M, (w, h), flags=cv2.INTER_CUBIC)
    k = .4  # a szűrőn a folytonos fény ennyi része jut át
    d = .12 * (3.0 * .82 / 3.6) ** 2  # ugyanannyi csillagfény szélesebb foltban: így marad meg a csillag és a galaxis fényének aránya
    narrow = np.dstack([G(go(k * galaxy + ha), 1.4) + draw((h, w), there, k * d * st[:, 2] * st[:, 3], 3.6),
                        G(go(.3 * galaxy + .2 * ha), 1.4) + draw((h, w), there, .3 * d * st[:, 2], 3.6),
                        G(go(.3 * galaxy + .2 * ha), 1.4) + draw((h, w), there, .3 * d * st[:, 2] / st[:, 3], 3.6)])
    write(home / "lp", narrow + rng.normal(0, .0016, narrow.shape).astype(np.float32), 3.6)
    return home, ha, galaxy, M


def same(a, b):
    return float(np.corrcoef(a.ravel(), b.ravel())[0, 1])


def test_stars_align_two_telescopes(pair):
    home, _, _, M = pair
    a, _, ma = r._flat(str(home / "rgb"))
    b, _, mb = r._flat(str(home / "lp"))
    got = r.match(r._stars(a, ma), r._stars(b, mb))
    pts = np.float64([[300, 300], [600, 350], [450, 500], [300, 550]])
    err = r.align.apply(got @ M, pts) - pts
    assert np.hypot(*err.T).max() < .6


def test_hydrogen_of_another_project_has_no_galaxy_light(pair, monkeypatch):
    home, ha, galaxy, _ = pair
    folder, found, share = str(home / "rgb"), [], r._share
    monkeypatch.setattr(r, "_share", lambda *a: found.append(share(*a)) or found[-1])
    slot = r.attach(folder, dict(nev="Hα", forras="projekt", mappa="lp", fajta="ha"))
    got = np.load(r.ensure(folder, slot)).astype(np.float32) / 65535
    assert got.shape == ha.shape and abs(found[0] - .4) < .03  # a szűrőn átjutó hányadot a csillagokból méri
    truth = cv2.GaussianBlur(ha, (0, 0), 1.7)
    edge = np.s_[120:-120, 150:-150]
    assert same(got[edge], truth[edge] ** .6) > .97
    core = np.s_[H // 2 - 14:H // 2 + 15, W // 2 - 14:W // 2 + 15]  # a fényes magban nincs hidrogén: ott csak a le nem vont galaxisfény látszana
    knots = np.percentile(got[truth > .02], 50)
    assert np.median(got[core]) < .12 * knots
    assert np.median(got[truth < 1e-4]) < .01
    before, calls = np.load(r.ensure(folder, slot)), []
    monkeypatch.setattr(r.z, "develop", lambda *a: calls.append(a))
    r.change(folder, slot, levon=True)  # a csillagtalan képek megvannak, a réteg azok újraszámolása nélkül készül el
    assert np.array_equal(np.load(r.ensure(folder, slot)), before) and not calls
    r.detach(folder, slot)
    assert slot not in kevero.read_list(folder) and not os.path.exists(os.path.join(folder, kevero.FOLDER, f"{slot}.npy"))


def test_finished_picture_and_stars_of_another_project(pair):
    home, _, galaxy, _ = pair
    folder = str(home / "rgb")
    a = r.attach(folder, dict(nev="Kép", forras="projekt", mappa="lp", fajta="kep"))
    b = r.attach(folder, dict(nev="Csillagok", forras="projekt", mappa="lp", fajta="csillag"))
    img, st = (np.load(r.ensure(folder, s)).astype(np.float32) / 65535 for s in (a, b))
    assert img.shape == st.shape == (H, W, 3)
    assert np.median(img[:60, 300:600]) < .02  # fekete ég
    assert same(img[150:-150, 200:-200, 1], galaxy[150:-150, 200:-200] ** .4) > .8
    assert np.median(st) == 0 and st.max() > .5
    with pytest.raises(r.LayerError):
        r.attach(folder, dict(nev="x", forras="projekt", mappa="nincs", fajta="ha"))
    for s in (a, b):
        r.detach(folder, s)


def test_unrelated_sky_is_refused(pair, tmp_path):
    home = pair[0]
    rng = np.random.default_rng(99)
    st = stars(rng)
    img = np.repeat(draw((H, W), st[:, :2], .12 * st[:, 2], 3.0)[:, :, None], 3, 2)
    write(home / "mas", img + rng.normal(0, .0016, img.shape).astype(np.float32), 3.0)
    with pytest.raises(r.LayerError, match="nem illenek"):
        r.attach(str(home / "rgb"), dict(nev="x", forras="projekt", mappa="mas", fajta="ha"))
    assert not kevero.read_list(str(home / "rgb"))


def test_image_files(pair, tmp_path):
    home, ha, _, _ = pair
    folder = str(home / "rgb")
    pic = (np.clip(ha / ha.max(), 0, 1) * 200 + 20).astype(np.uint8)
    png = tmp_path / "ha.png"
    cv2.imwrite(str(png), cv2.resize(pic, (W * 2, H * 2)))
    slot = r.attach(folder, dict(nev="ha.png", forras="fajl", fajl=str(png)))
    got = np.load(r.ensure(folder, slot)).astype(np.float32) / 65535
    assert got.shape == (H, W, 3) and same(got[:, :, 0], ha) > .97 and np.median(got) < .01
    assert not png.exists() and kevero.read_list(folder)[slot]["fajl"] == f"forras-{slot}.png"
    r.detach(folder, slot)
    assert set(os.listdir(os.path.join(folder, kevero.FOLDER))) <= {kevero.LIST, "alap.npy"}
    (tmp_path / "rossz.png").write_bytes(b"ez nem kep")
    with pytest.raises(r.LayerError, match="beolvasni"):
        r.attach(folder, dict(nev="x", forras="fajl", fajl=str(tmp_path / "rossz.png")))


def test_new_master_rebuilds_the_layer(tmp_path):
    rng = np.random.default_rng(1)
    f = tmp_path / "p"
    os.makedirs(f)
    y, x = np.mgrid[0:300, 0:360].astype(np.float32)
    cloud = .03 * np.exp(-((x - 180) ** 2 + (y - 150) ** 2) / 3000)
    img = np.dstack([cloud, .2 * cloud, .2 * cloud])
    write(f, img + rng.normal(0, .001, img.shape).astype(np.float32), 3.0)
    assert set(r.items(str(f), True)) == {"ha", "o3"}
    path = r.ensure(str(f), "ha")
    first = np.load(path)
    assert first[150, 180] > 20000 and np.median(first[:40]) < 700
    stamp = os.stat(path).st_mtime_ns
    assert r.ensure(str(f), "ha") == path and os.stat(path).st_mtime_ns == stamp  # változatlan képhez nem számol újra
    write(f, img[:, ::-1] * np.float32([.1, 1, 1]) + rng.normal(0, .001, img.shape).astype(np.float32), 3.0)
    os.utime(f / "linearis.npy", ns=(stamp + 10 ** 9, stamp + 10 ** 9))
    r.ensure(str(f), "ha")
    assert np.load(path)[150, 180] < first[150, 180]
    assert json.load(open(f / kevero.FOLDER / kevero.LIST))["ha"]["nev"] == "Hidrogén (Hα)"
