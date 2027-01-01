"""Tananyag a csillagleszedőhöz és a nagyítóhoz, a saját mesterképekből.
python uj_adat.py csillag|nagyit lineáris_képek kimenet
csillag: egy kép csillagtalan rétegére egy másik kép valódi csillagai kerülnek, a minta a csillagtalan réteg;
nagyit: a minta a mély kép, a bemenet ugyanaz félbe kicsinyítve, zajjal, majd visszanagyítva."""
import os
import sys

import cv2
import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from fitsfighter import retegek, szerkeszto as z  # noqa: E402


def load(path):
    code, meta = z.load_linear(path)
    code, meta = np.asarray(code), {k: meta[k] for k in ("lo", "top", "zaj", "fwhm")}
    if meta["fwhm"] > 4.8:  # drizzle-s kép: a hálók 3 pixel körüli csillagokhoz készülnek
        code, meta, _ = z.small(code, meta, max(code.shape[:2]) // 2)
        code = np.asarray(code)
    img, empty = z.decode(code, meta)
    k = z.background(img, empty, meta)
    if k is not None:
        z.flatten(img, k, 0, img.shape[0])
    ys, xs = np.nonzero(~empty)
    s = np.s_[ys.min() + 40:ys.max() - 40, xs.min() + 40:xs.max() - 40]
    return img[s].copy(), meta


def main(kind, src, out):
    os.makedirs(out, exist_ok=True)
    g = np.random.default_rng(11)
    names = sorted(os.listdir(src))
    pics = {n: load(os.path.join(src, n)) for n in names}
    if kind == "csillag":
        plain, stars = {}, {}
        for n, (img, meta) in pics.items():
            base = retegek.split(img, meta)[0]
            a, full = z.stretch(base, meta), z.stretch(img, meta)
            s = np.maximum(retegek.star_layer(full, a), 0)
            y = cv2.GaussianBlur(s @ retegek.WEIGHTS, (0, 0), max(1.0, meta["fwhm"] * .35))
            t = np.clip((y - .03) / .06, 0, 1)
            stars[n] = s * (t * t * (3 - 2 * t))[:, :, None]
            if n[:4] not in ("m-13", "m-35"):  # a halmazok helyén alig marad valódi háttér
                plain[n] = a
        for n, a in plain.items():
            h, w = a.shape[:2]
            others = [m for m in names if m != n and (m != "m-101-ircut" or n == "m-101-ircut")]
            for k in range(9):
                s = stars[others[int(g.integers(len(others)))]]
                s = np.rot90(s, int(g.integers(4)))[::int(g.choice([1, -1]))]
                rep = np.tile(s, (h // s.shape[0] + 2, w // s.shape[1] + 2, 1))
                i, j = int(g.integers(s.shape[0])), int(g.integers(s.shape[1]))
                s = np.clip(rep[i:i + h, j:j + w] * np.float32(g.uniform(.8, 1.15)), 0, 1)
                pair = np.stack([1 - (1 - a) * (1 - s), a])
                np.save(f"{out}/{n}-{k}.npy", (np.clip(pair, 0, 1) * 65535 + .5).astype(np.uint16))
            print(n, a.shape, flush=True)
    else:
        for n, (img, meta) in pics.items():
            h, w = (q // 2 * 2 for q in img.shape[:2])
            img = img[:h, :w]
            for k in range(5):
                x = cv2.GaussianBlur(img, (0, 0), g.uniform(.5, .95))
                x = cv2.resize(x, (w // 2, h // 2), interpolation=cv2.INTER_AREA)
                x = x + g.normal(0, 1, x.shape).astype(np.float32) * np.float32(meta["zaj"] * g.uniform(.1, .6))
                x = cv2.resize(x, (w, h), interpolation=cv2.INTER_CUBIC)
                pair = np.stack([z.stretch(x, meta), z.stretch(cv2.GaussianBlur(img, (0, 0), .45), meta)])
                np.save(f"{out}/{n}-{k}.npy", (pair * 65535 + .5).astype(np.uint16))
            print(n, img.shape, flush=True)


if __name__ == "__main__":
    main(*sys.argv[1:4])
