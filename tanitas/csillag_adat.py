"""Csillagmentes, színes hátterek a csillagleszedő háló tanításához. python csillag_adat.py eg_szines_kimenete kimenet [eredeti törlése: 1]
A felmérés képéről a program saját módszere leveszi a csillagokat, kétszeres nagyításban, mert ott elég nagyok hozzá. Ami így marad, arra
kerülnek tanításkor a mesterséges csillagok. Kimenet: (magasság, szélesség, 3) float16, nulla háttérrel, a fényesség zajának egységében."""
import os
import sys
from concurrent.futures import ProcessPoolExecutor

import cv2
import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from fitsfighter import csillagfeny, retegek  # noqa: E402


def noise(x):
    d = (x[1:, 1:] - x[:-1, 1:] - x[1:, :-1] + x[:-1, :-1])[::2, ::2]
    return 1.4826 * float(np.median(np.abs(d - np.median(d)))) / 2 + 1e-12


def job(a):
    src, out, drop = a
    cv2.setNumThreads(1)
    x = np.load(src).astype(np.float32)
    for c in range(3):
        b = cv2.resize(x[:, :, c], (40, 40), interpolation=cv2.INTER_AREA)
        x[:, :, c] = (x[:, :, c] - np.percentile(b, 8)) / noise(x[:, :, c])
    lum = noise(x @ retegek.WEIGHTS)
    x /= lum
    big = cv2.resize(x, None, fx=2, fy=2, interpolation=cv2.INTER_CUBIC)
    meta = dict(zaj=noise(big @ retegek.WEIGHTS) / .62 * 1.6, top=float(np.percentile(big, 99.99)), lo=-12., fwhm=2.3)
    empty = np.zeros(big.shape[:2], bool)
    base, mask = retegek.split(big, meta)
    psf = csillagfeny.shape(big, base, meta)
    new, hit = csillagfeny.clean(big, base, mask, empty, meta, psf)
    y = cv2.resize(new, x.shape[1::-1], interpolation=cv2.INTER_AREA)
    np.save(out, np.clip(y, -60, 60000).astype(np.float16))
    if drop:
        os.remove(src)
    return os.path.basename(src), float(mask.mean()), int(hit.sum()), round(psf["rovid"], 2)


if __name__ == "__main__":
    src, out, drop = sys.argv[1], sys.argv[2], len(sys.argv) > 3
    os.makedirs(out, exist_ok=True)
    jobs = [(os.path.join(src, f), os.path.join(out, f), drop) for f in sorted(os.listdir(src)) if f.endswith(".npy") and not os.path.exists(os.path.join(out, f))]
    with ProcessPoolExecutor(4) as ex:
        for r in ex.map(job, jobs):
            print(*r, flush=True)
    print("kész", len(os.listdir(out)))
