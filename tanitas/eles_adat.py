"""Tananyag az élesítőhöz. A mély képek felére kicsinyítve a „jó” minták; ezeket elmossa és valódi zajjal rontja.
python eles_adat.py részstackek mesterképek kimenet"""
import glob
import os
import sys

import cv2
import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from adat import load, merge  # noqa: E402
from fitsfighter import fitsio, preview, stack, szerkeszto  # noqa: E402


def kernel(g, fwhm, ell, ang, beta):
    r = 9
    yy, xx = np.mgrid[-r:r + 1, -r:r + 1].astype(np.float32)
    u, v = xx * np.cos(ang) + yy * np.sin(ang), -xx * np.sin(ang) + yy * np.cos(ang)
    a = fwhm / (2 * np.sqrt(2 ** (1 / beta) - 1))
    k = (1 + (u * u * ell + v * v / ell) / a ** 2) ** -beta
    return (k / k.sum()).astype(np.float32)


def half(x):
    h, w = (n // 2 * 2 for n in x.shape[:2])
    return cv2.resize(x[:h, :w], (w // 2, h // 2), interpolation=cv2.INTER_AREA)


def main(parts, masters, out):
    os.makedirs(out, exist_ok=True)
    g = np.random.default_rng(4)
    deep, bank = {}, []
    for name in sorted(os.listdir(parts)):
        p = load(os.path.join(parts, name))
        n = len(p)
        a, b = merge(p, range(0, n, 2)), merge(p, range(1, n, 2))
        d = (a - b).astype(np.float32)
        d -= cv2.GaussianBlur(d, (0, 0), 20)
        flat = cv2.GaussianBlur(a[:, :, 1], (0, 0), 3)
        dark = flat < np.percentile(flat, 60)
        s = 1.4826 * np.median(np.abs(d[dark]), axis=0)
        # a csillagok nyoma nem zaj: a helyükre máshonnan való zajt tesz
        spot = cv2.dilate((flat > np.percentile(flat, 75)).astype(np.uint8), np.ones((5, 5), np.uint8)) > 0
        z = d / s
        for step in (97, 211, 389, 53):
            z[spot] = np.roll(z, (step, step // 2), (0, 1))[spot]
        z[np.abs(z) > 4.5] = 0
        bank.append(z)
        deep[name] = merge(p, range(n))
    for f in sorted(glob.glob(masters + "/*.fit")):
        name = os.path.basename(f)[:-4]
        if name in deep:
            continue
        x = np.moveaxis(fitsio.read(f)[1].astype(np.float32), 0, 2)
        c = stack.crop_box((x.max(2) > 0).astype(np.float32))
        deep[name] = x[c[1] + 60:c[3] - 60, c[0] + 60:c[2] - 60]
    for name, x in deep.items():
        x = (x - np.median(x[::3, ::3], (0, 1))) * preview.white_balance(x, np.ones(x.shape[:2], bool))
        t = half(x)
        base = float(np.median([1.4826 * np.median(np.abs(t[::2, ::2, c] - np.median(t[::2, ::2, c]))) for c in range(3)]))
        for k in range(6):
            blur = cv2.filter2D(t, -1, kernel(g, g.uniform(2.1, 3.1), g.uniform(.9, 1.12), g.uniform(0, 3.1), g.uniform(2.2, 4.5)), borderType=cv2.BORDER_REFLECT)
            good = cv2.GaussianBlur(t, (0, 0), 0.55)
            noise = bank[int(g.integers(len(bank)))]
            h, w = t.shape[:2]
            rep = np.tile(noise, (h // noise.shape[0] + 2, w // noise.shape[1] + 2, 1))
            i, j = g.integers(0, noise.shape[0]), g.integers(0, noise.shape[1])
            level = base * g.uniform(1.2, 3.0)
            # a fényes részeken a fotonzaj nagyobb
            amp = np.sqrt(1 + np.maximum(blur @ szerkeszto.retegek.WEIGHTS, 0) / (90 * level))[:, :, None]
            bad = blur + rep[i:i + h, j:j + w] * level * amp
            zaj = float(np.median([1.4826 * np.median(np.abs(bad[::2, ::2, c] - np.median(bad[::2, ::2, c]))) for c in range(3)]))
            meta = dict(zaj=zaj, top=max(float(np.percentile(blur, 99.99)), 20 * zaj))
            pair = np.stack([szerkeszto.stretch(bad.astype(np.float32), meta), szerkeszto.stretch(good, meta)])
            np.save(f"{out}/{name}-{k}.npy", (pair * 65535 + .5).astype(np.uint16))
        print(name, t.shape, "kész", flush=True)


if __name__ == "__main__":
    main(*sys.argv[1:4])
