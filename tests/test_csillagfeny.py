"""Külön csillagréteg: leválasztás, saját nyújtás, kerek csillagok; a böngésző és a szerver ugyanazt számolja-e."""
import json
import os
import shutil
import subprocess

import cv2
import numpy as np
import pytest

from fitsfighter import csillagfeny as cf, retegek, szerkeszto as z

W = retegek.WEIGHTS
TOP = 900.0


def look(**k):
    return {**z.DEFAULT, **k}


def sky(long=2.6, short=2.6, angle=70, n=130, seed=4, knots=True, size=(900, 700), low=.75):
    """Köd és egy csomós galaxiskar csillagokkal, 1 egységnyi zajjal. long és short: a csillagok félértékszélessége a két tengelyen."""
    g = np.random.default_rng(seed)
    h, w = size
    yy, xx = np.mgrid[:h, :w].astype(np.float32)
    nebula = (14 * np.exp(-(((xx - 480) / 120) ** 2 + ((yy - 300) / 90) ** 2)))[:, :, None] * np.float32([1.4, .8, .7])
    spots = [(150 + 22 * i, 620 + 9 * (i % 3)) for i in range(9)] if knots else []
    for x, y in spots:  # csomók a karban: szélesebbek a csillagnál
        nebula += (16 * np.exp(-((xx - x) ** 2 + (yy - y) ** 2) / (2 * 3.6 ** 2)))[:, :, None] * np.float32([.9, 1, 1.2])
    img, a = nebula.copy(), np.radians(angle)
    stars = []
    while len(stars) < n:
        x, y = g.uniform(25, w - 25), g.uniform(25, h - 25)
        if any(np.hypot(x - u, y - v) < 22 for u, v, *_ in stars) or any(np.hypot(x - u, y - v) < 25 for u, v in spots):
            continue
        f = 10 ** g.uniform(low, 3.4)
        c = g.uniform(.7, 1.3, 3)
        stars.append((x, y, f, *(c / (c @ W))))
    for x, y, f, *c in stars:
        s = np.s_[max(0, int(y) - 30):int(y) + 31, max(0, int(x) - 30):int(x) + 31]
        u, v = (xx[s] - x) * np.cos(a) + (yy[s] - y) * np.sin(a), -(xx[s] - x) * np.sin(a) + (yy[s] - y) * np.cos(a)
        img[s] += (f * np.exp(-2.7726 * ((u / long) ** 2 + (v / short) ** 2)))[:, :, None] * np.float32(c)
    img += g.normal(0, 1, img.shape).astype(np.float32)
    code = np.clip((img + 12) / (TOP + 12) * 65534 + 1.5, 1, 65535).astype(np.uint16)
    return code, dict(lo=-12., top=TOP, zaj=1.0, fwhm=float(np.sqrt(long * short))), nebula, np.array(stars)


def split(code, meta):
    img, empty = z.decode(code, meta)
    base, mask = retegek.split(img, meta)
    psf = cf.shape(img, base, meta)
    new, hit = cf.clean(img, base, mask, empty, meta, psf)
    return img, base, new, hit, psf


@pytest.fixture(scope="module")
def trailed():
    """Bemozdult kép: a csillagok háromszor olyan hosszúak, mint amilyen szélesek."""
    code, meta, nebula, stars = sky(long=7.5, short=2.5)
    return code, meta, nebula, stars, split(code, meta)


@pytest.fixture(scope="module")
def parts():
    code, meta, nebula, stars = sky()
    p = look(zaj=.6, szin=.9, eles=.5, kiemel=.3, kulon=1, telit=1.6, fekete=.1)
    return code, meta, stars, p, z.components(code, meta, z.prepare(code, meta, p), p)


def test_a_csillag_merete_es_alakja(trailed):
    psf = trailed[4][4]
    assert abs(psf["rovid"] - 2.5) < .6 and abs(psf["hosszu"] - 7.5) < 1.5 and abs((psf["szog"] - 70 + 90) % 180 - 90) < 8
    assert psf["minta"].sum() == pytest.approx(1, abs=1e-4)
    # kevés csillagnál szabályos kör
    code, meta, _, _ = sky(n=2, knots=False)
    few = split(code, meta)[4]
    assert few["hosszu"] / few["rovid"] < 1.1


def test_a_halvany_es_elnyult_csillagok_is_lekerulnek():
    code, meta, nebula, stars = sky(long=7.5, short=2.5, low=.1)
    img, base, new, hit, psf = split(code, meta)
    at = stars[:, :2].round().astype(int)
    left = lambda a: np.array([((a - nebula) @ W)[y - 2:y + 3, x - 2:x + 3].mean() for x, y in at])
    assert (left(img) > .5).mean() > .95 and (left(new) > .5).mean() < .04
    assert (left(new) > .5).sum() < .5 * (left(base) > .5).sum()
    # ahol nincs csillag, ott egyetlen képpont sem változik
    far = cv2.dilate(hit, np.ones((41, 41), np.uint8)) == 0
    far &= retegek.split(img, meta)[1] == 0
    assert (new[far] == base[far]).all()


def test_a_galaxis_csomoi_megmaradnak():
    code, meta, nebula, _ = sky()
    img, base, new, hit, psf = split(code, meta)
    for i in range(9):
        x, y = 150 + 22 * i, 620 + 9 * (i % 3)
        seen = lambda a: float((a @ W)[y - 2:y + 3, x - 2:x + 3].mean())
        assert seen(new) > .75 * seen(nebula), i


def test_a_reteg_es_az_alap_osszege_az_eredeti(trailed):
    code, meta, _, stars, (img, base, new, hit, psf) = trailed
    s = cf.layer(img, new, meta, psf)
    assert s.min() >= 0 and s.max() <= 1
    bright = stars[(stars[:, 2] > 100) & (stars[:, 2] < 600)]
    for x, y in bright[:, :2].round().astype(int):
        assert np.allclose(new[y, x] + s[y, x] * meta["top"], img[y, x], rtol=.02)
    assert (s.max(2) > 0).mean() < .12  # az üres háttér zaja nem kerül rá


def test_csillagok_ereje_csak_a_csillagokra_hat(parts):
    code, meta, stars, p, c = parts
    pics = {v: z.picture(c, {**p, "csero": v}) for v in (0, .4, .7, 1)}
    nebula = z.tone(z.mix(c, p, stars=False), p)
    assert np.abs(pics[0] - nebula).max() < 1e-6  # 0-nál eltűnnek
    empty = c["cs"][0].max(2) == 0
    assert empty.mean() > .8 and all(np.abs(q[empty] - nebula[empty]).max() < 1e-6 for q in pics.values())
    area = [float(((q - nebula) @ W > .1).mean()) for q in pics.values()]
    assert area[0] == 0 < area[1] < area[2] < area[3] and area[3] > 2 * area[1]
    # a köd csúszkái a csillagréteghez nem nyúlnak
    light = lambda q: cf.shine(z.star_light(c, q), c["cs"][1], q)
    assert (light(p) == light({**p, "kiemel": 1.0, "telit": 3.0, "fekete": .2, "zaj": 1.0})).all()
    warm = light({**p, "hofok": .5})
    assert (warm[:, :, 0] - warm[:, :, 2]).sum() > (light(p)[:, :, 0] - light(p)[:, :, 2]).sum()  # a színhőmérséklet viszont közös
    gray = light({**p, "cstelit": 0.0})
    assert np.abs(gray.max(2) - gray.min(2)).max() < 1e-5


def test_teljes_erovel_ugyanakkora_mint_a_kozos_nyujtas():
    meta = dict(zaj=1.0, top=TOP)
    f = cf.natural(meta, z.mtf)
    x = np.float32([0, .001, .01, .1, .5, 1])[None, :, None].repeat(3, 2)
    got = cf.shine(x, f, look(csero=1.0, cstelit=1.0))[0, :, 0]
    lo = -2.8
    m = z.mtf(.2, -lo / (TOP - lo))
    assert np.allclose(got, z.mtf(m, x[0, :, 0]), atol=1e-5) and got[-1] == 1


def test_kerek_csillagok(trailed):
    code, meta, _, stars, (img, base, new, hit, psf) = trailed
    found, glow = cf.measure(img, new, hit, meta, psf)
    drawn = cf.draw(found, 1.0, hit.shape, psf["rovid"], .62 / TOP, glow)
    assert glow.shape == (1, 1, 3)  # nincs halmaz, nincs közös derengés
    true = stars[:, 2] * np.pi * 7.5 * 2.5 / 2.7726 / TOP  # a csillag teljes fénye
    near = np.hypot(found[:, None, 0] - stars[None, :, 0], found[:, None, 1] - stars[None, :, 1])
    assert (near.min(0) < 3).mean() > .95  # szinte mind megvan
    good = (stars[:, 2] > 40) & (near.min(0) < 3)
    flux = found[near.argmin(0)[good], 2:]
    ratio = flux @ W / true[good]
    assert abs(np.median(ratio) - 1) < .12 and np.percentile(np.abs(ratio - 1), 90) < .35
    color = flux / (flux @ W)[:, None]
    assert np.median(np.abs(color - stars[good, 3:])) < .06
    # a rajzolt csillag kerek, a felvett háromszor olyan hosszú volt
    def stretch(a, x, y):
        s = np.maximum(a[y - 9:y + 10, x - 9:x + 10] @ W, 0)
        s = s * (s > .3 * s.max())
        v, u = np.mgrid[-9:10, -9:10]
        cx, cy = (s * u).sum() / s.sum(), (s * v).sum() / s.sum()
        k = np.array([[(s * (u - cx) ** 2).sum(), (s * (u - cx) * (v - cy)).sum()], [(s * (u - cx) * (v - cy)).sum(), (s * (v - cy) ** 2).sum()]]) / s.sum()
        e = np.linalg.eigvalsh(k)
        return np.sqrt(e[1] / e[0])
    picks = stars[(stars[:, 2] > 100) & (stars[:, 2] < 600)][:, :2].round().astype(int)
    assert np.median([stretch(img - new, x, y) for x, y in picks]) > 2 and np.median([stretch(drawn, x, y) for x, y in picks]) < 1.25
    small = cf.draw(found, .6, hit.shape, psf["rovid"], .62 / TOP)
    assert ((small @ W) > .02).sum() < .8 * ((drawn @ W) > .02).sum()
    assert cf.draw(np.zeros((0, 5)), 1.0, (20, 30), 2.0, .01).shape == (20, 30, 3)


def test_kiegett_csillag_feher_maggal_es_a_sajat_szinevel():
    """A kiégett kék csillag fényét az ép széléből becsli: többet, mint ami látszik, és a színe kék marad."""
    yy, xx = np.mgrid[:300, :300].astype(np.float32)
    g = np.random.default_rng(1)
    img = np.zeros((300, 300, 3), np.float32)
    for x, y in [(40 + 44 * i, 40 + 44 * j) for i in range(6) for j in range(6) if (i, j) != (2, 2)]:
        img += (200 * np.exp(-2.7726 * ((xx - x) ** 2 + (yy - y) ** 2) / 9))[:, :, None]
    img += (9000 * np.exp(-2.7726 * ((xx - 128) ** 2 + (yy - 128) ** 2) / 9))[:, :, None] * np.float32([.6, .9, 1.9])
    img = np.minimum(img + g.normal(0, 1, img.shape).astype(np.float32), TOP)
    code = np.clip((img + 12) / (TOP + 12) * 65534 + 1.5, 1, 65535).astype(np.uint16)
    meta = dict(lo=-12., top=TOP, zaj=1.0, fwhm=3.0)
    full, base, new, hit, psf = split(code, meta)
    found, _ = cf.measure(full, new, hit, meta, psf)
    q = found[np.hypot(found[:, 0] - 128, found[:, 1] - 128).argmin()]
    assert q[4] > 1.3 * q[2] and q[2:] @ W > 1.3 * np.maximum(full - new, 0)[108:149, 108:149].sum((0, 1)) @ W / TOP
    core = cf.draw(found, 1.0, (300, 300), psf["rovid"], .62 / TOP)[128, 128]
    assert core.min() > .7 and core.max() <= 1


def test_savokban_is_ugyanaz(monkeypatch):
    code, meta, _, _ = sky(size=(1500, 500), n=120, knots=False)
    for kerek in (0, 1):
        p = look(zaj=.5, szin=.5, kulon=1, kerek=kerek)
        whole = z.render(code, meta, p).astype(int)
        with monkeypatch.context() as m:
            m.setattr(z, "STRIP", 512)
            strips = z.render(code, meta, p).astype(int)
        d = np.abs(whole - strips)
        assert np.percentile(d, 99.5) <= 2 and d.mean() < .15, kerek


@pytest.mark.parametrize("kerek", (0, 1))
def test_bongeszonek_kuldott_reteg(tmp_path, kerek):
    """A böngésző a két rétegből ugyanazt a képet rakja össze, mint a szerver."""
    if not shutil.which("node"):
        pytest.skip("nincs node")
    code, meta, _, _ = sky(size=(420, 360), n=40, knots=False)
    img, _ = z.decode(code, meta)
    z.save_linear(str(tmp_path), img, np.ones(img.shape[:2], np.float32), np.ones(3), meta["fwhm"])
    s = z.Session()
    js = open(os.path.join(os.path.dirname(z.__file__), "web", "szerkeszto.js"), encoding="utf-8").read()
    a = js.index("const HUE=")
    js = js[a:js.index("project.edit=", a)]
    for more in ({}, dict(csero=1.0, cstelit=2.4, hofok=.4, arny=-.2), dict(csero=.05, kiemel=.6, sima=.0, telit=2.0), dict(csero=.35, cstelit=0.0, fekete=.15)):
        p = look(zaj=.5, szin=.5, kulon=1, kerek=kerek, csmeret=1.2, **more)
        d, scale, _ = s.blend(str(tmp_path), 1, p)
        at, light, f = s.stars(str(tmp_path), 1, p)
        assert at.dtype == np.dtype("<u4") and light.shape == (len(at), 3) and 0 < len(at) < .4 * d.shape[0] * d.shape[1]
        cs = np.zeros((d.shape[0] * d.shape[1], 3), "<u2")
        cs[at] = light
        d.tofile(tmp_path / "d.bin")
        cs.tofile(tmp_path / "c.bin")
        run = js + (f"const fs=require('fs'),R=n=>{{const B=fs.readFileSync('{tmp_path}/'+n);return new Uint16Array(B.buffer,B.byteOffset,B.length/2)}},d=R('d.bin'),o=new Uint8ClampedArray(d.length/3*4);"
                    f"render(d,{json.dumps(p)},o,R('c.bin'),{f});fs.writeFileSync('{tmp_path}/o.bin',Buffer.from(o.buffer));")
        subprocess.run(["node", "-e", run], check=True)
        web = np.fromfile(tmp_path / "o.bin", np.uint8).reshape(*d.shape[:2], 4)[:, :, :3].astype(int)
        want = (z.picture(s.parts, p) * 255 + .5).astype(int)
        assert np.abs(web - want).max() <= 2
    assert s.stars(str(tmp_path), 2, p) is None and s.stars(str(tmp_path), 1, look()) is None


def test_lepesek_es_retegek_kulon_csillagokkal(parts, tmp_path):
    code, meta, _, p, c = parts
    final, plain, stars = (q.astype(np.float32) / 65535 for q in z.layers(code, meta, p)[:3])
    assert np.abs(1 - (1 - plain) * (1 - stars) - final).max() < .01
    img, _ = z.decode(code, meta)
    z.save_linear(str(tmp_path), img, np.ones(img.shape[:2], np.float32), np.ones(3), meta["fwhm"])
    s = z.Session()
    for kerek in (0, 1):
        q = {**p, "kerek": kerek}
        s.blend(str(tmp_path), 1, q)
        sheet = s.steps(str(tmp_path), 1, q)
        box = z.window(s.parts)
        want = cv2.resize(z.picture(s.parts, q)[box], (320, 200), interpolation=cv2.INTER_AREA).clip(0, 1) * 255
        assert np.abs(sheet[200 * (len(z.STEPS) - 1):200 * len(z.STEPS)].astype(np.float32) - want).mean() < .8


def test_kulon_ut_nelkul_semmi_sem_valtozik(parts):
    """A régi beállítások az új kulcsokkal is ugyanazt a képet adják."""
    code, meta, *_ = parts
    p = look(zaj=.5, szin=.5, eles=.6, csillag=.4, csszin=.3, telit=1.5)
    c = z.components(code, meta, z.prepare(code, meta, p), p)
    assert c["cs"] is None and (z.picture(c, p) == z.tone(z.mix(c, p), p)).all()
    assert (z.render(code, meta, p) == z.render(code, meta, {**p, "csero": .2, "cstelit": 3.0, "csmeret": .5, "kerek": 1})).all()


def test_rajzolt_csillag_van_e_a_kepen():
    drawn = look(kulon=1, kerek=1)
    assert z.redrawn(drawn) and not z.redrawn(look(kerek=1)) and not z.redrawn(look(kulon=1)) and not z.redrawn({**drawn, "csero": 0}) and not z.redrawn(None)
    assert not z.neural(drawn) and z.neural({**drawn, "halocs": 1})


def glowing(extra=None, level=1.0):
    """Egy fényes csillag halvány, a zajnál gyengébb udvarral, és ugyanaz udvar nélkül. extra: további valódi fény."""
    yy, xx = np.mgrid[:640, :640].astype(np.float32)
    g, d = np.random.default_rng(3), np.hypot(xx - 320, yy - 330)
    img = np.zeros((640, 640, 3), np.float32)
    for x, y in [(70 + 62 * i, 60 + 64 * j) for i in range(9) for j in range(9) if np.hypot(70 + 62 * i - 320, 60 + 64 * j - 330) > 90]:
        img += (90 * np.exp(-2.7726 * ((xx - x) ** 2 + (yy - y) ** 2) / 9))[:, :, None]
    img += (20000 * np.exp(-2.7726 * d ** 2 / 9) + 600 / (1 + (d / 3) ** 2) ** 1.6)[:, :, None]
    halo = level * (12 * np.exp(-d / 18))[:, :, None] * np.float32([.8, .9, 1.4])
    real = np.zeros_like(img) if extra is None else extra(xx, yy)
    full = np.minimum(img + halo + real + g.normal(0, 1, img.shape).astype(np.float32), TOP)
    code = np.clip((full + 12) / (TOP + 12) * 65534 + 1.5, 1, 65535).astype(np.uint16)
    return code, dict(lo=-12., top=TOP, zaj=1.0, fwhm=3.0), real, d


def starless_base(code, meta, **k):
    p = look(zaj=1, szin=1, kulon=1, **k)
    c = z.components(code, meta, z.prepare(code, meta, p), p)
    return z.unstretch(c["a"], meta) @ W


def test_fenyudvar_eltunik_a_csillag_korul():
    code, meta, _, d = glowing()
    near, far = (d > 28) & (d < 50), (d > 150) & (d < 200)
    left = lambda a: float(np.median(a[near]) - np.median(a[far]))
    off, on = starless_base(code, meta, udvar=0), starless_base(code, meta, udvar=1)
    assert left(off) > .5 and abs(left(on)) < .3 * left(off)
    core = d < 12  # a csillag helyén sincs lyuk vagy folt
    assert abs(float(np.median(on[core]) - np.median(on[far]))) < .5


def test_fenyudvar_a_kodot_es_a_galaxist_nem_banja():
    arm = lambda xx, yy: (7 * np.exp(-((xx - 360) / 14) ** 2) * (yy > 200))[:, :, None] * np.float32([1, 1, 1])  # egy kar megy el a csillag mellett
    code, meta, real, d = glowing(arm)
    new = starless_base(code, meta, udvar=1)
    sel = (real @ W > 5) & (d > 40)
    assert np.median(new[sel]) > .8 * np.median((real @ W)[sel])
    cloud = lambda xx, yy: (9 * np.exp(-((xx - 320) ** 2 + (yy - 330) ** 2) / (2 * 110 ** 2)))[:, :, None] * np.float32([1.3, .9, .8])  # lassan fogyó köd
    code, meta, real, d = glowing(cloud, level=0.0)
    off, on = starless_base(code, meta, udvar=0), starless_base(code, meta, udvar=1)
    ring = (d > 30) & (d < 90)
    assert np.median(on[ring]) > .9 * np.median(off[ring])


def test_halvany_galaxist_a_hattersimitas_nem_tunteti_el():
    """Az apró háttérgalaxis alig emelkedik ki a zajból, és csak kétszer szélesebb egy csillagnál: a köd- és galaxiskeresőnek akkor is meg kell látnia, ha a csillagok külön rétegen vannak."""
    spots = [(100 + 90 * i, 130 if i % 2 else 540) for i in range(6)]
    tiny = lambda xx, yy: sum(2 * np.exp(-(((xx - x) / 2.2) ** 2 + ((yy - y) / 3.4) ** 2) / 2) for x, y in spots)[:, :, None] * np.float32([1.1, 1, .9])
    code, meta, _, _ = glowing(tiny)
    for udvar in (0, 1):
        objs = z.prepare(code, meta, look(kulon=1, sima=1, udvar=udvar))["flat"][0]
        seen = [float(objs[y - 3:y + 4, x - 2:x + 3].mean()) for x, y in spots]
        assert min(seen) > .5, seen


def test_fenyudvar_levonasa_savokban_is_varrat_nelkul():
    code, meta, _, _ = glowing()
    p = look(kulon=1)
    spots = z.prepare(code, meta, p)["udvar"]
    assert len(spots) >= 1 and spots.shape[1] == 2 + 13 * cf.RINGS
    whole = cf.dim(np.zeros((640, 640, 3), np.float32), spots)
    parts = np.vstack([cf.dim(np.zeros((160, 640, 3), np.float32), spots, t) for t in range(0, 640, 160)])
    assert np.abs(whole - parts).max() < 1e-4 and whole.min() < -.5
    assert len(z.prepare(code, meta, look(kulon=1, udvar=0))["udvar"]) == 0


def test_alakrol_ismeri_fel_a_csillagot():
    """A levett fényből a csillag alakú darab csillag, a szélesebb vagy elnyúlt csomó nem: így marad meg a galaxisok csillagbölcsője."""
    yy, xx = np.mgrid[:240, :240].astype(np.float32)
    f, s = 3.2, 3.2 / 2.3548
    blob = lambda x, y, a, b: np.exp(-(((xx - x) / a) ** 2 + ((yy - y) / b) ** 2) / 2)
    light = 30 * blob(60, 60, s, s) + 30 * blob(180, 60, 1.6 * s, 1.6 * s) + 30 * blob(60, 180, s, 2.2 * s) + 3 * blob(180, 180, s, s)
    star, knot = cf.starlike(light, f, 1.0)
    assert star[60, 60] > .9 and star[180, 180] > .9 and star[60, 180] < .1 and star[180, 60] < .1
    assert knot[60, 180] > .9 and knot[180, 60] > .9 and star[120, 120] + knot[120, 120] <= 1.001


@pytest.mark.skipif(not z.halo.available("csillag"), reason="nincs modell")
def test_a_csillagleszedo_halo_a_csillagot_viszi_a_csomot_hagyja():
    """Az igazi hálóval: a csillagok eltűnnek, gyűrű és lyuk nélkül, a galaxiskar széles csomói viszont megmaradnak, és a csempék között nincs varrat."""
    g = np.random.default_rng(8)
    yy, xx = np.mgrid[:620, :620].astype(np.float32)
    real = (25 * np.exp(-((xx - 430) / 60) ** 2))[:, :, None] * np.float32([1, 1, 1.1])
    knots = [(430, 80 + 90 * i) for i in range(6)]
    for x, y in knots:
        real = real + (22 * np.exp(-((xx - x) ** 2 + (yy - y) ** 2) / (2 * 3.4 ** 2)))[:, :, None] * np.float32([1, .9, 1.2])
    stars = [(60 + 50 * i, 70 + 120 * j, 10 ** g.uniform(1.3, 3.6)) for i in range(5) for j in range(5)]
    light = sum(a * (1 + ((xx - x) ** 2 + (yy - y) ** 2) / 4.2) ** -3 for x, y, a in stars)[:, :, None] * np.float32([1, 1, 1])
    meta = dict(lo=-12., top=3000., zaj=1.0, fwhm=3.1)
    img = np.minimum(real + light + g.normal(0, 1, real.shape), meta["top"]).astype(np.float32)
    base, _ = z.starless(img, meta)
    y, want = cv2.GaussianBlur(base @ W, (0, 0), 1.2), cv2.GaussianBlur(real @ W, (0, 0), 1.2)
    left = [abs(float(y[b, a] - want[b, a])) / f for a, b, f in stars]
    assert np.median(left) < .03 and max(abs(float(y[b, a] - want[b, a])) for a, b, f in stars) < 6
    top = lambda q, a, b: float(q[b - 2:b + 3, a - 2:a + 3].mean() - np.median(q[b - 30:b + 31, a - 2:a + 3]))
    assert np.median([top(y, a, b) / top(want, a, b) for a, b in knots]) > .8


@pytest.mark.skipif(not z.halo.available("csillag"), reason="nincs modell")
def test_halvany_csillag_nem_tunik_el_a_kesz_keprol():
    """Külön réteg nélkül a csillagok visszafogása a halvány csillagot kitörölné, ha a háló levenné a képről; külön rétegen viszont odavaló."""
    g = np.random.default_rng(6)
    yy, xx = np.mgrid[:420, :420].astype(np.float32)
    spots = [(50 + 64 * i, 50 + 64 * j) for i in range(6) for j in range(6)]
    light = sum((9 if (i + 1) % 6 else 900) * np.exp(-2.7726 * ((xx - x) ** 2 + (yy - y) ** 2) / 3.1 ** 2) for i, (x, y) in enumerate(spots))
    meta = dict(lo=-12., top=3000., zaj=1.0, fwhm=3.1)
    img = (light[:, :, None] + g.normal(0, .6, (420, 420, 3))).astype(np.float32)
    code = np.clip((img - meta["lo"]) / (meta["top"] - meta["lo"]) * 65534 + 1.5, 1, 65535).astype(np.uint16)
    plain, net = (z.render(code, meta, look(csillag=.6, halocs=h)).astype(np.float32) @ W for h in (0, 1))
    dim = [(x, y) for i, (x, y) in enumerate(spots) if (i + 1) % 6]
    rise = lambda q, x, y: float(q[y - 1:y + 2, x - 1:x + 2].mean() - np.median(q[y - 20:y + 21, x - 20:x + 21]))
    assert np.median([rise(net, x, y) / rise(plain, x, y) for x, y in dim]) > .9


def test_ket_csillag_hataran_nincs_sotet_iv(monkeypatch):
    """Egy óriási csillag, amit csak a háló ismer fel, és mellette egy kicsi, amit a hagyományos módszer is: a határukon sem lesz lyuk."""
    yy, xx = np.mgrid[:300, :300].astype(np.float32)
    f, sky_level = 4.0, 40.0
    d = lambda x, y: np.hypot(xx - x, yy - y)
    small = 900 * np.exp(-2.7726 * d(150, 185) ** 2 / f ** 2)
    giant = 60000 * np.exp(-(d(150, 150) / 11) ** 2)
    meta = dict(lo=-12., top=1500., zaj=4.0, fwhm=f)
    img = np.minimum(sky_level + small + giant, meta["top"])[:, :, None].repeat(3, 2).astype(np.float32)
    clear = np.full_like(img, sky_level)
    monkeypatch.setattr(z.halo, "scaled", lambda name, st, fwhm: z.stretch(clear, meta))
    monkeypatch.setattr(z.retegek, "split", lambda i, m, t=0: (np.where((d(150, 185) < 9)[:, :, None], clear, i), (d(150, 185) < 9).astype(np.uint8)))
    base = z.starless(img, meta)[0] @ W
    assert base.min() > sky_level - 6 * meta["zaj"]


def test_paletta_halo_es_nagyitas_mellett_is(monkeypatch):
    """Hubble-színeknél a csillagok a saját színüket kapják; a hálóval levett és a kétszeresre nagyított képen is rajta vannak."""
    code, meta, _, stars = sky(size=(300, 280), n=25, knots=False)
    bright = stars[(stars[:, 2] > 200)][:, :2].round().astype(int)
    natural, hubble = (z.render(code, meta, look(kulon=1, csero=1, zaj=.5, paletta=p)).astype(int) for p in (0, 4))
    assert len(bright) > 2 and all(np.abs(natural[y, x] - hubble[y, x]).max() < 12 for x, y in bright)
    monkeypatch.setattr(z.halo, "available", lambda n: True)
    monkeypatch.setattr(z.halo, "scaled", lambda name, st, fwhm: cv2.medianBlur(st, 5))
    net = z.render(code, meta, look(kulon=1, csero=1, halocs=1)).astype(int)
    assert all(net[y, x].max() > 200 for x, y in bright)
    monkeypatch.setattr(z, "net_sharp", lambda st, meta, stars=False: st)
    big = z.enlarge(code, meta, look(kulon=1, kerek=1, csero=1))
    assert big.shape == (600, 560, 3) and all(big[2 * y:2 * y + 2, 2 * x:2 * x + 2].max() > 200 for x, y in bright)


def test_lapos_kozepu_csillag_nem_lesz_ikercsillag():
    """Telített, lapos közepű csillagon több csúcs is van, mégis egy csillag; két összeérő csillag viszont kettő marad."""
    yy, xx = np.mgrid[:120, :200].astype(np.float32)
    spot = lambda x, y, f, s: f * np.exp(-((xx - x) ** 2 + (yy - y) ** 2) / (2 * s * s))
    lum = np.minimum(spot(50, 60, 900, 4), 300) + np.random.default_rng(0).normal(0, .5, xx.shape).astype(np.float32) + spot(140, 60, 200, 1.6) + spot(146, 60, 150, 1.6)
    stars = np.float64([[47, 58, 14], [53, 62, 14], [50, 61, 13], [140, 60, 7], [146, 60, 7], [100, 20, 4]])
    got = cf._single(stars, lum)
    assert len(got) == 4 and np.hypot(got[:, 0] - 50, got[:, 1] - 60).min() < 1.5
    assert sorted(got[got[:, 0] > 120, 0].round()) == [140, 146]


def test_szel_elmosasa_a_kozepet_meghagyja(parts):
    code, meta, stars, p, c = parts
    base = z.star_light(c, p)
    assert z.star_light(c, {**p, "cslagy": 0.0}) is base
    soft = z.star_light(c, {**p, "cslagy": .6})
    for x, y in stars[(stars[:, 2] > 150) & (stars[:, 2] < 800)][:, :2].round().astype(int):
        assert np.allclose(soft[y, x], base[y, x], rtol=.05)  # a mag marad
        ring = lambda a: float((a @ W)[y - 7:y + 8, x - 7:x + 8][np.hypot(*np.mgrid[-7:8, -7:8]) > 4.5].mean())
        assert ring(soft) > 1.3 * ring(base)  # a széle szélesebb


def test_a_korongban_nem_marad_szemcse():
    """A csillag halvány széle simított: a színes zaj nem rajzol karikát köré."""
    code, meta, nebula, stars = sky(n=60, knots=False, seed=8)
    img, base, new, hit, psf = split(code, meta)
    raw, s = np.maximum(img - new, 0) / TOP, cf.layer(img, new, meta, psf)
    rough = lambda a: float(np.median([np.abs(np.diff(a[y - 6:y + 7, x + 3:x + 7, 0] - a[y - 6:y + 7, x + 3:x + 7, 2], axis=0)).mean() for x, y in stars[stars[:, 2] > 60][:, :2].round().astype(int)]))
    assert rough(s) < .35 * rough(raw)


def test_csillagok_merete_a_felvett_csillagokon():
    """A csúszka a valódi csillagot húzza össze: a közepe és a színe marad, a szomszédja nem tűnik el, a kiégett magja is kisebb lesz."""
    yy, xx = np.mgrid[:240, :320].astype(np.float32)
    star = lambda x, y, f, w, c: f * (1 + ((xx - x) ** 2 + (yy - y) ** 2) / (w / 1.02) ** 2)[:, :, None] ** -3. * np.float32(c)
    blue, red, big = (.6, .9, 1.9), (1.7, .9, .6), (.8, 1, 1.4)
    x = star(60, 60, .02, 3, blue) + star(78, 66, .004, 3, red) + np.minimum(star(200, 120, 9, 4, big), 1)
    x = np.where((x @ W)[:, :, None] > 2e-5, x, 0).astype(np.float32)
    assert cf.shrink(x, 3.0, 1e-5, 1.0) is x
    width = lambda q, a, b, lim: int(((q @ W)[b] > lim).sum())
    for size in (.8, .5):
        y = cf.shrink(x, 3.0, 1e-5, size)
        assert np.isfinite(y).all() and y.min() >= 0
        for u, v in ((60, 60), (78, 66), (200, 120)):
            assert .7 * (x[v, u] @ W) < y[v, u] @ W < 1.05 * (x[v, u] @ W)
            assert np.allclose(y[v, u] / (y[v, u] @ W), x[v, u] / (x[v, u] @ W), atol=.12)
        assert abs(width(y, 0, np.s_[120, 140:260], .5) / width(x, 0, np.s_[120, 140:260], .5) - size) < .15  # a kiégett korong
        assert width(y, 0, np.s_[60, 30:70], .0008) < width(x, 0, np.s_[60, 30:70], .0008)
        rim = (y[120, 200:260] @ W) < .9
        edge = y[120, 200:260][rim][0]
        assert edge[2] > 1.15 * edge[0]  # a színes széle is megmarad


def test_csillagmeret_az_elonezeten_es_a_kesz_kepen(parts, tmp_path):
    code, meta, _, p, _ = parts
    a, b = (z.render(code, meta, {**p, "kerek": 0, "csmeret": q}).astype(int) for q in (1.0, .5))
    assert (b <= a + 2).all() and (a - b).max() > 60  # csak a csillagok fogynak
    far = a.max(2) < 40
    assert np.abs(a - b)[far].mean() < .5
    img, _ = z.decode(code, meta)
    z.save_linear(str(tmp_path), img, np.ones(img.shape[:2], np.float32), np.ones(3), meta["fwhm"])
    s = z.Session()
    s.blend(str(tmp_path), 1, {**p, "kerek": 0, "csmeret": .5})
    small, whole = (s.stars(str(tmp_path), 1, {**p, "kerek": 0, "csmeret": q})[1].astype(float).sum() for q in (.5, 1.0))
    assert small < .7 * whole
