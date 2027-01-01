"""A nagyító háló a sima nagyításhoz és az élesítéshez képest, a tanításból kihagyott M 101-en. python meres_nagyit.py lineáris_képek modellmappa kép.jpg
A mély kép felére kicsinyítve a bemenet, az eredeti a mérce. Az egyezés (korreláció) mutatja, valódi-e a visszahozott részlet:
az élesítés növeli a részlet erejét, de az egyezést csak valódi részlet javítja."""
import os
import sys

import cv2
import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from fitsfighter import halo, retegek, szerkeszto as z  # noqa: E402
from uj_adat import load  # noqa: E402

src, folder, picture = sys.argv[1:4]
halo.FOLDER = folder
img, meta = load(os.path.join(src, "m-101-ircut"))
h, w = (q // 2 * 2 for q in img.shape[:2])
img = img[:h, :w]
W, blur = retegek.WEIGHTS, lambda a, s: cv2.GaussianBlur(a, (0, 0), s)
g = np.random.default_rng(5)
truth = z.stretch(img, meta)
lum = truth @ W
base = z.stretch(retegek.split(img, meta)[0], meta) @ W
sky = float(np.median(blur(base, 12)))
gal = blur(base, 12) > sky + .06
star = cv2.dilate(((lum - base) > .15).astype(np.uint8), np.ones((5, 5), np.uint8)) > 0
for noise in (0, .3):
    low = cv2.resize(blur(img, .7), (w // 2, h // 2), interpolation=cv2.INTER_AREA)
    low = low + g.normal(0, 1, low.shape).astype(np.float32) * np.float32(meta["zaj"] * noise)
    up = {n: z.stretch(cv2.resize(low, (w, h), interpolation=k), meta) for n, k in (("köbös", cv2.INTER_CUBIC), ("Lánczos", cv2.INTER_LANCZOS4))}
    cub = cv2.resize(low, (w, h), interpolation=cv2.INTER_CUBIC)
    up["köbös + élesítés"] = z.stretch(z.sharpen(cub, meta), meta)
    up["háló"] = halo.run("nagyit", up["köbös"])
    print(f"hozzáadott zaj: {noise} | hiba a köböshöz képest / egyezés a legfinomabb rétegben / a következőben")
    for area, sel in (("csillagok", star), ("galaxis", gal & ~star), ("háttér", ~gal & ~star)):
        ref, row = None, []
        for n, o in up.items():
            y = o @ W
            e = np.sqrt(((y - lum)[sel] ** 2).mean())
            ref = ref or e
            c = [np.corrcoef((blur(y, a) - blur(y, b) if a else y - blur(y, b))[sel], (blur(lum, a) - blur(lum, b) if a else lum - blur(lum, b))[sel])[0, 1] for a, b in ((0, 1), (1, 2))]
            row.append(f"{n} {e / ref:.2f} / {c[0]:.3f} / {c[1]:.3f}")
        print(f"  {area:10s}", "   ".join(row))
cy, cx = np.unravel_index(blur(np.where(gal, base, 0).astype(np.float32), 40).argmax(), base.shape)
cut = lambda a, s=230: cv2.resize(a[cy - s // 2:cy + s // 2, cx - s // 2:cx + s // 2], None, fx=2, fy=2, interpolation=cv2.INTER_NEAREST)
cv2.imwrite(picture, (np.clip(np.hstack([cut(q) for q in (truth, up["köbös"], up["köbös + élesítés"], up["háló"])]), 0, 1)[:, :, ::-1] * 255).astype(np.uint8), [1, 93])
