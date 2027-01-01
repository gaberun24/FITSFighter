"""A keverő: alaphelyzetben érintetlen kép, a rétegek összeadása, a szerver végpontjai és a fekete-fehér kamera szűrőnkénti rétegei."""
import json
import os
import shutil
import subprocess

import cv2
import numpy as np
import pytest
from fastapi.testclient import TestClient

from fitsfighter import halo, kevero as k, retegforras, szerkeszto as z, web, worker
from test_kepfajl import mono
from test_retegforras import write
from test_server import drain, env, rows, shoot  # noqa: F401

OWN = {"X-FF": "1"}


def look(**q):
    return {**z.DEFAULT, **q}


def test_default_does_nothing():
    assert not k.active(look()) and not k.needs(look())
    assert not k.active(look(s_ha=0x123456, kmod=2))  # szín és mód réteg nélkül nem változtat
    for q in ("kobj", "kcs", "kr", "k_ha", "k_3"):
        assert k.active(look(**{q: .5}))
    assert k.active({"kobj": .5}) and not k.active({})


def test_level_dims_and_brightens_without_clipping():
    x = np.linspace(0, 1, 101, dtype=np.float32)
    assert np.allclose(k.level(x, .4), .4 * x) and np.allclose(k.level(x, 1), x)
    up = k.level(x, 1.5)
    assert (up >= x - 1e-6).all() and up.max() <= 1 and (np.diff(up) >= 0).all() and up[50] > .6


def test_layers_add_as_light():
    rng = np.random.default_rng(0)
    obj, st, ha = rng.random((20, 30, 3), np.float32) * .8, rng.random((20, 30, 3), np.float32) * .5, rng.random((20, 30), np.float32)
    one = k.combine(obj, st, {"ha": ha}, look(k_ha=.7, s_ha=0xff0000))
    want = 1 - (1 - obj) * (1 - st) * (1 - .7 * ha[:, :, None] * np.float32([1, 0, 0]))
    assert np.allclose(one, want, atol=1e-6) and one.max() <= 1
    assert np.allclose(k.combine(obj, st, {"ha": ha}, look(k_ha=.7, s_ha=0xff0000, kmod=1)), np.minimum(1 - (1 - obj) * (1 - st) + .7 * ha[:, :, None] * np.float32([1, 0, 0]), 1), atol=1e-6)
    assert np.allclose(k.combine(obj, st, {}, look(kobj=0)), 1 - (1 - k.SKY) * (1 - st), atol=1e-6)  # az ég sötétszürke marad
    assert np.allclose(k.combine(obj, st, {}, look(kcs=0)), obj, atol=1e-6)
    assert np.array_equal(k.combine(obj, None, {}, look(k_ha=.7)), obj)  # hiányzó réteg nem baj
    flat = k.combine(obj, st, {}, look(kcs=0, kr=0))
    assert not flat[:, :, 0].any() and np.allclose(flat[:, :, 1:], obj[:, :, 1:], atol=1e-6)


def test_luminance_layer_keeps_the_colour():
    obj = np.full((40, 40, 3), (.3, .2, .1), np.float32)
    L = np.full((40, 40), .4, np.float32)
    L[:, 20:] = 0  # ahol a fényességkép nem lát semmit, ott a kép marad
    out = k.combine(obj, np.zeros_like(obj), {"l": L}, look(k_l=1))
    assert np.allclose(out[:, 20:], obj[:, 20:]) and np.allclose(out[0, 0] @ k.W, .4, atol=1e-5) and np.allclose(out[0, 0] / out[0, 0, 0], obj[0, 0] / .3, atol=1e-5)


@pytest.fixture(scope="module")
def nebula(tmp_path_factory):
    """Kétsávos szűrős köd csillagokkal."""
    folder, rng = tmp_path_factory.mktemp("kod") / "p", np.random.default_rng(3)
    y, x = np.mgrid[0:420, 0:560].astype(np.float32)
    h = .05 * np.exp(-((x - 230) ** 2 + (y - 210) ** 2) / 5000)
    o = .04 * np.exp(-((x - 360) ** 2 + (y - 210) ** 2) / 3000)
    img = np.dstack([h, .3 * h + o, .3 * h + o])
    for a, b, f in zip(rng.uniform(20, 540, 60), rng.uniform(20, 400, 60), rng.uniform(.03, .6, 60)):
        img += (f * np.exp(-((x - a) ** 2 + (y - b) ** 2) / 3.4))[:, :, None]
    write(folder, img + rng.normal(0, .001, img.shape).astype(np.float32), 3.0)
    retegforras.items(str(folder), True)
    return str(folder)


def test_hydrogen_and_oxygen_are_separated(nebula):
    ha, o3 = (np.load(retegforras.ensure(nebula, s)) / 65535 for s in ("ha", "o3"))
    assert ha[210, 230] > .3 and ha[210, 390] < .25 * ha[210, 230]
    assert o3[210, 365] > .3 and o3[210, 180] < .25 * o3[210, 365]
    assert np.median(ha[:40]) < .01 and np.median(o3[:40]) < .01


def test_full_picture_preview_and_layers_agree(nebula):
    code, meta = z.load_linear(nebula)
    p = look(kulon=1, zaj=.5, szin=.5, fekete=.1, k_ha=.8, k_o3=.5, kcs=.6, kobj=1.2)
    full = z.render(code, meta, p)
    plain = z.render(code, meta, look(kulon=1, zaj=.5, szin=.5, fekete=.1))
    assert full.shape == plain.shape and int(full[210, 230, 0]) > int(plain[210, 230, 0]) + 15
    final, obj, stars, more = z.layers(code, meta, p)
    assert [s for s, _ in more] == ["ha", "o3"]
    back = 1 - (1 - obj / 65535) * (1 - stars / 65535)
    for _, m in more:
        back = 1 - (1 - back) * (1 - m / 65535)
    assert np.abs(back - final / 65535).max() < 2e-3  # a Photoshop rétegei ugyanazt a képet adják
    assert np.abs((final / 257) - full.astype(float)).max() < 1.01
    s = z.Session()
    s.blend(nebula, 1, p)
    steps = s.steps(nebula, 1, p)
    assert steps.shape[0] == 200 * (len(z.STEPS) + 1)
    assert np.abs(steps[1200:1400].astype(int) - steps[1000:1200]).mean() > 1  # a keverő a hetedik lépés


def test_cropped_and_enlarged_pictures_keep_the_layers_in_place(nebula):
    code, meta = z.load_linear(nebula)
    p = look(kulon=1, zaj=.5, fekete=.1, k_ha=.8, k_o3=.5)
    whole, crop = z.layers(code, meta, p), z.layers(code, meta, {**p, "vbal": .25, "vfel": .2, "vjobb": .75, "valul": .8})
    at = np.s_[84:336, 140:420]
    assert np.array_equal(whole[0][at], crop[0]) and np.array_equal(whole[3][0][1][at], crop[3][0][1])
    if halo.available("nagyit"):
        big = z.enlarge(code, meta, p)
        small = cv2.resize(big, whole[0].shape[1::-1], interpolation=cv2.INTER_AREA).astype(float)
        blur = lambda q: cv2.GaussianBlur(q, (0, 0), 6)
        assert big.shape == (840, 1120, 3) and np.abs(blur(small) - blur(whole[0] / 257.)).max() < 12


def test_mixer_off_is_pixel_identical(nebula):
    code, meta = z.load_linear(nebula)
    old = {q: v for q, v in look(kulon=1, zaj=.5, fekete=.1, telit=1.4).items() if q not in k.DEFAULT}  # a keverő előtt mentett szerkesztés
    assert np.array_equal(z.render(code, meta, old), z.render(code, meta, look(kulon=1, zaj=.5, fekete=.1, telit=1.4)))


def test_mono_camera_filters_become_layers(env):
    """Hα, OIII és L külön rétegen; az összeállított kép közben ugyanaz marad."""
    for i, (f, light) in enumerate((("Red", 200), ("Green", 200), ("Blue", 200), ("L", 250), ("Ha", 500))):
        mono(env.raw / f, f, 6, 20 * i, light, 19 + i)
    drain(w := worker.Worker(env))
    slug, = rows(w, "SELECT slug FROM projektek")[0]
    folder = env.cache / slug
    shape = np.load(folder / "linearis.npy").shape[:2]
    assert sorted(f for f in os.listdir(folder) if f.startswith("szuro-")) == ["szuro-G.npy", "szuro-H.npy", "szuro-L.npy", "szuro-R.npy"]
    assert np.load(folder / "szuro-H.npy").shape == shape
    c = TestClient(web.create(env))
    got = c.get(f"/api/projekt/{slug}/retegek").json()["retegek"]
    assert [q["hely"] for q in got] == ["l", "ha"]
    h, wd = shape
    r = c.get(f"/api/projekt/{slug}/reteg/ha", params=dict(w=wd, h=h))
    assert r.status_code == 200 and r.headers["X-Csatorna"] == "1"
    m = np.frombuffer(r.content, np.uint8).reshape(h, wd)
    assert m[h // 2 - 20:h // 2 + 20, wd // 2 - 20:wd // 2 + 20].mean() > 60 and np.median(m[:60]) < 4


def test_one_filter_or_plain_rgb_needs_no_layers(env):
    for i, f in enumerate(("Red", "Green", "Blue")):
        mono(env.raw / f, f, 5, 20 * i, 200, 20 + i)
    drain(w := worker.Worker(env))
    slug, = rows(w, "SELECT slug FROM projektek")[0]
    assert not [f for f in os.listdir(env.cache / slug) if f.startswith("szuro-")]
    assert TestClient(web.create(env)).get(f"/api/projekt/{slug}/retegek").json()["retegek"] == []


def test_server_adds_changes_and_removes_layers(env):
    shoot(env.raw / "este1", 8)
    drain(w := worker.Worker(env))
    slug, size = rows(w, "SELECT slug, meret FROM projektek")[0]
    wd, h = json.loads(size)
    c, url = TestClient(web.create(env)), f"/api/projekt/{slug}"
    assert c.get(f"{url}/retegek").json() == dict(retegek=[], projektek=[])
    assert c.get(f"{url}/reteg/ha", params=dict(w=wd, h=h)).status_code == 422
    pic = np.zeros((h, wd, 3), np.uint8)
    cv2.circle(pic, (wd // 2, h // 2), 60, (0, 0, 220), -1)
    png = cv2.imencode(".png", pic)[1].tobytes()
    assert c.post(f"{url}/retegek/fajl", params=dict(nev="a.png"), content=png).status_code == 403  # idegen oldal nem küldhet
    assert c.post(f"{url}/retegek/fajl", params=dict(nev="a.exe"), content=png, headers=OWN).status_code == 422
    bad = c.post(f"{url}/retegek/fajl", params=dict(nev="a.png"), content=b"nem kep", headers=OWN)
    assert bad.status_code == 422 and "beolvasni" in bad.json()["detail"]
    r = c.post(f"{url}/retegek/fajl", params=dict(nev="../../kor.png"), content=png, headers=OWN).json()
    assert r["hely"] == "1" and r["retegek"] == [dict(hely="1", nev="kor.png", forras="fajl")]
    assert sorted(os.listdir(env.cache / slug / k.FOLDER)) == ["1.npy", "forras-1.png", k.LIST]
    m = c.get(f"{url}/reteg/1", params=dict(w=wd // 2, h=h // 2))
    assert m.headers["X-Csatorna"] == "3" and np.frombuffer(m.content, np.uint8).reshape(h // 2, wd // 2, 3)[h // 4, wd // 4].tolist() == [220, 0, 0]
    edit = look(k_1=1.0)
    a, b = (cv2.imdecode(np.frombuffer(c.get(f"/letoltes/{slug}/kesz.png", params=q).content, np.uint8), 1) for q in ({"fekete": 0}, {"k_1": 1.0}))
    assert int(b[h // 2, wd // 2, 2]) >= 220 and np.array_equal(a[:20], b[:20])
    psd = c.get(f"/letoltes/{slug}/retegek.psd", params={"k_1": 1.0}).content
    assert b"kor.png" in psd and b"8BIMscrn" in psd
    assert c.put(f"{url}/szerkeszto", json=edit, headers=OWN).status_code == 200
    assert cv2.imread(str(env.cache / slug / "teljes.png"))[h // 2, wd // 2, 2] >= 220
    assert c.post(f"{url}/retegek", json=dict(projekt=slug, fajta="kep"), headers=OWN).status_code == 422
    assert c.post(f"{url}/retegek", json=dict(projekt="nincs", fajta="kep"), headers=OWN).status_code == 404
    assert c.delete(f"{url}/retegek/1", headers=OWN).json()["retegek"] == [] and os.listdir(env.cache / slug / k.FOLDER) == [k.LIST]


def test_nebula_keeps_its_light_and_galaxy_loses_the_continuum():
    y, x = np.mgrid[0:200, 0:200].astype(np.float32)
    blob = np.exp(-((x - 100) ** 2 + (y - 100) ** 2) / 800)
    assert retegforras.is_nebula(blob, .5 * blob, .2) and not retegforras.is_nebula(.2 * blob, blob, .2)
    knots = np.exp(-((x - 150) ** 2 + (y - 60) ** 2) / 30) + np.exp(-((x - 50) ** 2 + (y - 140) ** 2) / 30)
    assert not retegforras.is_nebula(.2 * blob + .5 * knots, blob + .1 * knots, .2)  # fényes csillagbölcsők a karokban: ettől még galaxis


@pytest.mark.parametrize("more", (dict(k_ha=.7), dict(k_ha=1.3, k_o3=.5, kmod=1), dict(kobj=.4, kcs=1.4, k_o3=.8, kmod=2, s_o3=0x2f8dff), dict(kobj=1.3, kr=.5, kb=1.4, kcs=.3, k_l=.8, k_1=.6, s_1=0xffa51f), dict(kobj=0, kcs=1.1)))
def test_browser_draws_the_same_picture(nebula, tmp_path, more):
    """A böngésző keverője (szerkeszto.js) és a motoré ugyanaz."""
    if not shutil.which("node"):
        pytest.skip("nincs node")
    js = open(os.path.join(os.path.dirname(z.__file__), "web", "szerkeszto.js"), encoding="utf-8").read()
    a = js.index("const HUE=")
    js = js[a:js.index("project.edit=", a)]
    p = look(kulon=1, zaj=.5, szin=.5, fekete=.08, telit=1.4, kiemel=.3, **more)
    s = z.Session()
    d, _, _ = s.blend(nebula, 1, p)
    at, light, f = s.stars(nebula, 1, p)
    h, w = d.shape[:2]
    cs = np.zeros((h * w, 3), "<u2")
    cs[at] = light
    yy, xx = np.mgrid[0:h, 0:w]
    maps = {"ha": (255 * np.exp(-((xx - 200) ** 2 + (yy - 200) ** 2) / 9000)).astype(np.uint8), "o3": (xx * 255 // w).astype(np.uint8), "l": (yy * 200 // h).astype(np.uint8)}
    maps["1"] = np.dstack([maps["o3"], maps["ha"], maps["l"]])
    d.tofile(tmp_path / "d.bin")
    cs.tofile(tmp_path / "c.bin")
    for n, m in maps.items():
        m.tofile(tmp_path / f"{n}.bin")
    run = js + (f"const fs=require('fs'),B=n=>fs.readFileSync('{tmp_path}/'+n),R=n=>{{const b=B(n);return new Uint16Array(b.buffer.slice(b.byteOffset,b.byteOffset+b.length))}},M={{}};"
                "for(const n of['ha','o3','l','1'])M[n]={ch:n==='1'?3:1,d:new Uint8Array(B(n+'.bin'))};const d=R('d.bin'),o=new Uint8ClampedArray(d.length/3*4);"
                f"render(d,{json.dumps(p)},o,R('c.bin'),{f},M);fs.writeFileSync('{tmp_path}/o.bin',Buffer.from(o.buffer));")
    subprocess.run(["node", "-e", run], check=True)
    got = np.fromfile(tmp_path / "o.bin", np.uint8).reshape(h, w, 4)[:, :, :3].astype(int)
    c = {**s.parts, "reteg": {n: m.astype(np.float32) / 255 for n, m in maps.items() if n in k.needs(p)}}
    assert np.abs(got - (z.picture(c, p) * 255 + .5).astype(int)).max() <= 2
