"""Tanítóképek a saját részstackekből: a bemenet néhány adag, a minta az összes többi adag összege.
Használat: python adat.py részstackek_mappája kimenet"""
import glob
import os
import sys

import cv2
import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from fitsfighter import preview, stack, szerkeszto  # noqa: E402


def load(folder):
    parts = [stack.load_part(p) for p in sorted(glob.glob(folder + "/adag-*.bin"), key=lambda p: int(p.split("-")[-2]))]
    x0, y0 = max(p["x0"] for p in parts), max(p["y0"] for p in parts)
    x1 = min(p["x0"] + p["S"].shape[1] for p in parts)
    y1 = min(p["y0"] + p["S"].shape[0] for p in parts)
    cut = [tuple(p[k][y0 - p["y0"]:y1 - p["y0"], x0 - p["x0"]:x1 - p["x0"]] for k in "SW") for p in parts]
    good = np.all([w[:, :, 1] > .4 * np.median(w[:, :, 1]) for _, w in cut], axis=0)
    rows, cols = good.mean(1), good.mean(0)
    ys, xs = np.nonzero(rows > .93 * rows.max())[0], np.nonzero(cols > .93 * cols.max())[0]
    s = np.s_[ys[0]:ys[-1] + 1, xs[0]:xs[-1] + 1]
    return [(a[s].copy(), b[s].copy()) for a, b in cut]


def merge(parts, pick):
    S, W = sum(parts[i][0] for i in pick), sum(parts[i][1] for i in pick)
    return S / np.maximum(W, 1e-9)


def pair(parts, a, b):
    """(bemenet, minta) a szerkesztő nyújtott képterében, a bemenet zajszintjéhez igazítva."""
    x, y = merge(parts, a), merge(parts, b)
    ok = np.ones(x.shape[:2], bool)
    gain = preview.white_balance(y, ok)
    x, y = (x - np.median(x[::3, ::3], (0, 1))) * gain, (y - np.median(y[::3, ::3], (0, 1))) * gain
    # a két összeg eltérő égi háttere nem tanulható: a lassú különbséget kiveszi
    y += cv2.GaussianBlur(cv2.resize(x - y, None, fx=.125, fy=.125, interpolation=cv2.INTER_AREA), (0, 0), 9).repeat(8, 0).repeat(8, 1)[:x.shape[0], :x.shape[1]] \
        if x.shape[0] % 8 == 0 and x.shape[1] % 8 == 0 else 0
    zaj = float(np.median([1.4826 * np.median(np.abs(x[::3, ::3, c] - np.median(x[::3, ::3, c]))) for c in range(3)]))
    meta = dict(zaj=zaj, top=max(float(np.percentile(y[::2, ::2], 99.995)), 20 * zaj))
    return szerkeszto.stretch(x, meta), szerkeszto.stretch(y, meta)


def main(src, out):
    os.makedirs(out, exist_ok=True)
    g = np.random.default_rng(0)
    for name in sorted(os.listdir(src)):
        parts = load(os.path.join(src, name))
        h, w = (n // 8 * 8 for n in parts[0][0].shape[:2])
        parts = [(s[:h, :w], q[:h, :w]) for s, q in parts]
        n, seen, k = len(parts), set(), 0
        while len(seen) < min(9, 2 ** n - 2) and k < 200:
            k += 1
            m = int(g.integers(1, max(2, n // 2 + 1)))
            a = tuple(sorted(g.choice(n, m, replace=False).tolist()))
            if a in seen:
                continue
            seen.add(a)
            x, y = pair(parts, a, [i for i in range(n) if i not in a])
            np.save(f"{out}/{name}-{len(seen):02d}-{m}of{n}.npy", (np.stack([x, y]) * 65535 + .5).astype(np.uint16))
        print(name, n, "adag", (h, w), len(seen), "pár", flush=True)


if __name__ == "__main__":
    main(*sys.argv[1:3])
