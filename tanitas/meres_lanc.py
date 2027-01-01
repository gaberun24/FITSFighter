"""A teljes szerkesztőlánc (csillagtalan réteg, élesítés, részletkiemelés, zajszűrés) mérése valódi képen.
Néhány adagból készült képet hasonlít a többi, független adag mély képéhez.
python meres_lanc.py részstackek/m-101-ircut [élesítő modell]   (a modell a fitsfighter/modellek mappában legyen)
egyezés: a kapott részlet és a független mély kép együttjárása rétegenként (1 = minden részlet valódi);
erősség: a valódi részlet hányszorosára nőtt."""
import os
import sys

import cv2
import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from adat import load, merge  # noqa: E402
from fitsfighter import halo, preview, retegek, szerkeszto as z  # noqa: E402

W = retegek.WEIGHTS
parts = load(sys.argv[1])
model = sys.argv[2] if len(sys.argv) > 2 else "eles"
rows = {}


def clean(st, sigma, net):
    n = z._split(st - halo.run("zaj", st)) if net else z.noise_parts(st, sigma)
    return np.clip(st - np.stack([n[0] + n[1], n[0] - .6 * n[1] - .4 * n[2], n[0] + n[2]], 2), 0, 1)


for first in (0, 3, 6):
    for depth in (1, 3):
        a = list(range(first, first + depth))
        x, y = merge(parts, a), merge(parts, [i for i in range(len(parts)) if i not in a])
        gain = preview.white_balance(y, np.ones(x.shape[:2], bool))
        x, y = ((v - np.median(v[::3, ::3], (0, 1))) * gain for v in (x, y))
        x, y = x.astype(np.float32), y.astype(np.float32)
        mad = lambda v: float(np.median([1.4826 * np.median(np.abs(v[::3, ::3, c] - np.median(v[::3, ::3, c]))) for c in range(3)]))
        meta = dict(zaj=mad(x), top=max(float(np.percentile(y[::2, ::2], 99.995)), 20 * mad(x)), fwhm=3.3)
        bx, by = retegek.split(x, meta)[0], retegek.split(y, dict(meta, zaj=mad(y)))[0]
        no = np.zeros(x.shape[:2], bool)
        A, Y = z.stretch(bx, meta), z.stretch(by, meta)
        sig = z.measure(A, no)
        B = z.stretch(z.sharpen(bx, meta), meta)
        sharp = z.measure(B, no)
        N = z.enhance(halo.run(model, A), sharp)
        B = z.enhance(B, sharp)
        ways = {"nyers": A, "csak zajszűrés: hagyományos": clean(A, sig, 0), "csak zajszűrés: háló": clean(A, sig, 1),
                "élesítés + zajszűrés: hagyományos": clean(B, sharp, 0), "élesítés hagyományos + zajszűrő háló": clean(B, sharp, 1),
                "mindkettő háló": clean(N, sharp, 1), "élesítő háló egymagában": N}
        sm = cv2.GaussianBlur(Y @ W, (0, 0), 8)
        gal, dark = sm > np.percentile(sm, 88), sm < np.percentile(sm, 45)
        T = z._wavelets(Y @ W, 5)[0]
        for way, s in ways.items():
            L = z._wavelets(s @ W, 5)[0]
            r = [float((p * q)[gal].mean() / np.sqrt((p * p)[gal].mean() * (q * q)[gal].mean())) for p, q in zip(L, T)]
            g = [float((p * q)[gal].mean() / (q * q)[gal].mean()) for p, q in zip(L, T)]
            rows.setdefault((depth, way), []).append(r + g + [float(np.std((L[1] + L[2])[dark]))])
for (depth, way), v in rows.items():
    v = np.mean(v, 0)
    f = lambda q: " ".join(f"{i:.2f}" for i in q)
    print(f"{depth} adag  {way:38s} egyezés {f(v[:5])}   erősség {f(v[5:10])}   háttér foltossága {v[10] * 1000:.1f}")
