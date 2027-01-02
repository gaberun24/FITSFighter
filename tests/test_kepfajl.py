"""Fényképezőgépek nyers képei, 32 bites FITS, kész stackek és fekete-fehér kamera."""
import dataclasses
import json
import struct
import types

import cv2
import numpy as np
import pytest
import synth
from fastapi.testclient import TestClient

from fitsfighter import fitsio, kepfajl, objektumok, stack, szurok, web, worker
from test_server import H1, SIZE, SKY, drain, env, master, rows, shoot  # noqa: F401  az env közös fixture


def tiff(path, img, text="", software=""):
    """Kis TIFF a Siril szokása szerint: a FITS-fejléc a leírásban van."""
    img = np.moveaxis(img, 0, 2) if img.ndim == 3 else img[:, :, None]
    h, w, n = img.shape
    body, tags = img.astype("<u2").tobytes(), []
    extra, at = b"", 8 + len(body)

    def add(tag, kind, values, raw=None):
        nonlocal extra
        raw = raw if raw is not None else struct.pack("<" + {3: "H", 4: "I"}[kind] * len(values), *values)
        count = len(raw) if kind == 2 else len(values)
        if len(raw) > 4:
            tags.append(struct.pack("<HHII", tag, kind, count, at + len(extra)))
            extra += raw + b"\0" * (len(raw) % 2)
        else:
            tags.append(struct.pack("<HHI", tag, kind, count) + raw.ljust(4, b"\0"))
    add(256, 4, [w]), add(257, 4, [h]), add(258, 3, [16] * n), add(259, 3, [1]), add(262, 3, [2 if n == 3 else 1])
    if text:
        add(270, 2, None, text.encode() + b"\0")
    add(273, 4, [8]), add(277, 3, [n]), add(278, 4, [h]), add(279, 4, [len(body)])
    if software:
        add(305, 2, None, software.encode() + b"\0")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(b"II*\0" + struct.pack("<I", at + len(extra)) + body + extra + struct.pack("<H", len(tags)) + b"".join(tags) + b"\0" * 4)


def exif(**k):
    """Egy NEF eleje: gép, dátum, időzóna, záridő, érzékenység."""
    top, sub, data = [], [], b""
    base = 400
    for tag, v in k.items():
        tag = int(tag[1:], 16)
        if isinstance(v, str):
            raw, kind, n = v.encode() + b"\0", 2, len(v) + 1
        elif isinstance(v, tuple):
            raw, kind, n = struct.pack("<II", *v), 5, 1
        else:
            raw, kind, n = struct.pack("<H", v), 3, 1
        val = raw.ljust(4, b"\0") if len(raw) <= 4 else struct.pack("<I", base + len(data))
        if len(raw) > 4:
            data += raw + b"\0" * (len(raw) % 2)
        (top if tag < 0x8000 else sub).append(struct.pack("<HHI", tag, kind, n) + val)
    top.append(struct.pack("<HHII", 34665, 4, 1, 200))
    pack = lambda q: struct.pack("<H", len(q)) + b"".join(q) + b"\0" * 4
    return (b"II*\0" + struct.pack("<I", 8) + pack(top)).ljust(200, b"\0") + pack(sub).ljust(200, b"\0") + data


class Photo:
    """A LibRaw helyett: a képfájl végére írt számokat adja vissza."""
    color_desc, raw_pattern = b"RGBG", np.array([[0, 1], [3, 2]])

    def __init__(self, path):
        raw = open(path, "rb").read()
        if not raw.startswith(b"II"):
            raise FakeError("x")
        w, h = struct.unpack("<II", raw[-8:])
        self.raw_image_visible = np.frombuffer(raw[-8 - w * h * 2:-8], np.uint16).reshape(h, w)
        self.sizes = types.SimpleNamespace(width=w, height=h, top_margin=0, left_margin=0)
        self.raw_type = "flat"
        self.other = types.SimpleNamespace(iso_speed=0.0, shutter_speed=0.0, focal_length=0.0, timestamp=None)

    raw_color = lambda self, y, x: int(self.raw_pattern[y % 2, x % 2])
    __enter__ = lambda self: self
    __exit__ = lambda self, *a: None


class FakeError(Exception):
    pass


@pytest.fixture
def libraw(monkeypatch):
    fake = types.SimpleNamespace(imread=Photo, LibRawError=FakeError, RawType=types.SimpleNamespace(Flat="flat"))
    monkeypatch.setattr(kepfajl, "_raw", lambda: fake)
    kepfajl._patterns.clear()


def nef(path, cfa, when="2023:11:18 01:23:37", exp=(300, 10)):
    path.parent.mkdir(parents=True, exist_ok=True)
    cfa = cfa.astype(np.uint16)
    path.write_bytes(exif(x10F="NIKON CORPORATION", x110="NIKON Z 6_2", x829A=exp, x8827=6400, x9003=when, x9011="+02:00", x9291="08", x920A=(0, 10))
                     + cfa.tobytes() + struct.pack("<II", *cfa.shape[::-1]))


def test_nef_fejlec(tmp_path, libraw):
    nef(tmp_path / "a.nef", np.arange(48).reshape(6, 8))
    h, a = kepfajl.read(str(tmp_path / "a.nef"))
    assert (h["INSTRUME"], h["BAYERPAT"], h["EXPTIME"], h["ISOSPEED"], h["XPIXSZ"]) == ("Nikon Z6 II", "RGGB", 30.0, 6400.0, 5.94)
    assert h["DATE-OBS"] == "2023-11-17T23:23:37.080" and "FOCALLEN" not in h and "TELESCOP" not in h  # világidőben, és a távcső nem 0 mm-es objektív
    assert a.dtype == np.uint16 and a[5, 7] == 47 and kepfajl.is_raw(h) and not kepfajl.is_stack(h)
    (tmp_path / "b.nef").write_bytes(b"nem kep")
    with pytest.raises(kepfajl.FitsError):
        kepfajl.read_header(str(tmp_path / "b.nef"))
    assert kepfajl.camera("NIKON CORPORATION", "NIKON D7500") == "Nikon D7500" and kepfajl.camera("Canon", "Canon EOS 6D") == "Canon EOS 6D"


def test_olvaso_nelkul(tmp_path, monkeypatch):
    """Ha a fényképolvasó nincs telepítve, a program megmondja, és minden más működik."""
    monkeypatch.setitem(__import__("sys").modules, "rawpy", None)
    nef(tmp_path / "a.nef", np.zeros((6, 8)))
    with pytest.raises(kepfajl.FitsError, match="nincs telepítve"):
        kepfajl.read_header(str(tmp_path / "a.nef"))


def test_nef_projekt_celpont_es_fokusz(env, libraw):
    """NEF-ből kép; a célpontot és a fókuszt kézzel kell megadni, mert a fájlban nincs benne."""
    for i in range(9):
        nef(env.raw / "este" / f"DSC_{i:04d}.nef", synth.frame(SKY, SIZE, rot=.01 * i, shift=(2 * i, i), seed=i, pattern="RGGB")[0], when=f"2023:11:18 01:{i:02d}:37")
    c, w = TestClient(web.create(env)), worker.Worker(env)
    slug = c.post("/api/projektek", headers=H1).json()["slug"]
    r = c.post(f"/api/projekt/{slug}/kepek", json=dict(utak=["este"]), headers=H1).json()
    assert r["uj"] == {"light": 9} and not r["kihagyva"]
    assert c.patch(f"/api/projekt/{slug}/celpont", json=dict(szoveg="ez semmi"), headers=H1).status_code == 404
    got = c.patch(f"/api/projekt/{slug}/celpont", json=dict(szoveg="m42"), headers=H1).json()
    assert got == dict(slug="m-42", nev="M 42")
    slug = got["slug"]
    e = c.get(f"/api/projekt/{slug}/eszlelesek").json()[0]
    assert e["felszereles"]["kamera"] == "Nikon Z6 II" and e["felszereles"]["pixel"] == 5.94 and e["felszereles"]["fokusz"] is None
    c.post(f"/api/projekt/{slug}/indit", headers=H1)
    drain(w)
    assert rows(w, "SELECT kesz_db, ra FROM projektek") == [(9, 83.822)]
    assert rows(w, "SELECT DISTINCT ivmp FROM kepek") == [(None,)]
    assert c.put("/api/felszereles", json=dict(eszkoz=e["eszkoz"], fokusz=530), headers=H1).status_code == 200
    e = c.get(f"/api/projekt/{slug}/eszlelesek").json()[0]["felszereles"]
    assert e["fokusz"] == 530 and "fokusz" in e["kezi"] and abs(e["latoszog"][0] - SIZE[1] * 206.265 * 5.94 / 530 / 3600) < .01
    p = w.con.execute("SELECT * FROM projektek").fetchone()
    assert abs(w.ref(p)["ivmp"] - 206.265 * 5.94 / 530) < 1e-6  # a már kész képhez is odaér


def test_a_megadott_fokusz_az_uj_kepekre_is_ervenyes(env, libraw):
    """Egyszer kell beírni: a később hozzáadott és a mappából felvett képek léptéke is ebből számolódik."""
    shot = lambda folder, k: nef(env.raw / folder / f"DSC_{k}.nef", synth.frame(SKY, SIZE, seed=k, pattern="RGGB")[0], when=f"2023:11:18 0{k}:00:37")
    shot("M 42", 1)
    w, c = worker.Worker(env), TestClient(web.create(env))
    w.next_scan = 0
    w.scanner.scan(w.con), w.scanner.scan(w.con)
    want = 206.265 * 5.94 / 538
    assert c.put("/api/felszereles", json=dict(eszkoz="Nikon Z6 II", fokusz=538), headers=H1).status_code == 200
    shot("M 42", 2)
    w.scanner.scan(w.con), w.scanner.scan(w.con)
    shot("IC 434", 3)
    slug = c.post("/api/projektek", headers=H1).json()["slug"]
    assert c.post(f"/api/projekt/{slug}/kepek", json=dict(utak=["IC 434"]), headers=H1).json()["uj"] == {"light": 1}
    assert [round(q[0], 6) for q in rows(w, "SELECT ivmp FROM kepek ORDER BY id")] == [round(want, 6)] * 3


def test_32_bites_nyers(env, tmp_path):
    """A 0 és 1 közé osztott, sötétképpel már kivont, helyenként negatív képből ugyanaz a stack lesz, mint a 16 bitesből."""
    shoot(env.raw / "a", 8)
    other = dataclasses.replace(env, raw=tmp_path / "ny2", data=tmp_path / "st2", db=tmp_path / "ff2.db", cache=tmp_path / "k2")
    other.raw.mkdir()
    for p in sorted((env.raw / "a").iterdir()):
        h, a = fitsio.read(p)
        x = (a.astype(np.float32) - 480) / 65535
        assert x.min() < 0
        fitsio.write(str(other.raw / p.name), x, [(k, v) for k, v in h.items() if k not in ("SIMPLE", "BITPIX", "BZERO", "BSCALE") and not k.startswith("NAXIS")])
    out = []
    for cfg in (env, other):
        drain(w := worker.Worker(cfg))
        assert rows(w, "SELECT kesz_db FROM projektek") == [(8,)]
        out.append(master(cfg)[1])
    assert out[0].shape == out[1].shape and np.corrcoef(out[0][:, 60:-60, 60:-60].ravel(), out[1][:, 60:-60, 60:-60].ravel())[0, 1] > .999


def test_to16():
    a = np.float32([[0, .5], [1, -.01]])
    b = kepfajl.to16(a)
    assert b.dtype == np.uint16 and b[1, 1] == 0 and b[0, 0] == 655 and b[0, 1] - b[0, 0] == 32768 - 0
    assert kepfajl.to16(np.float32([[100.4, 65535]])).tolist() == [[100, 65535]]
    assert kepfajl.to16(np.uint8([[3]])).dtype == np.uint16


HEAD = "\n".join(["SIMPLE  =                    T / file does conform", "BITPIX  =                  -32 / x", "INSTRUME= 'Uranus-C'", "TELESCOP= 'Evolux 82ED'", "OBJECT  = 'IC 434  '", "RA      =              85.2615",
                  "DEC     =             -2.59055", "EXPTIME =                  120", "STACKCNT=                   19", "LIVETIME=                 2280", "XPIXSZ  =                  2.9",
                  "FOCALLEN=              537.779", "DATE-OBS= '2024-01-03T20:18:48.940000'", "HISTORY {}", "END"])


def test_kesz_tiff_stack(env):
    """Siril-féle TIFF saját projektbe: a célpont, a felszerelés és az összes fény a leírásából jön."""
    rgb = np.stack([synth.frame(SKY, SIZE, seed=s, exp=30)[0] for s in range(3)])
    tiff(env.raw / "result.tif", rgb, HEAD.format("mean stacking"))
    tiff(env.raw / "gorbe.tif", rgb, HEAD.format("GHS pivot: 0.044, amount: 24.68"))
    h, a = kepfajl.read(str(env.raw / "result.tif"))
    assert a.shape == rgb.shape and np.abs(a * 65535 - rgb).max() < .1 and kepfajl.is_stack(h) and not kepfajl.stretched(h)
    assert kepfajl.stretched(kepfajl.read_header(str(env.raw / "gorbe.tif")))
    c, w = TestClient(web.create(env)), worker.Worker(env)
    drain(w)
    assert rows(w, "SELECT COUNT(*) FROM projektek") == [(0,)]  # a mappában talált TIFF magától nem lesz projekt
    slug = c.post("/api/projektek", headers=H1).json()["slug"]
    r = c.post(f"/api/projekt/{slug}/kepek", json=dict(utak=["result.tif", "gorbe.tif"]), headers=H1).json()
    assert not r["uj"] and r["kihagyva"] == [["kész stackből egyszerre csak egyet lehet megnyitni", 2]]
    r = c.post(f"/api/projekt/{slug}/kepek", json=dict(utak=["gorbe.tif"]), headers=H1).json()
    assert r["uj"] == {"stack": 1} and r["slug"] == "ic-434"
    drain(w)
    p = w.con.execute("SELECT * FROM projektek").fetchone()
    assert p["csak_stack"] and p["meret"] and p["nev"] == "IC 434" and json.loads(p["kulso"])["mp"] == 2280 and abs(p["ra"] - 85.2615) < 1e-6
    assert any("már nyújtotta" in q[0] for q in rows(w, "SELECT szoveg FROM naplo"))
    assert c.get(f"/letoltes/{r['slug']}.fit").headers["content-type"] == "image/tiff"
    row = c.get("/api/statisztika").json()[0]
    assert (row["tavcso"], row["mp"], row["nap"]) == ("Evolux 82ED", 2280, "2024-01-03")


def test_nev_a_fajlbol():
    h = kepfajl.from_name("/x/starless_M 33, 2024-01-10, 34x180L, Evolux.tif")
    assert h == {"OBJECT": "M 33", "DATE-OBS": "2024-01-10T21:00:00", "STACKCNT": 34, "EXPTIME": 180.0, "LIVETIME": 6120.0}
    assert objektumok.find("Lófej-köd")[0] == "IC 434" and objektumok.find("rozetta")[0].startswith("NGC") and objektumok.find("xy") is None
    assert objektumok.find("5h35m17s -5°23'28\"") == (None, pytest.approx(83.8208, abs=1e-3), pytest.approx(-5.3911, abs=1e-3))


def test_nev_a_koordinatabol():
    """Ha a képben van égi hely, az dönt, nem a mappa neve."""
    from fitsfighter import ingest
    assert ingest.target("ic434/star_Light_010.fits", dict(OBJECT="star", RA=83.82, DEC=-5.39)) == "M 42"
    assert ingest.target("ic434/star_Light_010.nef", {}) == "IC 434" and ingest.target("2024/Rozetta/lights/DSC_1.NEF", {}, True) == "Rozetta"
    assert ingest.slugify("M 42", "szűrő nélkül") == "m-42" and ingest.slugify("Fátyol-köd", "LP") == "fatyol-kod-lp"


# ---- fekete-fehér kamera ----

def test_szurok():
    names = ("Red", "H-alpha 7nm", "Ha_3nm", "O III 6.5nm", "SII", "Lum", "valami")
    assert [szurok.letter(n) for n in names] == ["R", "H", "H", "O", "S", "L", None]
    assert szurok.from_path("m31/Ha/kep_001.fit") == "Hα" and szurok.from_path("x/m31_R_300s_001.fit") == "R" and szurok.from_path("x/m31.fit") is None
    r = lambda *f: list(szurok.roles(dict(enumerate(f))).values())
    assert r("L") == ["111"] and r("L", "R") == ["111", "111"]  # amíg nincs meg mindhárom szín, fekete-fehér
    assert r("L", "R", "G", "B", "Ha") == ["L", "100", "010", "001", "100"]
    assert r("Ha", "OIII") == ["100", "011"] and r("SII", "Ha", "OIII") == ["100", "010", "001"]
    assert r(None, "Ha") == ["111", "100"]


def mono(folder, flt, n, seed, light, start=20):
    """Fekete-fehér képek egy szűrővel. light: a köd fényessége ezzel a szűrővel; a csillagok minden szűrőben egyformák."""
    folder.mkdir(parents=True, exist_ok=True)
    for i in range(n):
        a = synth.frame(SKY, SIZE, shift=(2 * i, i), seed=seed + i, pattern="MONO", glow=light)[0]
        synth.save(folder / f"{flt}_{i}.fit", a, **{"BAYERPAT": None, "DATE-OBS": f"2025-04-03T{start}:{i:02d}:00", "FILTER": flt, "OBJECT": "M 27", "EXPTIME": 10.0,
                                                    "INSTRUME": "ASI2600MM", "TELESCOP": "Evolux", "IMAGETYP": "Light", "RA": 299.9, "DEC": 22.7})


def middle(img):
    """A köd fényessége csatornánként a széléhez képest."""
    h, w = img.shape[1:]
    c, e = img[:, h // 2 - 25:h // 2 + 25, w // 2 - 25:w // 2 + 25], img[:, 60:110, 60:110]
    return np.median(c, (1, 2)) - np.median(e, (1, 2))


def test_mono_szurok_szinekbe(env):
    """Szűrőnként külön adag, egy közös projekt; amíg kevés a szűrő, szürke, utána színes, és a nyers képeket nem kell újra elővenni."""
    mono(env.raw / "l", "L", 6, 0, 183)
    drain(w := worker.Worker(env))
    slug, = rows(w, "SELECT slug FROM projektek")[0]
    assert rows(w, "SELECT nev, szuro, kesz_db FROM projektek") == [("M 27", "L", 6)] and rows(w, "SELECT DISTINCT bayer FROM kepek") == [("MONO",)]
    a = middle(master(env, slug)[1])
    assert a.min() > 0 and np.ptp(a) < 1e-6
    part = rows(w, "SELECT fajl FROM adagok")[0][0]
    assert stack.load_part(str(env.data / slug / part))["S"].shape[2] == 1
    before = rows(w, "SELECT id, fajl FROM adagok")
    for k, (flt, light, h) in enumerate((("Red", 400, 21), ("Green", 100, 22), ("Blue", 50, 23))):
        mono(env.raw / flt, flt, 6, 20 * (k + 1), light, h)
    drain(w)
    assert rows(w, "SELECT szuro, kesz_db FROM projektek") == [("L R G B", 24)] and rows(w, "SELECT id, fajl FROM adagok WHERE id=1") == before
    r, g, b = middle(master(env, slug)[1])
    assert r > 2.5 * g > 3 * b > 0  # a szín a színszűrőké
    assert abs((r + g + b) / 3 - a[0]) < .15 * a[0]  # az összes fényesség közben nem változik
    c = TestClient(web.create(env))
    e = c.get(f"/api/projekt/{slug}/eszlelesek").json()[0]
    assert sorted(q[0] for q in e["felszereles"]["szurok"]) == ["B", "G", "L", "R"] and e["felszereles"]["bayer"] == "MONO"
    assert len(c.get("/api/statisztika").json()) == 4
    assert json.load(open(env.cache / slug / "linearis.json"))["gain"]


def test_mono_keskenysav(env):
    """Hα és OIII: piros és kékeszöld, a csillagok fehérek maradnak."""
    mono(env.raw / "Ha", "Ha", 6, 0, 400)
    mono(env.raw / "O3", "OIII", 6, 30, 100, 21)
    drain(w := worker.Worker(env))
    slug, = rows(w, "SELECT slug FROM projektek")[0]
    r, g, b = middle(master(env, slug)[1])
    assert r > 3 * g and abs(g - b) < 1e-6 and rows(w, "SELECT szuro FROM projektek") == [("Hα OIII",)]
    assert json.load(open(env.cache / slug / "linearis.json"))["gain"] == [1, 1, 1]


@pytest.mark.parametrize("zoom", (1, 2))
def test_mono_stack(zoom):
    """Az egycsatornás összeadás ugyanazt adja, mint a tiszta kép, a műhold és a forró pixel kiesik."""
    frames = []
    for i in range(12):
        a, H = synth.frame(SKY, SIZE, shift=(3 * i, 2 * i), seed=i, trail=i == 5, pattern="MONO")
        frames.append(dict(cfa=a, plane=stack.background_plane(a, "MONO"), H=H, k=1.0, w=1.0, noise=8.0, bayer="MONO"))
    part = stack.stack_batch(frames, drizzle=zoom)
    assert part["S"].shape[2] == 1 and part["scale"] == zoom
    m = stack.add_part(None, part, role="101")
    img, cover = stack.result(m)
    assert m["S"].shape[2] == 3 and not m["W"][:, :, 1].any() and np.array_equal(m["S"][:, :, 0], m["S"][:, :, 2])
    m = stack.add_part(m, part, -1, role="101")
    assert not m["S"].any() and frames[0]["plane"].shape == (1, 3)


def test_lrgb_zaj():
    """A zajos színes képhez adott tiszta L csökkenti a zajt, a színt nem viszi el."""
    rng = np.random.default_rng(1)
    yy, xx = np.mgrid[0:300, 0:400].astype(np.float32)
    neb = 100 * np.exp(-((xx - 200) ** 2 + (yy - 150) ** 2) / 2 / 40 ** 2)
    img = np.stack([neb * 1.5, neb, neb * .5], 2) + rng.normal(0, 6, (300, 400, 3)).astype(np.float32)
    light, one = neb + rng.normal(0, 1, neb.shape).astype(np.float32), np.ones(neb.shape, np.float32)
    out = szurok.with_light(img.astype(np.float32), one, light.astype(np.float32), one)
    dev = lambda q: float(np.std(q[:40].mean(2)))
    assert dev(out) < .45 * dev(img)
    r, g, b = np.median(out[140:160, 190:210], (0, 1))
    assert 1.35 < r / g < 1.65 and .4 < b / g < .6


def test_stellina_fejlec(tmp_path):
    """A Stellina ezredmásodpercben írja a záridőt: a 10 másodperces kép ne legyen közel három óra."""
    cfa, _ = synth.frame(synth.sky(30, (200, 160)), (200, 160))
    own = dict(INSTRUME="stellina-0a1b2c", EXPOSURE=10000, PIXSZ=2.4, FOCAL=400, TEMP=28.1, EXPTIME=None, TELESCOP=None, FOCALLEN=None, XPIXSZ=None)
    synth.save(tmp_path / "img-0001r.fits", cfa, **own)
    h = kepfajl.read_header(str(tmp_path / "img-0001r.fits"))
    assert (h["EXPTIME"], h["XPIXSZ"], h["FOCALLEN"], h["CCD-TEMP"]) == (10.0, 2.4, 400, 28.1) and kepfajl.is_raw(h)
    synth.save(tmp_path / "mas.fits", cfa, **{**own, "INSTRUME": "ZWO ASI533MC Pro", "EXPOSURE": 300})
    assert "EXPTIME" not in kepfajl.read_header(str(tmp_path / "mas.fits"))  # másnál a szabvány szerinti másodperc marad
