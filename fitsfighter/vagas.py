"""Vágás: a szerkesztőben beállított keret, és az ajánlott keret a képek lefedettségéből. A keret a kép arányában van megadva (0..1)."""
import os
from functools import lru_cache

import cv2
import numpy as np

KEYS = ("vbal", "vfel", "vjobb", "valul")
ENOUGH = 0.3  # ahol a legjobb helyhez képest ennyinél kevesebb kép fedi egymást, ott közel kétszeres a zaj


def cut(img, p):
    """A kép a keret szerint levágva."""
    h, w = img.shape[:2]
    x0, y0, x1, y1 = (min(1.0, max(0.0, float(p.get(k, d)))) for k, d in zip(KEYS, (0, 0, 1, 1)))
    a, b = int(round(x0 * w)), int(round(y0 * h))
    return img[b:max(b + 1, int(round(y1 * h))), a:max(a + 1, int(round(x1 * w)))]


def largest(ok):
    """A legnagyobb téglalap, amelyben minden cella igaz: (bal, felső, jobb, alsó), vagy None."""
    h, w = ok.shape
    best, box, up = 0, None, np.zeros(w + 1, int)
    for y in range(h):
        up[:w] = np.where(ok[y], up[:w] + 1, 0)
        stack = []
        for x in range(w + 1):
            left = x
            while stack and stack[-1][1] >= up[x]:
                left, tall = stack.pop()
                if tall * (x - left) > best:
                    best, box = tall * (x - left), (left, y + 1 - tall, x, y + 1)
            stack.append((left, up[x]))
    return box


@lru_cache(64)
def _suggest(path, stamp):
    cover = np.load(path).astype(np.float32)
    h, w = cover.shape
    k = 140 / max(h, w)
    small = cv2.resize(cover, (max(4, round(w * k)), max(4, round(h * k))), interpolation=cv2.INTER_AREA)
    ok = cv2.medianBlur((small >= ENOUGH * np.percentile(small, 98)).astype(np.uint8), 3) > 0
    box = largest(ok)
    if box is None or (box[2] - box[0]) * (box[3] - box[1]) < 0.15 * ok.size:
        return None
    H, W = ok.shape
    out = [box[0] / W, box[1] / H, box[2] / W, box[3] / H]
    return None if out[0] < .01 and out[1] < .01 and out[2] > .99 and out[3] > .99 else [round(float(v), 4) for v in out]


def suggest(folder):
    """Ajánlott keret a zajos szélek nélkül; None, ha nincs mit levágni vagy nem tudjuk."""
    path = os.path.join(folder, "fedes.npy")
    try:
        return _suggest(path, os.stat(path).st_mtime_ns)
    except (OSError, ValueError):
        return None
