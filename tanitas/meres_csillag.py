"""A csillagleszedő módszerek összevetése saját képeken. python meres_csillag.py lineáris_képek modellmappa [kép.jpg] [új.onnx ...]
Egy kép üres helyeire egy másik kép valódi csillagai kerülnek, udvarral együtt. A mérce maga az eredeti kép: ott tudjuk, mi volt a csillag
alatt. A háló ezeket a képeket nem látta tanuláskor (csak felmérési képeket és mesterséges csillagokat). Kisebb szám a jobb."""
import os
import pickle
import sys
import tempfile
from concurrent.futures import ProcessPoolExecutor

import cv2
import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from fitsfighter import csillagfeny as cf, halo, retegek, szerkeszto as z  # noqa: E402

W = retegek.WEIGHTS
# hasonló csillagméretű párok, különben a kép saját csillagaihoz igazodó módszer a ráadottakat nem ismerné fel
PAIRS = [("m-101-ircut", "m-51-ircut"), ("m-51-ircut", "m-101-ircut"), ("m-81-ircut", "m-35-ircut"), ("ngc-2903-ircut", "m-13-ircut"), ("m-42", "m-81-ircut"), ("m-42-lp", "v569-monocerotis-ircut")]
STORE = os.path.join(tempfile.gettempdir(), "csillagmeres")  # ami a hálótól nem függ, csak egyszer készül el
blur = lambda a, s: cv2.GaussianBlur(a, (0, 0), s)


def load(path, side=1500):
    """A kép közepe teljes felbontásban."""
    code, meta = z.load_linear(path)
    meta.pop("zajminta", None)
    y, x = (max(0, (n - side) // 2) for n in code.shape[:2])
    img, empty = z.decode(np.ascontiguousarray(code[y:y + side, x:x + side]), meta)
    k = z.background(img, empty, meta)
    if k is not None:
        z.flatten(img, k, 0, img.shape[0])
    return img, empty, meta


def classic(img, empty, meta):
    """A külön csillagréteg útja háló nélkül: leszedés, udvar, halvány csillagok."""
    base, mask = retegek.split(img, meta)
    psf = cf.shape(img, base, meta)
    stars = retegek.find_stars(img @ W, meta["zaj"] * .62, meta["fwhm"], meta["top"])
    stars = stars[stars[:, 2] > 2 * meta["fwhm"]]
    spots = cf.glows(lambda a, b, c, d: (img[a:b, c:d], empty[a:b, c:d]), stars[np.argsort(-stars[:, 2])][:120, :2], meta, empty.shape)
    return cf.clean(img, cf.dim(base.copy(), spots), mask, empty, meta, psf)[0]


def scene(src, folder, name, giver):
    path = os.path.join(STORE, f"{name}+{giver}.pkl")
    if os.path.exists(path):
        with open(path, "rb") as f:
            return pickle.load(f)
    img, empty, meta = load(os.path.join(src, name))
    gimg, gempty, gmeta = load(os.path.join(src, giver))
    h, w = img.shape[:2]
    light = np.maximum(gimg - classic(gimg, gempty, gmeta), 0)
    y = blur((light @ W).astype(np.float32), 1)
    light *= np.clip((y / gmeta["zaj"] - .5) / 1.5, 0, 1)[:, :, None]
    light = np.rot90(light)[::-1] * np.float32(meta["zaj"] / gmeta["zaj"])
    light = np.tile(light, (h // light.shape[0] + 2, w // light.shape[1] + 2, 1))[:h, :w]
    base0, mask0 = retegek.split(img, meta)
    near = cv2.dilate((mask0 > 0).astype(np.uint8), np.ones((5, 5), np.uint8)) | empty.astype(np.uint8)
    n, lab = cv2.connectedComponents((light.max(2) > .7 * meta["zaj"]).astype(np.uint8))
    bad = np.zeros(n, bool)
    bad[np.unique(lab[near > 0])] = True
    bad[0] = True
    light = np.where(bad[lab][:, :, None], 0, light).astype(np.float32)
    mixed = np.minimum(img + light, meta["top"])
    truth, seen = z.stretch(img, meta), z.stretch(mixed, meta)
    ways = {"hagyományos": z.stretch(classic(mixed, empty, meta), meta)}
    halo.FOLDER, halo.CACHE = folder, None
    if halo.available("csillag"):
        ways["háló a szerkesztőben"] = z.stretch(z.starless(mixed, meta)[0], meta)
    res = meta, truth, seen, ways, empty, z.stretch(base0, meta) @ W, near, int(n - 1 - bad[1:].sum())
    os.makedirs(STORE, exist_ok=True)
    with open(path, "wb") as f:
        pickle.dump(res, f)
    return res


def job(a):
    src, folder, name, giver, models = a
    cv2.setNumThreads(3)
    meta, truth, seen, ways, empty, smooth, near, count = scene(src, folder, name, giver)
    halo.run = halo._compute
    for m in models:
        net = cv2.dnn.readNetFromONNX(m)
        halo._nets.clear()
        halo._nets["csillag"] = net
        ways[os.path.basename(m)[:-5]] = np.minimum(halo.scaled("csillag", seen, meta["fwhm"]), seen)
    h, w = empty.shape
    foot = ((seen - truth) @ W > .01) & ~empty
    lum = blur(smooth, 8)
    sky = float(np.median(lum[~empty]))
    obj = lum > sky + .05
    peak = cv2.dilate(((seen - truth) @ W).astype(np.float32), np.ones((15, 15), np.uint8))
    rows = {}
    for label, sel in (("háttér, halvány", foot & ~obj & (peak < .3)), ("háttér, fényes", foot & ~obj & (peak >= .3)), ("tárgyon, halvány", foot & obj & (peak < .3)), ("tárgyon, fényes", foot & obj & (peak >= .3))):
        if sel.sum() > 150:
            ref = (blur((seen - truth) @ W, 1.5)[sel] ** 2).mean()
            rows[label] = [float(np.sqrt((blur((o - truth) @ W, 1.5)[sel] ** 2).mean() / ref)) for o in ways.values()]
    far = ~foot & (near == 0)
    for label, sel in (("belenyúl, háttér", far & ~obj), ("belenyúl, tárgy", far & obj)):
        if sel.sum() > 150:
            rows[label] = [1000 * float(np.sqrt((blur((o - truth) @ W, 1.0)[sel] ** 2).mean())) for o in ways.values()]
    score = np.where(obj, peak, 0)
    cy, cx = np.unravel_index(blur(np.where(foot & obj, 1, 0).astype(np.float32) if (foot & obj).any() else score.astype(np.float32), 30).argmax(), lum.shape)
    cut = lambda q, s=300: q[max(0, min(cy - s // 2, h - s)):][:s, max(0, min(cx - s // 2, w - s)):][:, :s]
    strip = np.hstack([cut(q) for q in (truth, seen, *ways.values())])
    return name, giver, count, list(ways), rows, (np.clip(strip, 0, 1)[:, :, ::-1] ** .8 * 255).astype(np.uint8)


if __name__ == "__main__":
    src, folder = sys.argv[1:3]
    picture = sys.argv[3] if len(sys.argv) > 3 else None
    with ProcessPoolExecutor(3) as ex:
        res = list(ex.map(job, [(src, folder, *p, sys.argv[4:]) for p in PAIRS]))
    names = res[0][3]
    print("oszlopok:", " | ".join(names))
    for name, giver, n, _, rows, _ in res:
        print(f"{name} + {n} csillag a {giver} képéről")
        for k, v in rows.items():
            print(f"   {k:18s}", "  ".join(f"{q:6.3f}" if "belenyúl" not in k else f"{q:6.1f}" for q in v))
    print("átlag")
    for k in dict.fromkeys(k for r in res for k in r[4]):
        print(f"   {k:18s}", "  ".join(f"{q:6.3f}" for q in np.mean([r[4][k] for r in res if k in r[4]], 0)))
    if picture:
        w = max(r[5].shape[1] for r in res)
        cv2.imwrite(picture, np.vstack([np.pad(r[5], ((0, 4), (0, w - r[5].shape[1]), (0, 0))) for r in res]), [1, 92])
