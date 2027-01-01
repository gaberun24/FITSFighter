import numpy as np
import pytest

from fitsfighter import platesolve, stack, valtozas

H, W = 520, 460
WCS = dict(crval=[180., 40.], crpix=[230., 260.], cd=[[-6.6e-4, 0], [0, 6.6e-4]])


def night(path, seed, extra=(), fwhm=3.2, galaxy=True, gain=1.0):
    """Egy részstack: csillagok, galaxis, zaj; extra: [(x, y, fény)] többlet."""
    g, r = np.random.default_rng(seed), np.random.default_rng(1)
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    img = 25 * np.exp(-(((xx - 230) / 45) ** 2 + ((yy - 260) / 30) ** 2)) * (1 + .3 * np.sin(xx / 6)) if galaxy else np.zeros((H, W), np.float32)
    s = fwhm / 2.3548
    for x, y, f in [*zip(r.uniform(20, W - 20, 90), r.uniform(20, H - 20, 90), 10 ** r.uniform(2.3, 4.6, 90)), *extra]:
        img += f / (2 * np.pi * s * s) * np.exp(-((xx - x) ** 2 + (yy - y) ** 2) / (2 * s * s))
    wt = np.full((H, W, 3), 5., np.float32)
    S = (np.repeat(gain * img[:, :, None], 3, 2) + g.normal(0, 1, (H, W, 3))).astype(np.float32) * wt
    stack.save_part(str(path), dict(S=S, W=wt, x0=0, y0=0, scale=1, rejected=0))
    return str(path)


def test_uj_csillagot_megtalal_es_nem_jelez_tevesen(tmp_path):
    sn = (285., 255., 260.)  # a galaxis karjában
    parts = [(night(tmp_path / f"a{i}", 10 + i, fwhm=3.2), 900, "2025-04-03", i * .01) for i in range(3)]
    parts += [(night(tmp_path / f"b{i}", 20 + i, [sn], fwhm=3.7, gain=.8), 900, "2025-04-09", 6 + i * .01) for i in range(2)]
    out = valtozas.analyse(str(tmp_path), parts, (0, 0, W, H, 1), 3.4, WCS, zero=20.0)
    assert out["osszevetheto"] and len(out["uj"]) == 1 and not out["mozog"]
    q = out["uj"][0]
    assert q["nap"] == "2025-04-09" and np.hypot(q["x"] - 285, q["y"] - 255) < 1 and q["kep"].startswith("data:image")
    ra, dec = platesolve.to_sky(WCS, 285, 255)
    assert abs(q["ra"] - ra) < 1e-3 and abs(q["dec"] - dec) < 1e-3
    same = [(p[0].replace("/b", "/a"), *p[1:]) if "/b" in p[0] and False else p for p in parts[:3]]
    clean = [(night(tmp_path / f"c{i}", 40 + i, fwhm=3.7), 900, "2025-04-09", 6 + i * .01) for i in range(2)]
    assert valtozas.analyse(str(tmp_path), same + clean, (0, 0, W, H, 1), 3.4, WCS)["uj"] == []


def test_lassan_mozgo_egitest(tmp_path):
    parts = [(night(tmp_path / f"m{i}", 60 + i, [(100 + 5 * i, 90 + 3 * i, 220.)]), 900, "2025-04-03", i * .02) for i in range(6)]
    out = valtozas.analyse(str(tmp_path), parts, (0, 0, W, H, 1), 3.2, WCS)
    assert not out["osszevetheto"] and len(out["mozog"]) == 1
    m = out["mozog"][0]
    assert m["kep"].startswith("data:image") and m["db"] >= 5 and abs(m["sebesseg"] - np.hypot(5, 3) * 2.376 / (.02 * 1440)) < .05


def test_egy_adagnal_nincs_mit_osszevetni(tmp_path):
    out = valtozas.analyse(str(tmp_path), [(night(tmp_path / "x", 1), 900, "2025-04-03", 0.0)], (0, 0, W, H, 1), 3.2)
    assert out["uj"] == out["mozog"] == [] and not out["osszevetheto"]
