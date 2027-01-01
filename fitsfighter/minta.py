"""Mintaprojekt a bemutatóhoz: egy rajzolt galaxis és róla „készült” nyers képek. Nem valódi felvétel, mindenki gépén ugyanaz készül el belőle.
A képek úgy néznek ki, mint egy kis távcsőé: színmintás érzékelő, zaj, elmozdulás, egy műhold és egy felhős kép, amit a feldolgozó kidob."""
import os
import shutil
from concurrent.futures import ThreadPoolExecutor

import cv2
import numpy as np

from . import db, fajlok, ingest
from .fitsio import _card

W, H, PAD = 1200, 800, 40
COUNT, EXPOSURE, CLOUD, SATELLITE = 16, 20.0, 11, 5  # hány kép, hány másodpercesek, melyik a felhős, melyiken van műhold
HOT = 30  # forró pixelek az érzékelőn
FOLDER = ".minta"  # a ponttal kezdődő mappákat a nyers mappa figyelője kihagyja
KEY = "minta"


def _noise(rng, shape, size):
    """Sima véletlen foltok, 0 körül, 1 szórással."""
    small = rng.normal(0, 1, (shape[0] // size + 3, shape[1] // size + 3)).astype(np.float32)
    big = cv2.resize(small, (small.shape[1] * size, small.shape[0] * size), interpolation=cv2.INTER_CUBIC)[size:size + shape[0], size:size + shape[1]]
    return big / (big.std() + 1e-9)


def galaxy(shape, center, size=1.0, seed=7):
    """Ferdén látszó spirálgalaxis fénye (H, W, 3): sárgás mag, kékes karok, sötét porsávok és rózsaszín csillagbölcsők."""
    rng = np.random.default_rng(seed)
    y, x = np.mgrid[0:shape[0], 0:shape[1]].astype(np.float32)
    a, flat = np.radians(-28), .62
    dx, dy = (x - center[0]) / size, (y - center[1]) / size
    u, v = dx * np.cos(a) + dy * np.sin(a), (-dx * np.sin(a) + dy * np.cos(a)) / flat
    r, t = np.hypot(u, v) + 1e-3, np.arctan2(v, u)
    r = r * (1 + .025 * _noise(rng, shape, 60))
    turn = np.log(np.maximum(r, 6) / 18) / np.tan(np.radians(19))  # logaritmikus spirál

    def threads(along, across):
        """Foltok a spirál mentén elnyújtva: az egyik tengely a kar hossza, a másik a szélessége."""
        tile = _noise(rng, (512, 256), across)
        tile = np.hstack([tile, tile[:, ::-1]])  # körbeérve se legyen varrata
        return cv2.remap(tile, ((t - turn) / (2 * np.pi) % 1 * 511).astype(np.float32), (np.log(r) * along % 511).astype(np.float32), cv2.INTER_LINEAR, borderMode=cv2.BORDER_REFLECT)
    wave = np.cos(2 * (t - turn) + .3 * _noise(rng, shape, 44))
    fine = .5 * threads(150, 6) + .35 * threads(260, 3) + .3 * _noise(rng, shape, 7) + .2 * _noise(rng, shape, 16)
    start = np.clip((r - 12) / 26, 0, 1)
    arm = np.exp(-((1 - wave) / .55) ** 1.25) * start
    spur = np.exp(-((1 - np.cos(4 * (t - turn * .93) + 1.1 + .5 * _noise(rng, shape, 34))) / .5) ** 1.3) * start  # gyengébb mellékágak
    dust = np.exp(-((1 - np.cos(2 * (t - turn) + .5 + .22 * _noise(rng, shape, 26))) / .11) ** 1.1) * np.clip((r - 9) / 16, 0, 1) * np.exp(-r / 120) * np.clip(.8 + .5 * threads(200, 4), 0, 1.4)
    disk = np.exp(-r / 60) * np.clip((240 - r) / 90, 0, 1)
    bulge = np.exp(-(r / 8) ** .85) * 4.2 + .62 * np.exp(-r / 21)
    young = disk * (1.25 * arm + .3 * spur) * np.clip(1 + .25 * fine, .4, 2.2)
    light = bulge[:, :, None] * np.float32([1.10, .97, .78]) + (.42 * disk * np.clip(1 + .12 * fine, .5, 2))[:, :, None] * np.float32([1.04, .97, .88]) + young[:, :, None] * np.float32([.86, .93, 1.24])
    light *= 1 - (.5 * np.clip(dust, 0, 1))[:, :, None] * np.float32([.78, .94, 1.1])
    knots = np.zeros(shape, np.float32)
    inside = np.argwhere((arm > .6) & (fine > .3) & (r > 26) & (r < 175))
    for i in rng.choice(len(inside), 95, replace=False):
        cy, cx = inside[i]
        s, f = rng.uniform(1.3, 2.9) * size, rng.uniform(.12, .62) * np.exp(-r[cy, cx] / 110)
        b = np.s_[max(0, cy - 12):cy + 13, max(0, cx - 12):cx + 13]
        knots[b] += f * np.exp(-((x[b] - cx) ** 2 + (y[b] - cy) ** 2) / (2 * s * s))
    return light + knots[:, :, None] * np.float32([1.35, .62, .92])


def sky(seed=11):
    """Az égbolt fénye a képmezőnél kicsit nagyobb rácson, másodpercenkénti beütésszámban: galaxis, kísérő, csillagok."""
    rng = np.random.default_rng(seed)
    shape = H + 2 * PAD, W + 2 * PAD
    out = galaxy(shape, (shape[1] * .5, shape[0] * .5), 1.55) * 13
    y, x = np.mgrid[0:shape[0], 0:shape[1]].astype(np.float32)
    d = np.hypot((x - shape[1] * .5 - 318) * .8 + (y - shape[0] * .5 + 196) * .5, (y - shape[0] * .5 + 196) * 1.1 - (x - shape[1] * .5 - 318) * .35)
    out += (7 * np.exp(-(d / 7) ** .8))[:, :, None] * np.float32([1.07, .97, .82])
    out = cv2.GaussianBlur(out, (0, 0), 1.25)
    n = 760
    flux, warm = 10 ** (.95 + rng.exponential(.52, n)), rng.normal(0, 1, n)
    for cx, cy, f, c in zip(rng.uniform(5, shape[1] - 5, n), rng.uniform(5, shape[0] - 5, n), np.minimum(flux, 9000), warm):
        k = 7 if f < 300 else 26
        b = np.s_[max(0, int(cy) - k):int(cy) + k + 1, max(0, int(cx) - k):int(cx) + k + 1]
        q = ((x[b] - cx) ** 2 + (y[b] - cy) ** 2) / 2.5 ** 2
        tint = np.float32([1 + .13 * c, 1 - .05 * abs(c), 1 - .14 * c]).clip(.6, 1.5)
        out[b] += (f * .125 * (1 + q) ** -2.9)[:, :, None] * tint
    return out.astype(np.float32)


def frame(light, i, rng_seed=100):
    """Az i. nyers kép: (GRBG színmintás 16 bites kép)."""
    rng = np.random.default_rng(rng_seed + i)
    cloudy = i == CLOUD
    a, dx, dy = np.radians(.06 * i - .4), 5 * np.sin(i * 1.9) + 1.1 * i - 8, 5 * np.cos(i * 1.3) - .9 * i + 7
    c, s = np.cos(a), np.sin(a)
    mx, my = light.shape[1] / 2, light.shape[0] / 2
    M = np.float32([[c, -s, mx - c * W / 2 + s * H / 2 + dx], [s, c, my - s * W / 2 - c * H / 2 + dy]])
    img = cv2.warpAffine(light, M, (W, H), flags=cv2.INTER_CUBIC | cv2.WARP_INVERSE_MAP)
    if cloudy:
        img = cv2.GaussianBlur(img, (0, 0), 2.6) * .22
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    glow = (30 if cloudy else 17) * (1 + .16 * xx / W + .1 * yy / H)  # az ég fénye, egyik sarok felé erősödve
    img = img * np.float32([.97, 1, .95]) + glow[:, :, None] * np.float32([.95, 1, .8])
    color = np.int64([[1, 0], [2, 1]])[yy.astype(int) % 2, xx.astype(int) % 2]
    cfa = np.take_along_axis(img, color[:, :, None], 2)[:, :, 0] * EXPOSURE
    if i == SATELLITE:
        cfa += 900 * np.exp(-((yy - 120 - .34 * xx) / 1.3) ** 2)
    hot = np.random.default_rng(5)
    cfa[hot.integers(0, H, HOT), hot.integers(0, W, HOT)] += hot.uniform(300, 2500, HOT).astype(np.float32)
    cfa += rng.normal(0, 1, cfa.shape).astype(np.float32) * np.sqrt(np.maximum(cfa, 1) * .9 + 90)
    return np.clip(cfa + 400.5, 0, 65535).astype(np.uint16)


def _save(path, cfa, i):
    cards = [("SIMPLE", True), ("BITPIX", 16), ("NAXIS", 2), ("NAXIS1", W), ("NAXIS2", H), ("BZERO", 32768), ("BSCALE", 1), ("IMAGETYP", "Light"), ("OBJECT", "Minta"),
             ("DATE-OBS", f"2026-04-{11 + (i >= COUNT // 2)}T21:{10 + i:02d}:00"), ("EXPTIME", EXPOSURE), ("INSTRUME", "Minta"), ("TELESCOP", "Minta"), ("BAYERPAT", "GRBG")]
    head = ("".join(_card(*c) for c in cards) + "END".ljust(80)).encode("ascii")
    data = (cfa.astype(np.int32) - 32768).astype(">i2").tobytes()
    with open(path, "wb") as f:
        f.write(head + b" " * (-len(head) % 2880) + data + b"\0" * (-len(data) % 2880))


def draw(folder, tick=None):
    """A nyers képek a mappába; ami már megvan, azt nem rajzolja újra."""
    names = [os.path.join(folder, f"minta-{i + 1:02d}.fit") for i in range(COUNT)]
    if all(os.path.isfile(n) for n in names):
        return
    os.makedirs(folder, exist_ok=True)
    light, done = sky(), []

    def one(i):
        _save(names[i] + ".tmp", frame(light, i), i)
        fajlok.replace(names[i] + ".tmp", names[i])
        done.append(i)
        if tick:
            tick(len(done), COUNT)
    with ThreadPoolExecutor(max(1, min(4, (os.cpu_count() or 2) - 1))) as pool:
        list(pool.map(one, range(COUNT)))


# ---- a projekt ----

def place(cfg):
    """A képek helye: az asztali programban a munkakönyvtár nyers mappája, hogy azzal együtt költözzön; a szerveren az csak olvasható."""
    return os.path.join(cfg.raw if cfg.desktop else cfg.cache, FOLDER)


def find(con):
    """A mintaprojekt sora, vagy None."""
    return con.execute("SELECT * FROM projektek WHERE id=? AND torolt=0", (db.get(con, KEY, 0),)).fetchone()


def create(con, cfg, name, tick=None):
    """A mintaprojekt, vagy ha már van, a meglévő. Visszaad: slug."""
    if p := find(con):
        return p["slug"]
    draw(place(cfg), tick)
    p = ingest.new_project(con)
    slug = ingest.bring(con, os.path.realpath(cfg.raw), p, [place(cfg)], "light")["slug"]
    con.execute("UPDATE projektek SET nev=? WHERE id=?", (name, p["id"]))
    db.put(con, KEY, p["id"])
    return slug


def forget(con, cfg, pid):
    """A mintaprojekt törlésekor a rajzolt képei is mennek: ezek nem a felhasználó felvételei."""
    if pid == db.get(con, KEY, 0):
        db.put(con, KEY, 0)
        shutil.rmtree(place(cfg), ignore_errors=True)
