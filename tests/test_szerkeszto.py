import cv2
import numpy as np
import pytest

import synth
from fitsfighter import retegek, szerkeszto as z


@pytest.fixture(scope="module")
def pic(tmp_path_factory):
    """Zajos kép egy galaxissal, csillagokkal és színes háttérátmenettel; mellette a zajmentes változat."""
    g = np.random.default_rng(0)
    h, w = 1000, 640
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    clean = np.zeros((h, w, 3), np.float32)
    clean += (12 * np.exp(-(((xx - 330) / 90) ** 2 + ((yy - 520) / 60) ** 2)))[:, :, None] * np.float32([.8, 1, 1.3])
    for x, y, f in zip(g.uniform(20, w - 20, 90), g.uniform(20, h - 20, 90), 10 ** g.uniform(1.2, 3, 90)):
        a, b = int(y), int(x)
        s = np.s_[max(0, a - 12):a + 13, max(0, b - 12):b + 13]
        clean[s] += (f * np.exp(-((xx[s] - x) ** 2 + (yy[s] - y) ** 2) / (2 * 1.3 ** 2)))[:, :, None] * g.uniform(.7, 1.3, 3).astype(np.float32)
    tilt = ((xx / w - .5) * 3)[:, :, None] * np.float32([1, 0, -1])
    noisy = clean + tilt + g.normal(0, 1, clean.shape).astype(np.float32)
    d = str(tmp_path_factory.mktemp("lin"))
    code, meta = z.save_linear(d, noisy, np.ones((h, w), np.float32), np.ones(3), 2.3548 * 1.3)
    return d, code, meta, clean, noisy


def spread(a):
    return 1.4826 * np.median(np.abs(a - np.median(a)))


def look(**k):
    return {**z.DEFAULT, **k}


def test_alaphelyzet_es_oda_vissza(pic):
    _, code, meta, _, noisy = pic
    back, empty = z.decode(code, meta)
    inside = noisy - np.median(noisy, (0, 1)) < meta["top"] * .95
    assert not empty.any() and np.abs(back - (noisy - np.median(noisy[::1], (0, 1))))[inside].max() < 0.15
    st, _ = z.develop(code, meta, look())
    assert abs(np.median(st) - 0.20) < 0.02


def test_zajszuro_simit_de_a_reszletet_megtartja(pic):
    _, code, meta, clean, _ = pic
    a, _ = z.develop(code, meta, look())
    b, _ = z.develop(code, meta, look(zaj=1, szin=1))
    dark = np.s_[50:300, 300:360]
    assert spread(b[dark]) < 0.5 * spread(a[dark])
    gal = np.s_[480:560, 270:390]
    assert np.abs(b[gal].mean((0, 1)) - a[gal].mean((0, 1))).max() < 0.01
    bright = clean[:, :, 1] > 60
    assert np.abs(b[bright] - a[bright]).mean() < 0.02


def test_elesito_osszehuzza_a_csillagot_gyuru_nelkul(pic):
    _, code, meta, clean, _ = pic
    a, _ = z.decode(code, meta)
    b = z.sharpen(a.copy(), meta)
    spots = clean[:, :, 1].copy()
    gain = []
    while len(gain) < 12 and spots.max() > 25:
        y, x = np.unravel_index(spots.argmax(), spots.shape)
        spots[max(0, y - 20):y + 21, max(0, x - 20):x + 21] = 0
        if clean[y, x, 1] > meta["top"] * .5 or not (15 < y < 985 and 15 < x < 625):
            continue
        s = np.s_[y - 6:y + 7, x - 6:x + 7]
        gain.append(b[s].max() / a[s].max())
        assert b[s].min() > a[s].min() - 6 * meta["zaj"]
    assert len(gain) >= 8 and np.median(gain) > 1.15
    dark = np.s_[50:300, 300:360]
    assert spread(b[dark]) < 1.15 * spread(a[dark])


def test_hatter_kiegyenlites(pic):
    _, code, meta, _, _ = pic
    side = lambda s: np.median(s[:, :120], (0, 1)) - np.median(s[:, -120:], (0, 1))
    a, _ = z.develop(code, meta, look())
    b, _ = z.develop(code, meta, look(hatter=1))
    assert np.abs(side(a)).max() > 0.05 and np.abs(side(b)).max() < 0.012
    assert b[520, 330].min() > b[100, 330].max() + 0.05  # a galaxis megmaradt


def test_savokban_ugyanaz(pic, monkeypatch):
    _, code, meta, _, _ = pic
    p = look(zaj=.7, szin=.9, eles=.5, hatter=1, hdr=.6, csillag=.5, csszin=.7)
    a, _ = z.develop(code, meta, p)
    monkeypatch.setattr(z, "STRIP", 384)
    b, _ = z.develop(code, meta, p)
    d = np.abs(a - b)
    assert np.percentile(d, 99.9) < 2e-3 and d.max() < 0.05


def test_munkamenet_es_mentes_egyezik(pic):
    folder, code, meta, _, _ = pic
    p = look(zaj=.6, szin=.8, eles=.5, telit=1.6, fekete=.1, kozep=1.2, feher=.9, hdr=.5, csillag=.3, csszin=.5)
    s = z.Session(keep=0)
    img, scale, need = s.blend(folder, 1, p)
    live = (z.tone((img.astype(np.float32) - 1) / 65534, p) * 255 + .5).astype(int)
    assert 0 <= need <= .9 and s.blend(folder, 1, look())[2] is None
    assert scale == 1 and np.abs(live - z.render(code, meta, p)).max() <= 1
    s.expire()
    assert s.parts is None


def test_a_karok_szerkezete_nem_mosodik_el(tmp_path):
    """Csomós, sávos galaxis: a szűrés után a karok méretű szerkezet sem lehet távolabb a zajmentes képtől."""
    g = np.random.default_rng(1)
    h, w = 700, 700
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32) - 350
    r, a = np.hypot(xx, yy), np.arctan2(yy, xx)
    arms = 1 + .55 * np.cos(2 * a - r / 22) + .3 * np.cos(9 * a + r / 9)
    clean = np.repeat((9 * np.exp(-r / 110) * arms)[:, :, None], 3, 2).astype(np.float32)
    noisy = clean + g.normal(0, 1, clean.shape).astype(np.float32)
    # azonos skála a két képnek
    code, meta = z.save_linear(str(tmp_path), noisy, np.ones((h, w), np.float32), np.ones(3), 3.0)
    base = z.decode(code, meta)[0]
    truth = z.stretch(clean + np.float32(np.median(base - noisy)), meta)
    before, _ = z.develop(code, meta, look())
    after, _ = z.develop(code, meta, look(zaj=1, szin=1))
    gal = (r > 25) & (r < 230)
    y = lambda s: z._split(s)[0]
    layers = [z._wavelets(y(s), 5)[0] for s in (truth, before, after)]
    error = lambda n, pick: sum(np.mean((layers[n][j] - layers[0][j])[gal] ** 2) for j in pick)
    fine, arm = error(2, (0, 1)) / error(1, (0, 1)), error(2, (2, 3, 4)) / error(1, (2, 3, 4))
    assert fine < 0.4 and arm < 1.0, (fine, arm)
    # az élesítés erősíti a karok kontrasztját, a sötét háttér zaját alig
    sharp, _ = z.develop(code, meta, look(zaj=.4, szin=.9, eles=.7))
    band = lambda s: np.std((z._wavelets(y(s), 4)[0][3])[gal])
    assert band(sharp) > 1.3 * band(before)


def test_csillagok_levalasztasa(pic):
    _, code, meta, clean, _ = pic
    img, _ = z.decode(code, meta)
    base, mask = retegek.split(img, meta)
    full, st = z.stretch(img, meta), z.stretch(base, meta)
    layer = retegek.star_layer(full, st)
    assert np.abs(retegek.screen(st, layer) - full).max() < 1e-4  # visszatéve pontosan az eredeti
    bright = clean[:, :, 1] > 40
    assert mask[bright].mean() > .97 and mask.mean() < .15
    assert np.median(base[bright]) < .1 * np.median(img[bright])
    assert mask[515:526, 325:336].mean() < .5  # a galaxis közepe nem csillag
    less = retegek.shrink(layer, meta["fwhm"])
    assert (less <= np.maximum(layer, 0) + 1e-5).all() and (less.max(2) > .4).sum() < .75 * (layer.max(2) > .4).sum()


def test_elesites_nem_hagy_sotet_gyurut(pic):
    _, code, meta, clean, _ = pic
    a, _ = z.develop(code, meta, look())
    b, _ = z.develop(code, meta, look(eles=1))
    yy, xx = np.mgrid[-12:13, -12:13]
    ring = (np.hypot(xx, yy) > 5) & (np.hypot(xx, yy) < 9)
    spots, drop = clean[:, :, 1].copy(), []
    while len(drop) < 10 and spots.max() > 60:
        y, x = np.unravel_index(spots.argmax(), spots.shape)
        spots[max(0, y - 25):y + 26, max(0, x - 25):x + 26] = 0
        if 15 < y < 984 and 15 < x < 624:
            s = np.s_[y - 12:y + 13, x - 12:x + 13]
            drop.append(np.median(b[s][ring]) - min(np.median(a[s][ring]), .22))
    assert len(drop) >= 5 and np.median(drop) > -.015


def test_hdr_visszahozza_a_magot(tmp_path):
    g = np.random.default_rng(2)
    yy, xx = np.mgrid[0:700, 0:700].astype(np.float32) - 350
    r, a = np.hypot(xx, yy), np.arctan2(yy, xx)
    neb = 900 * np.exp(-r / 45) * (1 + .25 * np.cos(6 * a) * np.clip(r / 25, 0, 1)) + 6 * np.exp(-r / 200)
    img = np.repeat(neb[:, :, None], 3, 2) + g.normal(0, 1, (700, 700, 3)).astype(np.float32)
    code, meta = z.save_linear(str(tmp_path), img.astype(np.float32), np.ones((700, 700), np.float32), np.ones(3), 3.0)
    flat, _ = z.develop(code, meta, look())
    hdr, _ = z.develop(code, meta, look(hdr=1))
    ring = lambda s: np.std(s[(r > 38) & (r < 46)][:, 1])
    core, outer = r < 40, (r > 200) & (r < 300)
    assert flat[core].mean() > .93 and hdr[core].mean() < flat[core].mean() - .05
    assert ring(hdr) > 1.6 * ring(flat)
    assert abs(hdr[outer].mean() - flat[outer].mean()) < .01  # a halvány külső részek nem sötétednek
    p = look(hdr=1, zaj=1)
    assert z.burnt(z.components(code, meta, z.prepare(code, meta, p), p)) > .5


def test_paletta():
    img = np.zeros((4, 4, 3), np.float32) + np.float32([5, 2, 1])
    assert z.palette(img, 0) is img
    hoo, ha, o3 = (z.palette(img, k)[0, 0] for k in (1, 2, 3))
    assert hoo[0] == 5 and abs(hoo[2] - 1.6) < 1e-6 and (ha == 5).all() and np.allclose(o3, 1.6)


def test_drizzle_meretu_kepen_is_hat(pic, tmp_path):
    """Kétszeres léptékű képen ugyanannyira simít és emel ki, mint az eredetin."""
    import cv2
    _, _, _, clean, noisy = pic
    g = np.random.default_rng(5)
    big = cv2.resize(clean, None, fx=2, fy=2, interpolation=cv2.INTER_CUBIC)
    big = big + cv2.GaussianBlur(g.normal(0, 2.4, big.shape).astype(np.float32), (0, 0), .9)
    code, meta = z.save_linear(str(tmp_path), big, np.ones(big.shape[:2], np.float32), np.ones(3), 2.3548 * 2.6)
    assert [len(b) for b in z.bands(meta)] == [5, 6, 6]
    a, _ = z.develop(code, meta, look())
    b, _ = z.develop(code, meta, look(zaj=1, szin=1))
    dark = np.s_[100:600, 600:720]
    assert spread(b[dark]) < .55 * spread(a[dark])


@pytest.fixture(scope="module")
def folt(tmp_path_factory):
    """Galaxis halvány karral, csillagokkal, erős színes háttérfoltok fölött."""
    import cv2
    g = np.random.default_rng(3)
    h, w = 1500, 900
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    gal = 25 * np.exp(-(((xx - 450) / 90) ** 2 + ((yy - 800) / 70) ** 2))
    r = np.hypot(xx - 450, yy - 800)
    arm = 1.3 * np.exp(-((r - 260) / 14) ** 2) * (yy < 740)
    img = np.repeat((gal + arm)[:, :, None], 3, 2)
    for x, y, f in zip(g.uniform(20, w - 20, 120), g.uniform(20, h - 20, 120), 10 ** g.uniform(1.3, 3, 120)):
        a, b = int(y), int(x)
        s = np.s_[max(0, a - 12):a + 13, max(0, b - 12):b + 13]
        img[s] += (f * np.exp(-((xx[s] - x) ** 2 + (yy[s] - y) ** 2) / (2 * 1.3 ** 2)))[:, :, None]
    spots = np.stack([cv2.GaussianBlur(g.normal(0, 1, (h, w)).astype(np.float32), (0, 0), 35) for _ in range(3)], 2)
    img += ((xx / w - .5) * 1.5)[:, :, None] * np.float32([1, .6, -.5])  # lassú, színes átmenet
    img += .3 * spots / spots.std() + g.normal(0, 1, img.shape).astype(np.float32)
    d = str(tmp_path_factory.mktemp("folt"))
    code, meta = z.save_linear(d, img.astype(np.float32), np.ones((h, w), np.float32), np.ones(3), 2.3548 * 1.3)
    return d, code, meta, gal, arm


@pytest.mark.parametrize("hatter", [0, 1])
def test_sima_hatter_egyszinu_de_a_halvany_kar_megmarad(folt, hatter):
    import cv2
    _, code, meta, gal, arm = folt
    p = look(zaj=1, szin=1, hatter=hatter)
    a, b = (cv2.GaussianBlur(z.develop(code, meta, {**p, "sima": v})[0], (0, 0), 4) for v in (0, 1))
    sky = np.zeros(gal.shape, bool)
    sky[40:420, 40:860] = True
    sky &= z.decode(code, meta)[0].max(2) < 5
    sky = cv2.erode(sky.astype(np.uint8), np.ones((25, 25), np.uint8)) > 0
    assert sky.sum() > 5000
    # a foltok eltűnnek, és a háttér színtelen
    assert b[sky].std(0).max() < .15 * a[sky].std(0).max()
    assert abs(np.median(b[sky]) - z.FLAT) < .01 and np.ptp(np.median(b[sky], 0)) < .004
    # a kar kiemelkedése legalább akkora, mint előtte
    on = arm > .8 * arm.max()
    lift = lambda v: np.median((v @ retegek.WEIGHTS)[on]) - np.median((v @ retegek.WEIGHTS)[sky])
    assert lift(b) > .8 * lift(a) > .01
    core = gal > 15
    assert np.abs(b[core] - a[core]).mean() < .05


def test_sima_hatter_savokban_es_reszben(folt, monkeypatch):
    _, code, meta, _, _ = folt
    p = look(zaj=1, szin=1, eles=.5, hatter=1, sima=1)
    whole, _ = z.develop(code, meta, p)
    half, _ = z.develop(code, meta, {**p, "sima": .5})
    none, _ = z.develop(code, meta, {**p, "sima": 0})
    assert (np.median(whole) < np.median(half) < np.median(none))
    monkeypatch.setattr(z, "STRIP", 512)
    strips, _ = z.develop(code, meta, p)
    assert np.percentile(np.abs(whole - strips), 99.9) < .02


def test_sima_hatter_a_kepet_kitolto_kodhoz_nem_nyul(tmp_path):
    import cv2
    g = np.random.default_rng(5)
    h, w = 900, 700
    cloud = cv2.GaussianBlur(g.normal(0, 1, (h, w)).astype(np.float32), (0, 0), 40)
    img = (40 + 60 * (cloud - cloud.min()) / np.ptp(cloud))[:, :, None] * np.float32([1.5, 1, .8])
    img = img.astype(np.float32) + g.normal(0, 1, (h, w, 3)).astype(np.float32)
    code, meta = z.save_linear(str(tmp_path), img, np.ones((h, w), np.float32), np.ones(3), 3.0)
    a, _ = z.develop(code, meta, look())
    b, _ = z.develop(code, meta, look(sima=1))
    assert np.abs(a - b).max() < .02


def test_a_bongeszo_es_a_szerver_ugyanazt_szamolja(tmp_path):
    """A szintek és a telítettség képlete a böngészőben (app.js) és a szerveren egyezik."""
    import json
    import os
    import shutil
    import subprocess
    if not shutil.which("node"):
        pytest.skip("nincs node")
    s = open(os.path.join(os.path.dirname(z.__file__), "web", "szerkeszto.js")).read()
    a = s.index("const HUE=")
    code = s[a:s.index("project.edit=", a)]
    st = np.random.default_rng(1).random((1, 20000, 3)).astype(np.float32)
    st[0, :9000] *= .35
    src, out = tmp_path / "d.bin", tmp_path / "o.bin"
    np.clip(st * 65534 + 1.5, 1, 65535).astype("<u2").tofile(src)
    for p in (look(), look(fekete=.16, kozep=1.28, telit=1.8, sima=1.0), look(fekete=.05, telit=2.2, feher=.92, sima=.6, vilag=.12), look(fekete=.2, sima=1.0, vilag=0.0),
              look(fekete=.12, valodi=1.0), look(fekete=.12, valodi=.7, telit=1.4, sima=1.0, kiemel=.6), look(kiemel=1.0, kozep=1.3, feher=.9),
              look(hofok=.4, arny=-.3), look(hofok=-.6, valodi=.8, telit=1.5, zoldki=.7), look(voros=.8, kek=-1, sarga=.3, cian=1, bibor=-.4, zold=.5, fekete=.1)):
        js = code + f"const fs=require('fs'),B=fs.readFileSync('{src}'),d=new Uint16Array(B.buffer,B.byteOffset,B.length/2),o=new Uint8ClampedArray(d.length/3*4);render(d,{json.dumps(p)},o);fs.writeFileSync('{out}',Buffer.from(o.buffer));"
        subprocess.run(["node", "-e", js], check=True)
        web = np.fromfile(out, np.uint8).reshape(-1, 4)[:, :3].astype(int)
        assert np.abs(web - (z.tone(st, p) * 255 + .5).astype(np.uint8)[0]).max() <= 1


def test_sima_hatter_vilagossaga(folt):
    _, code, meta, _, _ = folt
    for v in (0, .05, .12):
        out = z.render(code, meta, look(zaj=1, szin=1, hatter=1, fekete=.12, telit=1.8, sima=1, vilag=v))
        assert np.abs(np.median(out[40:420], (0, 1)) - 255 * v).max() <= 1


def read_psd(path):
    """Kis PSD-olvasó a leírás szerint: (összeolvasztott kép, [(név, keverés, kép)])."""
    import struct
    import zlib
    b = open(path, "rb").read()
    assert b[:4] == b"8BPS"
    ver, ch, h, w, depth, mode = struct.unpack(">H6xHIIHH", b[4:26])
    assert (ver, ch, depth, mode) == (1, 3, 16, 3)
    i = 26
    for _ in range(2):
        i += 4 + struct.unpack(">I", b[i:i + 4])[0]
    end = i + 4 + struct.unpack(">I", b[i:i + 4])[0]
    assert struct.unpack(">II", b[i + 4:i + 12]) == (0, 0) and b[i + 12:i + 20] == b"8BIMLr16"
    size, i = struct.unpack(">I", b[i + 20:i + 24])[0], i + 24
    assert i + size == end
    n, i, recs = struct.unpack(">h", b[i:i + 2])[0], i + 2, []
    for _ in range(n):
        box = struct.unpack(">4iH", b[i:i + 18])
        i += 18
        sizes = [struct.unpack(">hI", b[i + 6 * k:i + 6 * k + 6]) for k in range(box[4])]
        i += 6 * box[4]
        assert b[i:i + 4] == b"8BIM" and box[:4] == (0, 0, h, w)
        extra = struct.unpack(">I", b[i + 12:i + 16])[0]
        blend, i = b[i + 4:i + 8], i + 16
        k = i + 8
        name = b[k + 1:k + 1 + b[k]].decode()
        i += extra
        recs.append((name, blend, sizes))
    layers = []
    for name, blend, sizes in recs:
        planes = []
        for c, m in sizes:
            assert struct.unpack(">H", b[i:i + 2])[0] == 2
            planes.append(np.frombuffer(zlib.decompress(b[i + 2:i + m]), ">u2").reshape(h, w))
            i += m
        layers.append((name, blend, np.stack(planes, 2)))
    assert struct.unpack(">H", b[end:end + 2])[0] == 0
    return np.frombuffer(b[end + 2:], ">u2").reshape(3, h, w).transpose(1, 2, 0), layers


def test_retegek_osszeteve_a_kesz_kepet_adjak(folt, tmp_path, monkeypatch):
    from fitsfighter import retegfajl
    _, code, meta, _, _ = folt
    for p in (None, look(zaj=1, szin=1, eles=.5, hatter=1, sima=1, fekete=.12, telit=1.8)):
        final, plain, stars, more = z.layers(code, meta, p)
        assert np.abs(final / 257 - z.render(code, meta, p)).max() <= 1.1
        back = 65535 - (65535. - plain) * (65535. - stars) / 65535
        # csak a csillagok korongjában tér el, ahol a nyers zaj sötétebb az objektumnál
        assert np.percentile(np.abs(back - final), 98) < 2 and np.abs(back - final).mean() < 65
        assert np.median(stars) == 0 and stars.max() > 40000 and more == []
    monkeypatch.setattr(z, "STRIP", 512)
    again = z.layers(code, meta, p)
    assert np.percentile(np.abs(again[0].astype(int) - final), 99.9) < 1500
    f = str(tmp_path / "x.psd")
    retegfajl.write_psd(f, final, [("Objektum", b"norm", plain), ("Csillagok", b"scrn", stars)])
    merged, got = read_psd(f)
    assert (merged == final).all() and [(a, b) for a, b, _ in got] == [("Objektum", b"norm"), ("Csillagok", b"scrn")]
    assert (got[0][2] == plain).all() and (got[1][2] == stars).all()


def test_fenyes_csillag_helyen_nem_marad_gyuru():
    """A fényudvar hatványfüggvény szerint messzire nyúlik; egyenletes és lejtős háttéren is el kell tűnnie."""
    g = np.random.default_rng(2)
    h = w = 420
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    d = np.hypot(xx - 210, yy - 210)
    col = np.float32([.8, 1, 1.3])
    star = 3000 * np.exp(-d ** 2 / (2 * 1.4 ** 2)) + 12 * (np.maximum(d, 6) / 14) ** -3.2
    for slope in (0, 6):
        back = slope * np.exp(-((xx - 330) / 150) ** 2)
        img = (star[:, :, None] * col + back[:, :, None] + g.normal(0, 1, (h, w, 3))).astype(np.float32)
        meta = dict(zaj=1.0, top=2000.0, fwhm=3.3)
        base, mask = retegek.split(np.minimum(img, 2000), meta)
        assert mask[210, 210]
        lum = base @ retegek.WEIGHTS - back
        ring = lambda a, b: float(np.median(lum[(d >= a) & (d < b)]))
        assert max(abs(ring(0, 8)), abs(ring(10, 14)), abs(ring(15, 20)), abs(ring(20, 28))) < 1.2, slope


def test_valodi_szinek_visszaadjak_a_linearis_szinaranyt():
    """Fényes és halvány folt ugyanazzal a színnel: a nyújtás elfakítja, a valódi színek visszahozzák."""
    meta = dict(zaj=1.0, top=5000.0)
    col = np.float32([1.4, .9, .65])
    light = np.float32([20, 60, 200, 800])
    st = z.stretch((light[:, None] * col)[None], meta)
    out = z.real_colors(st, .2, 1.0)[0]
    part = lambda a: a / (a @ retegek.WEIGHTS)[:, None]
    true = col / (col @ retegek.WEIGHTS)
    assert np.abs(part(out[:1]) - true).max() < .06 < .25 < np.abs(part(st[0, :1]) - true).max()
    # a fényes részek is színesebbek, amennyire a fehér felső határ engedi
    gap = lambda a: a[:, 0] / a[:, 2]
    assert (gap(out) > gap(st[0]) + .01).all() and out.max() <= 1
    assert np.allclose(z.real_colors(np.full((4, 4, 3), .2, np.float32), .2, 1.0), .2, atol=1e-3)
    up = z.lift_faint(np.full((1, 1, 3), .1, np.float32), .05, .5)[0, 0, 0]
    assert up > .15 and abs(z.lift_faint(np.full((1, 1, 3), .05, np.float32), .05, .5)[0, 0, 0] - .05) < 1e-4


def test_szinhomerseklet_a_hattert_nem_szinezi():
    st = np.full((1, 2, 3), .2, np.float32)
    st[0, 1] = .6
    out = z.balance(st, .2, .5, 0)
    assert np.allclose(out[0, 0], .2, atol=1e-3) and out[0, 1, 0] > .65 > .55 > out[0, 1, 2]
    # a pipetta képlete (szerkeszto.js) visszahozza a semlegest
    light = np.float32([3, 2, 1.2])
    q = .25 + light
    st = (q / (1 + q))[None, None]
    L = np.log2(light)
    back = z.balance(st, .2, float((L[2] - L[0]) / 1.6), float((L[1] - (L[0] + L[2]) / 2) / .75))[0, 0]
    assert np.ptp(back) < 2e-3


def test_oiii_bol_kivonja_a_hidrogent():
    """Hα + Hβ mindenhol, OIII csak a jobb felén: a tiszta OIII-kép a bal oldalon közel üres, lyuk nélkül."""
    g = np.random.default_rng(4)
    h, w = 300, 400
    xx = np.mgrid[0:h, 0:w][1]
    ha = np.full((h, w), 300.) * (1 + .3 * np.sin(xx / 20))
    o3 = np.where(xx > 220, 200., 0.)
    img = np.stack([ha + .05 * o3, .5 * ha + o3, .33 * ha + .6 * o3], 2).astype(np.float32) + g.normal(0, 1, (h, w, 3)).astype(np.float32)
    got = z.leak(img, 1.0)
    assert abs(got[0] - .5) < .03 and abs(got[1] - .33) < .03
    new, old = z.palette(img, 3, got)[:, :, 0], z.palette(img, 3)[:, :, 0]
    ratio = lambda a: float(np.median(a[:, :200]) / np.median(a[:, 240:]))
    assert ratio(new) < .25 < .45 < ratio(old) and new[:, 20:200].min() > 0


def test_csillagkicsinyites_nem_hagy_gyurut(folt):
    _, code, meta, _, _ = folt
    p = {**z.DEFAULT, "zaj": 1.0, "szin": 1.0, "csillag": 1.0}
    c = z.components(np.asarray(code), meta, z.prepare(code, meta, p), p)
    full, small, plain = z.mix(c, {**p, "csillag": 0.0}), z.mix(c, p), z.mix(c, p, stars=False)
    y = lambda a: a @ retegek.WEIGHTS
    star = y(full) > y(plain) + .05
    assert star.sum() > 500 and (y(small) <= y(full) + 1e-4)[star].all() and (y(small) >= y(plain) - 1e-3)[star].all()
    assert np.median((y(small) - y(plain))[star] / (y(full) - y(plain))[star]) < .5


def test_porsav_csak_a_galaxison_belul_sotetit():
    yy, xx = np.mgrid[0:400, 0:400].astype(np.float32)
    r = np.hypot(xx - 200, yy - 200)
    y = np.where(r < 110, .6, .2)
    y[np.abs(r - 60) < 4] -= .12  # sötét gyűrű a korongon belül
    st = np.repeat(y[:, :, None], 3, 2).astype(np.float32)
    d = z.dark_lanes(st, [[.002] * 5] * 3, 3.0)
    assert d[np.abs(r - 60) < 2].min() > .04 and d[r > 125].max() < .005 and d[r < 40].max() < .03


def test_neuralis_halo_dolgozik_e():
    assert z.neural(look(halo=1, zaj=.5)) and z.neural(look(haloe=1, eles=.5)) and not z.neural(look(halo=1, haloe=1)) and not z.neural(None)


def test_hubble_szeru_paletta():
    """Ahol a hidrogén az erős, ott arany (piros > zöld >> kék), ahol az oxigén, ott kék; a csillag színe marad."""
    h, w = 260, 400
    xx = np.mgrid[0:h, 0:w][1]
    ha, o3 = np.where(xx < 200, 300., 30.), np.where(xx < 200, 5., 200.)
    img = np.stack([ha + .05 * o3, .5 * ha + o3, .33 * ha + .6 * o3], 2).astype(np.float32)
    out = z.palette(img, 4, (.5, .33, 1.2), 1.0)
    gold, blue = out[130, 80], out[130, 320]
    assert gold[0] > 1.3 * gold[1] > 4 * gold[2] > 0 and blue[2] > 1.2 * blue[1] > 2 * blue[0]
    g = np.random.default_rng(1)
    yy, xx = np.mgrid[0:500, 0:500].astype(np.float32)
    sky = 40 * np.exp(-((xx - 250) ** 2 + (yy - 250) ** 2) / 9000)[:, :, None] * np.float32([1, .5, .33]) + g.normal(0, 1, (500, 500, 3)).astype(np.float32)
    star = 500 * np.exp(-((xx - 120) ** 2 + (yy - 120) ** 2) / (2 * 1.4 ** 2))
    sky += star[:, :, None] * np.float32([1.3, 1, .6])  # narancs csillag
    meta = dict(lo=-12., top=900., zaj=1.0, fwhm=3.3)
    code = np.clip((sky - meta["lo"]) / (meta["top"] - meta["lo"]) * 65534 + 1.5, 1, 65535).astype(np.uint16)
    out, _ = z.develop(code, meta, look(paletta=4, zaj=1.0))
    ring = out[118:123, 122:125].reshape(-1, 3).mean(0)
    assert ring[0] > ring[2]


def test_csillagleszedo_halo_bekotese(monkeypatch):
    """Utánzott hálóval: ahol nem nyúl a képhez, ott pontosan az eredeti marad, a csillag a külön rétegre kerül, és jelezve van."""
    g = np.random.default_rng(3)
    yy, xx = np.mgrid[0:300, 0:300].astype(np.float32)
    star = 300 * np.exp(-((xx - 150) ** 2 + (yy - 150) ** 2) / (2 * 1.4 ** 2))
    img = (star[:, :, None] * np.float32([1, .8, .6]) + g.normal(0, 1, (300, 300, 3))).astype(np.float32)
    meta = dict(lo=-12., top=900., zaj=1.0, fwhm=3.3)
    spot = (xx - 150) ** 2 + (yy - 150) ** 2 < 14 ** 2
    calls = []

    def fake(name, st):
        calls.append(name)
        return np.where(spot[:, :, None], np.float32(.2), st)

    monkeypatch.setattr(z.halo, "available", lambda n: n == "csillag")
    monkeypatch.setattr(z.halo, "run", fake)
    base = z.starless(img, meta)[0]
    assert np.abs(base - img)[~spot].max() < 1e-3 and base[spot].max() < 4  # a 300 fényű csillag eltűnt, csak a zaj maradt
    code = np.clip((img - meta["lo"]) / (meta["top"] - meta["lo"]) * 65534 + 1.5, 1, 65535).astype(np.uint16)
    for pal in (0, 4):
        calls.clear()
        p = look(halocs=1, csillag=.5, paletta=pal)
        c = z.components(code, meta, z.prepare(code, meta, p), p)
        assert calls == ["csillag"]  # palettánál is elég egyszer futtatni
        assert c["s"][150, 150].max() > .5 and np.abs(c["s"][~spot]).max() < .01
    assert z.neural(look(halocs=1, csillag=.5)) and not z.neural(look(halocs=1)) and not z.neural(look(csillag=.5))


def test_kiirja_hol_tart(monkeypatch):
    """Számolás közben látszik, melyik lépés és melyik háló dolgozik, hányadik résznél; utána üres."""
    from fitsfighter import lepes
    seen = []

    class Net:
        def setInput(self, x):
            self.x = x
            seen.append(lepes.now("proba"))

        def forward(self):
            return self.x

    monkeypatch.setattr(z.halo, "available", lambda n: True)
    monkeypatch.setattr(z.halo, "_nets", {k: Net() for k in ("zaj", "nagyit", "eles", "csillag")})
    code = np.random.default_rng(1).integers(800, 1200, (300, 700, 3)).astype(np.uint16)
    code[150, 150] = code[150, 151] = code[151, 150] = 60000
    meta = dict(lo=-12., top=900., zaj=1.0, fwhm=3.3)
    p = look(halo=1, haloe=1, zaj=1.0, eles=1.0)
    with lepes.watch("proba"):
        z.components(code, meta, z.prepare(code, meta, p), p)
        assert "befejezése" in lepes.now("proba")["lepes"]
    assert {q["lepes"] for q in seen} == {"Neurális zajszűrő", "Neurális élesítő"}
    assert [q["kesz"] for q in seen[:2]] == [0, 1] and seen[0]["ossz"] == 2
    assert lepes.now("proba") == {}
    lepes.tell("senki sem figyeli")  # figyelő nélkül nem csinál semmit
    assert lepes.now("proba") == {}


def test_nagy_kepnel_a_sav_is_latszik(monkeypatch):
    from fitsfighter import lepes
    seen, real = [], z.components

    def spy(*a):
        seen.append(lepes._mine.part)
        return real(*a)

    monkeypatch.setattr(z, "components", spy)
    monkeypatch.setattr(z, "STRIP", 384)
    code = np.random.default_rng(1).integers(800, 1200, (1000, 120, 3)).astype(np.uint16)
    with lepes.watch("proba"):
        z.develop(code, dict(lo=-12., top=900., zaj=1.0, fwhm=3.3), look(zaj=1.0))
    assert seen == [[1, 3], [2, 3], [3, 3]]


def test_halvany_reszek_simitasa():
    """A halvány részen eltűnik a szemcse, a fényes köd rajzolata pontosan a régi marad."""
    g = np.random.default_rng(4)
    yy, xx = np.mgrid[0:400, 0:800].astype(np.float32)
    glow = np.where(xx < 400, 1.0, 60 + 12 * np.sin(xx / 3) * np.sin(yy / 3))
    img = (glow[:, :, None] + g.normal(0, 1, (400, 800, 3))).astype(np.float32)
    meta = dict(lo=-12., top=900., zaj=1.0, fwhm=3.3)
    code = np.clip((img - meta["lo"]) / (meta["top"] - meta["lo"]) * 65534 + 1.5, 1, 65535).astype(np.uint16)
    a, b = (z.develop(code, meta, look(zaj=.4, szin=.4, eles=.6, halk=h))[0] for h in (0, 1))
    grain = lambda o, s: (o - synth_smooth(o))[s].std()
    dim, bright = np.s_[60:340, 60:340], np.s_[60:340, 460:740]
    full, _ = z.develop(code, meta, look(zaj=1.0, szin=1.0, eles=0.0))  # ennél többet a halvány részen sem tesz
    assert np.abs(b - full)[dim].max() < 1e-4 and grain(b, dim) < .7 * grain(a, dim)
    assert np.abs(a - b)[bright].max() < 1e-6
    assert z.neural(look(halo=1, halk=.5)) and not z.neural(look(halk=.5))


def synth_smooth(a):
    return cv2.GaussianBlur(a, (0, 0), 3)


def test_halos_elesites_csak_a_fenyesseghez_nyul(monkeypatch):
    """A színarány képpontonként marad, a kisebb csillagú kép nagyítva kerül a hálóhoz, és ha a háló nem változtat, a kép sem változik."""
    g = np.random.default_rng(4)
    st = np.clip(.4 + .05 * g.normal(0, 1, (200, 210, 3)) + np.float32([.1, 0, -.1]), .05, .8).astype(np.float32)
    seen = []
    monkeypatch.setattr(z.halo, "run", lambda n, x: seen.append((n, x.shape)) or x)
    for f, size in ((3.25, (400, 420, 1)), (6.7, (200, 210, 1))):
        assert np.abs(z.net_sharp(st, dict(fwhm=f), stars=True) - st).max() < 1e-5 and seen[-1] == ("nagyit", size)
    # csillagtalan rétegen az élesítő háló dolgozik, az eredeti rácson; a kétszeres rácson lévő kép felezve, a nagyon kis csillagú nagyítva megy bele
    monkeypatch.setattr(z.halo, "available", lambda n: True)
    for f, size in ((3.25, (200, 210, 1)), (6.5, (100, 105, 1)), (1.625, (400, 420, 1))):
        out = z.net_sharp(st, dict(fwhm=f))
        assert out.shape == st.shape and seen[-1] == ("eles", size) and (f > 5 or np.abs(out - st).max() < 1e-5)
    monkeypatch.setattr(z.halo, "run", lambda n, x: x * 1.1)
    out = z.net_sharp(st, dict(fwhm=3.25))
    assert np.abs(out / st - 1.1).max() < 1e-3


def test_halo_foltjai_az_ures_hatterben():
    """Az üres háttérben a háló foltjai eltűnnek, a halvány csomó és a fényes galaxis élesítése megmarad."""
    meta = dict(lo=-12., top=900., zaj=1.0, fwhm=6.0)
    yy, xx = np.mgrid[0:300, 0:300].astype(np.float32)
    bump = lambda y, x, s: np.exp(-((xx - x) ** 2 + (yy - y) ** 2) / 2 / s ** 2)
    st = z.stretch(np.repeat((40 * bump(150, 230, 30))[:, :, None], 3, 2), meta)
    blot = cv2.GaussianBlur(np.random.default_rng(2).normal(0, 1, (300, 300)).astype(np.float32), (0, 0), 3)
    gain = blot / blot.std() * .003 + .15 * bump(60, 60, 2.5)
    left = gain - z.mottle(st, gain, meta)
    assert np.abs(left[200:290, 10:90]).max() < .1 * np.abs(gain[200:290, 10:90]).max()
    assert abs(left[60, 60] / gain[60, 60] - 1) < .02 and np.abs(left - gain)[140:160, 220:240].max() < 1e-4


def test_nagyitott_kep(monkeypatch):
    """Kétszeres méret, vágva, sávhatár nélkül; a drizzle-s kép mérete marad."""
    monkeypatch.setattr(z.halo, "run", lambda n, x: np.clip(x + .5 * (x - cv2.GaussianBlur(x, (0, 0), 2)[:, :, None]), 0, 1))
    monkeypatch.setattr(z.halo, "available", lambda n: True)
    g = np.random.default_rng(3)
    yy, xx = np.mgrid[0:700, 0:200].astype(np.float32)
    img = 30 * np.exp(-((xx - 100) ** 2 + (yy - 512) ** 2) / 3000)[:, :, None] + g.normal(0, 1, (700, 200, 3))
    code = np.clip((img + 12) / 912 * 65534 + 1.5, 1, 65535).astype(np.uint16)
    meta = dict(lo=-12., top=900., zaj=1.0, fwhm=3.3)
    a = z.enlarge(code, meta, dict(eles=1, telit=1.2))
    assert a.shape == (1400, 400, 3) and a.dtype == np.uint8
    rows = np.abs(np.diff(a.astype(int), axis=0)).mean((1, 2))
    assert rows[1023] < 1.5 * np.median(rows[990:1060])
    assert z.enlarge(code, meta, dict(vbal=.5, valul=.5)).shape == (700, 200, 3)
    assert z.enlarge(code, {**meta, "fwhm": 6.5}, {}).shape == (700, 200, 3)
    small = cv2.resize(a, (200, 700), interpolation=cv2.INTER_AREA).astype(int)
    assert np.abs(small - z.render(code, meta, dict(telit=1.2))).mean() < 6


def test_szinfoltok_a_galaxison():
    """Zöld és bíbor nagy foltok eltűnnek, a mag sárgája, a karok kékje és egy kis kék csomó marad, a fényesség nem változik."""
    g = np.random.default_rng(6)
    yy, xx = np.mgrid[0:700, 0:700].astype(np.float32)
    r = np.hypot(xx - 350, yy - 350)
    lum = 40 * np.exp(-r / 70)
    warm = np.clip(1 - r / 200, 0, 1)[:, :, None]
    true = lum[:, :, None] * (warm * np.float32([1.15, .98, .85]) + (1 - warm) * np.float32([.92, .99, 1.13]))
    knot = 12 * np.exp(-((xx - 350) ** 2 + (yy - 470) ** 2) / 18)
    true += knot[:, :, None] * np.float32([.6, 1, 1.6])
    spot = lambda x, y, s: np.exp(-((xx - x) ** 2 + (yy - y) ** 2) / (2 * s * s))[:, :, None]
    bad = 1.6 * spot(260, 400, 28) * np.float32([-.7, 1, -1.3]) + 1.6 * spot(450, 300, 28) * np.float32([1, -1, .8])
    img = (true + bad + g.normal(0, 1, true.shape)).astype(np.float32)
    meta = dict(lo=-12., top=900., zaj=1.0, fwhm=3.3)
    fix = z.galaxy_colors(img, np.zeros(lum.shape, bool), meta)
    s = lambda a: synth_smooth(synth_smooth(a))
    gal = (lum > 3) & (r > 25)
    assert np.sqrt((s(bad + fix)[gal] ** 2).mean()) < .5 * np.sqrt((s(bad)[gal] ** 2).mean())
    assert np.abs(fix @ np.float32([.3, .5, .2])).max() < 1e-3
    assert np.abs(fix[470, 350]).max() < .35 * 12 and np.abs(fix[340:360, 340:360]).max() < .12 * 40
    assert np.abs(fix[lum < .05]).max() < .05  # az üres háttérhez nem nyúl
    assert z.galaxy_colors(g.normal(0, 1, (400, 400, 3)).astype(np.float32), np.zeros((400, 400), bool), meta) is None
    code = np.clip((img - meta["lo"]) / (meta["top"] - meta["lo"]) * 65534 + 1.5, 1, 65535).astype(np.uint16)
    a, b, c = (z.develop(code, meta, look(folt=f, paletta=p, zaj=.5))[0] for f, p in ((0, 1), (1, 1), (1, 0)))
    assert (a == b).all() and np.abs(c - b).max() > .01  # kétsávos palettánál nem csinál semmit


def test_lepesek_beallitasai():
    """Minden szerkesztési beállítás pontosan egy lépéshez tartozik; a hálók, a paletta és a vágás külön kezeltek."""
    keys = [k for q in z.STEPS for k in q]
    assert len(keys) == len(set(keys)) and set(keys) | {"paletta", "halo", "haloe", "halocs", "kulon", "kerek", "udvar", "vbal", "vfel", "vjobb", "valul"} == set(z.DEFAULT)
    p = {**z.DEFAULT, "zaj": .5, "telit": 2, "fekete": .1, "halo": 1}
    assert z.until(p, 2) == {**z.DEFAULT, "zaj": .5, "halo": 1} and z.until(p, len(z.STEPS)) == p


def test_lepesek_kis_kepei(tmp_path):
    """Az n. kis kép ugyanaz, mint ha a nagy képen csak az első n lépés lenne beállítva."""
    g = np.random.default_rng(5)
    yy, xx = np.mgrid[0:500, 0:640].astype(np.float32)
    img = 25 * np.exp(-((xx - 330) ** 2 + (yy - 210) ** 2) / 9000)[:, :, None] * np.float32([1, .9, .8]) + g.normal(0, 1, (500, 640, 3)).astype(np.float32)
    for x, y in g.uniform(30, 470, (40, 2)):
        img += (g.uniform(20, 300) * np.exp(-((xx - x) ** 2 + (yy - y) ** 2) / 4))[:, :, None]
    z.save_linear(str(tmp_path), img, np.ones((500, 640), np.float32), np.ones(3), 3.3)
    s, p = z.Session(), {**z.DEFAULT, "zaj": .6, "szin": .8, "eles": .7, "csillag": .5, "fekete": .1, "telit": 2.0, "vbal": .25, "vjobb": .75}
    assert s.steps(str(tmp_path), 1, p) is None and s.steps(str(tmp_path), 1, z.DEFAULT).shape == (1600, 320, 3)
    s.blend(str(tmp_path), 1, p)
    sheet = s.steps(str(tmp_path), 1, p)
    assert sheet.shape == (8 * 200, 320, 3) and sheet.dtype == np.uint8 and s.steps(str(tmp_path), 2, p) is None
    box = z.window(s.parts)
    for n in (1, 4, 6):
        q = z.until(p, n)
        whole = z.tone(z.mix(s.parts, q), q)[box]
        want = cv2.resize(whole, (320, 200), interpolation=cv2.INTER_AREA).clip(0, 1) * 255
        assert np.abs(sheet[200 * (n - 1):200 * n].astype(np.float32) - want).mean() < .8, n
    last = sheet[1400:].max(2).max(0) > 12  # a kész kép le van vágva: 640×500 közepe, két oldalt fekete sávval
    assert not last[:50].any() and not last[-50:].any() and last[100:220].any()
