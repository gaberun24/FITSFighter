"""A zajszűrők összehasonlítása egy sosem látott célponton: egyetlen adag szűrve, a többi adag összegéhez mérve.
python meres.py részstackek/m-101-ircut [modellnév]"""
import os
import sys

import cv2
import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from adat import load, pair  # noqa: E402
from fitsfighter import halo, szerkeszto as z  # noqa: E402

parts = load(sys.argv[1])
name = sys.argv[2] if len(sys.argv) > 2 else "zaj"
rows = {}
for first in (0, 3, 6):
    for depth in (1, 3):
        a = list(range(first, first + depth))
        x, y = pair(parts, a, [i for i in range(len(parts)) if i not in a])
        sig = z.measure(x, np.zeros(x.shape[:2], bool))
        n = z.noise_parts(x, sig)
        wave = x.copy()
        wave[:, :, 0] -= n[0] + n[1]
        wave[:, :, 1] -= n[0] - .6 * n[1] - .4 * n[2]
        wave[:, :, 2] -= n[0] + n[2]
        ways = {"szűrés nélkül": x, "hagyományos": np.clip(wave, 0, 1), "háló": halo.run(name, x)}
        sm = cv2.GaussianBlur(y @ z.retegek.WEIGHTS, (0, 0), 8)
        areas = {"galaxis": sm > np.percentile(sm, 88), "háttér": sm < np.percentile(sm, 45)}
        T = z._wavelets(y @ z.retegek.WEIGHTS, 5)[0]
        for way, s in ways.items():
            L = z._wavelets(s @ z.retegek.WEIGHTS, 5)[0]
            for area, m in areas.items():
                e = [float(np.mean((p - q)[m] ** 2)) for p, q in zip(L, T)]
                c = float(np.mean(((s - s @ z.retegek.WEIGHTS[:, None]) - (y - y @ z.retegek.WEIGHTS[:, None]))[m] ** 2))
                keep = [float((p * q)[m].sum() / (q * q)[m].sum()) for p, q in zip(L, T)]
                rows.setdefault((depth, area, way), []).append([sum(e[:2]), sum(e[2:]), c, keep[1], keep[2]])
# színhűség: a széles, valódi színek megmaradása (1 = tökéletes), a galaxis és a köd helyén
if len(sys.argv) > 3:
    for path in sys.argv[3:]:
        q = load(path)
        x, y = pair(q, [0], list(range(1, len(q))))
        n = z.noise_parts(x, z.measure(x, np.zeros(x.shape[:2], bool)))
        wave = x - np.stack([n[0] + n[1], n[0] - .6 * n[1] - .4 * n[2], n[0] + n[2]], 2)
        m = cv2.GaussianBlur(y @ z.retegek.WEIGHTS, (0, 0), 8)
        m = (m > .3) & (m < .9)
        for way, s in {"szűrés nélkül": x, "hagyományos": wave, "háló": halo.run(name, x)}.items():
            out = []
            for sig in (5, 14):
                c = lambda v: cv2.GaussianBlur(v - (v @ z.retegek.WEIGHTS)[:, :, None], (0, 0), sig)
                a, b = c(s)[m], c(y)[m]
                out.append((float((a * b).sum() / (b * b).sum()), float(np.sqrt(np.mean((a - b) ** 2) / np.mean(b ** 2)))))
            print(os.path.basename(path), f"{way:14s} szín megmarad {out[0][0]:.3f} / {out[1][0]:.3f}  színhiba {out[0][1]:.3f} / {out[1][1]:.3f}")
for depth in (1, 3):
    for area in ("galaxis", "háttér"):
        base = np.mean(rows[depth, area, "szűrés nélkül"], 0)
        for way in ("szűrés nélkül", "hagyományos", "háló"):
            r = np.mean(rows[depth, area, way], 0)
            q = r[:3] / base[:3]
            print(f"{depth} adag, {area:8s} {way:14s} finom hiba {q[0]:.3f}  szerkezet hibája {q[1]:.3f}  színhiba {q[2]:.3f}" + (f"  megtartott részlet {r[3]:.2f} / {r[4]:.2f}" if area == "galaxis" else ""))
