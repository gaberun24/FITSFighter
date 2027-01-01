"""Éles égboltkép-kivágások a nagyító háló tanításához. python eg_letolt.py kimenet
Galaxisok az SDSS r szűrős képeiről, ködök az IPHAS Hα-felméréséről, a CDS hips2fits szolgáltatásán át. Csak égi koordinátát küld el.
A mérésre szánt galaxisok (M 101, M 51, NGC 2903, M 81) és a szomszédaik nincsenek a listában."""
import json
import os
import sys
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from fitsfighter import fitsio  # noqa: E402

SCALE, SIDE = 1.19, 800  # ívmásodperc képpontonként (a Seestar S50 kétszeres rácsa), és a kivágás mérete
GALAXIES = """628 772 2541 2681 2683 2768 2776 2782 2841 2964 3079 3166 3169 3184 3190 3198 3227 3310 3319 3338 3344 3351 3359 3368 3377 3379 3384 3423 3432 3486
3504 3521 3556 3596 3623 3627 3628 3631 3646 3675 3718 3726 3756 3810 3877 3893 3898 3938 3949 3953 3982 3992 4013 4030 4051 4088 4096 4100 4102 4111 4123 4136
4144 4151 4157 4178 4192 4203 4212 4214 4216 4217 4236 4244 4254 4258 4274 4298 4302 4303 4314 4321 4382 4388 4394 4395 4402 4414 4438 4449 4450 4490 4494 4501
4517 4526 4527 4535 4536 4548 4559 4565 4567 4569 4571 4579 4618 4631 4639 4647 4651 4654 4656 4666 4689 4698 4710 4725 4736 4762 4826 5005 5033 5055 5248 5301
5371 5377 5383 5395 5448 5523 5529 5566 5585 5678 5701 5746 5775 5806 5850 5866 5879 5905 5907 5921 5985 6015 6070 6181 7331 7479 7741""".split()
NEBULAE = dict(ngc2174=(92.40, 20.50), rozetta=(97.95, 4.95), ic443=(94.45, 22.60), ngc6888=(303.03, 38.35), ngc7000=(314.70, 44.10), pelikan=(312.75, 44.35), m27=(299.90, 22.72),
               ic1805=(38.20, 61.45), ic1848=(42.80, 60.40), buborek=(350.20, 61.20), ngc7380=(341.80, 58.10), ic1396=(324.70, 57.50), ic405=(79.10, 34.30), ic410=(80.70, 33.40),
               ngc6820=(295.70, 23.10), sh2101=(300.00, 35.30), ic1318=(305.60, 40.30), ic1318b=(304.50, 41.80), ngc7538=(348.40, 61.50), sh2132=(334.70, 56.10),
               sh2155=(344.20, 62.50), ngc2264=(100.25, 9.90), ngc896=(36.30, 62.00), sh2157=(349.00, 60.00), sh2112=(308.50, 45.65), ngc1931=(82.85, 34.25))
STEPS = ((0, 0), (.17, .1), (-.15, .16), (.08, -.2))


def ned(n):
    """Egy NGC-galaxis helye a NED adatbázisból."""
    with urllib.request.urlopen(f"https://ned.ipac.caltech.edu/srs/ObjectLookup?name=NGC{n}", timeout=40) as r:
        p = json.load(r)["Preferred"]["Position"]
    return p["RA"], p["Dec"]


def cut(hips, ra, dec, path):
    q = urllib.parse.urlencode(dict(hips=hips, ra=round(ra, 5), dec=round(dec, 5), fov=round(SIDE * SCALE / 3600, 5), width=SIDE, height=SIDE, projection="TAN", format="fits"))
    with urllib.request.urlopen("https://alasky.cds.unistra.fr/hips-image-services/hips2fits?" + q, timeout=90) as r:
        data = r.read(20_000_000)
    with open(path + ".fits", "wb") as f:
        f.write(data)
    img = np.squeeze(fitsio.read(path + ".fits")[1]).astype(np.float32)
    os.remove(path + ".fits")
    if np.isfinite(img).mean() < .999 or (img == 0).mean() > .02:
        return False
    np.save(path + ".npy", np.nan_to_num(img))
    return True


def job(a):
    kind, name, out = a
    path = os.path.join(out, f"{kind}-{name}")
    if os.path.exists(path + ".npy"):
        return True
    for _ in range(3):
        try:
            if kind == "g":
                return cut("CDS/P/SDSS9/r", *ned(name), path)
            ra, dec = NEBULAE[name[:-2]]
            a, b = STEPS[int(name[-1])]
            return cut("CDS/P/IPHAS/DR2/halpha", ra + a / np.cos(np.radians(dec)), dec + b, path)
        except (OSError, ValueError, KeyError, TypeError) as e:
            err = f"{name}: {type(e).__name__}"
    print(err, flush=True)
    return False


if __name__ == "__main__":
    out = sys.argv[1]
    os.makedirs(out, exist_ok=True)
    jobs = [("g", n, out) for n in GALAXIES[:135]] + [("k", f"{n}_{i}", out) for n in NEBULAE for i in range(len(STEPS)) if i < 3 or n not in ("m27", "ngc1931", "buborek")][:70]
    with ThreadPoolExecutor(4) as ex:
        ok = list(ex.map(job, jobs))
    print(sum(ok[:135]), "galaxis,", sum(ok[135:]), "köd,", round(sum(os.path.getsize(os.path.join(out, f)) for f in os.listdir(out)) / 1e6), "MB")
