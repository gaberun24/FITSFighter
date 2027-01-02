"""Saját, kis neurális hálók futtatása OpenCV-vel. A nyújtott képen dolgoznak (0..1).
A tanításuk a tanitas mappában van; ha egy modell hiányzik, a szerkesztő a hagyományos módszert használja."""
import hashlib
import os
import threading

import cv2
import numpy as np

from . import fajlok, gep, lepes

FOLDER = os.path.join(os.path.dirname(__file__), "modellek")
TILE, EDGE, STEP = 512, 32, 8
WIDE = dict(csillag=(64, 16))  # a mélyebb háló messzebbre lát: nagyobb átfedés, és 16-tal osztható csempe
_nets, _lock = {}, threading.Lock()
NAMES = dict(zaj="Neurális zajszűrő", nagyit="Neurális élesítő-nagyító", eles="Neurális élesítő", csillag="Neurális csillagleszedő")


def available(name):
    return os.path.isfile(os.path.join(FOLDER, f"{name}.onnx"))


CACHE, LIMIT = None, 1_000_000_000  # ide kerülnek a kész eredmények (a kiszolgáló állítja be), és legfeljebb ennyi bájt


def run(name, st):
    """A háló az egész képen. Amit egyszer kiszámolt, azt eltárolja: ugyanarra a képre nem fut le még egyszer."""
    model = os.stat(os.path.join(FOLDER, f"{name}.onnx"))
    key = hashlib.blake2b(np.ascontiguousarray(st).data, digest_size=16, salt=f"{name}".encode()[:16])
    key.update(repr((st.shape, str(st.dtype), model.st_size, model.st_mtime_ns)).encode())
    path = os.path.join(CACHE, key.hexdigest() + ".npy") if CACHE else None
    out = _load(path, st.shape) if path else None
    if out is None:
        out = (_compute(name, st) * 65535 + .5).astype(np.uint16)
        if path:
            _store(path, out)
    return out.astype(np.float32) / 65535  # tárolás nélkül is ugyanígy kerekítve, hogy a két út képe egyforma legyen


def _load(path, shape):
    try:
        out = np.load(path)
        os.utime(path)  # a rég nem használtak esnek ki először
        return out if out.shape == shape and out.dtype == np.uint16 else None
    except (OSError, ValueError, EOFError):
        return None


def _store(path, out):
    """Ha nem sikerül (például betelt a lemez), attól a kép még elkészül."""
    tmp = f"{path}.{os.getpid()}-{threading.get_ident()}.tmp"
    try:
        os.makedirs(CACHE, exist_ok=True)
        with open(tmp, "wb") as f:
            np.save(f, out)
        fajlok.replace(tmp, path)
        files = sorted((e.stat().st_mtime, e.stat().st_size, e.path) for e in os.scandir(CACHE) if e.name.endswith(".npy"))
        total = sum(q[1] for q in files)
        for _, size, old in files:
            if total <= LIMIT or old == path:
                break
            fajlok.remove(old)
            total -= size
    except OSError:
        try:
            fajlok.remove(tmp)
        except OSError:
            pass


def _compute(name, st):
    """A háló átfedő csempékben. st: (H, W, csatorna) float32."""
    with _lock:
        path, probe = (os.path.join(FOLDER, f"{q}.onnx") for q in (name, "zaj"))
        h, w, n = st.shape
        edge, step = WIDE.get(name, (EDGE, STEP))
        H, W = -(-h // step) * step, -(-w // step) * step
        src = cv2.copyMakeBorder(st, edge, H - h + edge, edge, W - w + edge, cv2.BORDER_REFLECT_101).reshape(H + 2 * edge, W + 2 * edge, n)
        out = np.empty((H, W, n), np.float32)
        done, total = 0, -(-H // TILE) * -(-W // TILE)
        for y in range(0, H, TILE):
            for x in range(0, W, TILE):
                lepes.tell(NAMES.get(name, name), done, total)
                done += 1
                b, a = min(TILE, H - y), min(TILE, W - x)
                cut = src[y:y + b + 2 * edge, x:x + a + 2 * edge]
                cut = np.ascontiguousarray(cut.transpose(2, 0, 1)[None])
                got = gep.run(name, path, probe if available("zaj") else None, TILE + 2 * edge, cut)
                if got is None:  # nincs videokártya, lassabb, hibázott, vagy a felhasználó a processzort választotta
                    if name not in _nets:  # egyszerre csak egy marad bent: darabonként 300 MB-ot foglalnak, a betöltésük viszont csak tizedmásodperc
                        _nets.clear()
                        _nets[name] = cv2.dnn.readNetFromONNX(path)
                    _nets[name].setInput(cut)
                    got = _nets[name].forward()
                out[y:y + b, x:x + a] = got[0].transpose(1, 2, 0)[edge:edge + b, edge:edge + a]
    return np.clip(out[:h, :w], 0, 1)


def release():
    """A betöltött háló elengedése, ha egy ideig biztosan nem kell."""
    with _lock:
        _nets.clear()


def scaled(name, st, fwhm):
    """A hálók 3 pixel körüli csillagokhoz szoktak. Nagyobb léptékű (drizzle-s) képnél kicsinyítve futnak,
    a változás felnagyítva kerül vissza, a legfinomabb réteg pedig a fényesség szerint simul."""
    k = 2 if fwhm > 4.8 else 1
    if k == 1:
        return run(name, st)
    h, w = st.shape[:2]
    small = cv2.resize(st, ((w + 1) // 2, (h + 1) // 2), interpolation=cv2.INTER_AREA)
    up = lambda a: cv2.resize(a, (w, h), interpolation=cv2.INTER_CUBIC)
    done = run(name, small)
    out = st + up(done - small)
    if name == "csillag":  # a csillag meredek fényét a visszanagyítás nem adja vissza pontosan: ahol levette, ott ez az eltérés rácsmintát hagyna
        gone = np.clip(up((small - done).max(2)) / .03, 0, 1)
        out -= (st - up(small)) * cv2.GaussianBlur(gone, (0, 0), 1)[:, :, None]
    if name == "zaj":  # ami a kicsinyített képen nem látszik: a biztos részletek kivételével zaj
        fine = st - up(small)
        y = fine @ np.float32([0.3, 0.5, 0.2])
        s = 1.4826 * float(np.median(np.abs(y[::3, ::3]))) + 1e-6
        keep = np.clip((np.sqrt(np.maximum(cv2.blur(y * y, (5, 5)), 0)) / s - 1.8) / 1.5, 0, 1)
        out -= fine * (1 - keep)[:, :, None]
    return np.clip(out, 0, 1)
