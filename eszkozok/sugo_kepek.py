"""A súgó előtte–utána képei a rajzolt mintaprojektből, a program saját szerkesztőjével. Futtatás: python eszkozok/sugo_kepek.py
Ha a számolás vagy a minta változik, újra kell futtatni; a képek a web/sugo mappába kerülnek."""
import os
import sys
import tempfile
from pathlib import Path

import cv2
import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from fastapi.testclient import TestClient  # noqa: E402

from fitsfighter import kepfajl, kevero, sablonok, szerkeszto as z, web, worker  # noqa: E402
from fitsfighter.config import Config  # noqa: E402

OUT = Path(__file__).resolve().parent.parent / "fitsfighter" / "web" / "sugo"
W, H = 300, 220


def sample(home):
    """A mintaprojekt végigfuttatva: a mappája, és a szerver, amelyiken készült."""
    cfg = Config(raw=home / "nyers", data=home / "stack", db=home / "ff.db", cache=home / "kep", host="", port=0, settle=0, window="", read_mbs=0, batch=12, desktop=True)
    cfg.raw.mkdir()
    api, own = TestClient(web.create(cfg)), {"X-FF": "1"}
    slug = api.post("/api/minta", json={}, headers=own).json()["slug"]
    api.post(f"/api/projekt/{slug}/indit", headers=own)
    w = worker.Worker(cfg)
    w.next_scan = 0
    while w.step():
        pass
    return cfg, slug


def main():
    with tempfile.TemporaryDirectory() as home:
        cfg, slug = sample(Path(home))
        code, meta = z.load_linear(str(cfg.cache / slug))
        look = {**z.DEFAULT, **sablonok.look("galaxis", dict(feny=.6, hdr=.5)), "hatter": 1, "halo": 1, "haloe": 1, "halocs": 1, "eles": .6, "porsav": .3}
        draw = lambda **k: z.render(code, meta, {**look, **k}).astype(np.float32) / 255

        def crop(img, x, y, zoom):
            h, w = img.shape[:2]
            zoom = max(zoom, W / w, H / h)
            bw, bh = W / zoom, H / zoom
            a, b = int(min(max(0, x * w - bw / 2), w - bw)), int(min(max(0, y * h - bh / 2), h - bh))
            return cv2.resize(img[b:b + int(bh), a:a + int(bw)], (W, H), interpolation=cv2.INTER_AREA if zoom < 1 else cv2.INTER_CUBIC)
        full = draw()
        quiet = dict(kulon=1)
        flat = {**{k: z.DEFAULT[k] for k in look}, **quiet, "halocs": 1, "fekete": .08}
        pairs = {
            "hatter": (draw(hatter=0, sima=0, fekete=.02, zaj=.9), draw(), .5, .5, .27),
            "zaj": (draw(zaj=0, szin=0, halk=0, halo=0), full, .36, .62, 1.1),
            "eles": (draw(eles=0, porsav=0), draw(eles=.9, porsav=.5), .42, .46, 1.0),
            "csillag": (draw(csero=.85), draw(csero=.78, csmeret=.5), .3, .33, .7),
            "fenyek": (draw(kiemel=0, hdr=0), draw(kiemel=.5, hdr=.8), .5, .5, .42),
            "szinek": (draw(telit=.2, valodi=0), draw(telit=1.6), .5, .5, .42),
        }
        # a hidrogénréteg szerepét itt a rajzolt csillagbölcsők játsszák: a piros többletük külön rétegként, erősítve
        red = full[:, :, 0] - full[:, :, 1]
        red = np.clip(cv2.GaussianBlur(red - cv2.GaussianBlur(red, (0, 0), 14), (0, 0), 1.5) - .015, 0, 1) * 7
        pairs["kevero"] = (full, kevero.add(full, [np.clip(red, 0, 1)[:, :, None] * kevero.tint(0xff2450)], 0), .5, .5, .42)
        pairs["vagas"] = (full, full[int(.2 * len(full)):int(.8 * len(full)), int(.24 * full.shape[1]):int(.8 * full.shape[1])], .5, .5, .27)
        one = kepfajl.read(str(sorted(cfg.raw.rglob("minta-07.fit"))[0]))[1]
        rgb = cv2.cvtColor(one, cv2.COLOR_BayerGB2RGB).astype(np.float32)
        rgb -= np.median(rgb, (0, 1))
        noise = float(np.median(np.abs(rgb[:, :, 1]))) * 1.48
        m = dict(zaj=noise * 1.0, top=float(np.percentile(rgb, 99.97)))
        pairs["stack"] = (z.stretch(rgb, m), draw(**{**flat, "fekete": 0, "kulon": 0}), .5, .5, .42)
        OUT.mkdir(exist_ok=True)
        for name, (a, b, x, y, zoom) in pairs.items():
            left = crop(a, x, y, zoom)
            right = cv2.resize(b, (W, H), interpolation=cv2.INTER_AREA) if name == "vagas" else crop(b, x, y, zoom)
            img = np.hstack([left, np.full((H, 4, 3), .5, np.float32), right])
            cv2.imwrite(str(OUT / f"{name}.jpg"), (np.clip(img, 0, 1)[:, :, ::-1] * 255 + .5).astype(np.uint8), [cv2.IMWRITE_JPEG_QUALITY, 84, cv2.IMWRITE_JPEG_OPTIMIZE, 1])
            print(name, (OUT / f"{name}.jpg").stat().st_size)


if __name__ == "__main__":
    main()
