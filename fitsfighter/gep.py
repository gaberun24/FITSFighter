"""Min fussanak a neurális hálók: a processzoron (OpenCV) vagy a videokártyán (ONNX Runtime: Windowson DirectML, Macen CoreML).
Automatikus módban nem tippel, hanem mér: ugyanazt a kis képet mindkettőn kiszámolja, és a gyorsabbat választja, mert egy integrált videokártya
lassabb is lehet a processzornál. Ha a videokártya hibázik, a processzor veszi át, a kép akkor is elkészül. Ahol nincs ONNX Runtime, ott
minden a processzoron megy."""
import json
import os
import platform
import subprocess
import time

import cv2
import numpy as np

from . import fajlok

KINDS = {"DmlExecutionProvider": "DirectML", "CUDAExecutionProvider": "CUDA", "CoreMLExecutionProvider": "CoreML"}
MODES = ("auto", "cpu", "gpu")
FILE = None  # ide kerül a választás és a mérés (a kiszolgáló állítja be); a feldolgozó ugyanezt olvassa
SIDE, CLOSE, GAIN = 576, .012, .8  # a próbakép mérete; ennyi eltérés lehet a két út között; ennyiszeres idő alatt érdemes váltani
_memo, _sessions, _failed = {}, {}, []


def _read():
    """A mentett választás és mérés; csak akkor olvassa újra, ha a fájl változott."""
    if _memo.get("csak_itt"):
        return _memo["data"]
    try:
        stamp = os.stat(FILE).st_mtime_ns
        if _memo.get("stamp") != stamp:
            with open(FILE, encoding="utf-8") as f:
                _memo.update(stamp=stamp, data=json.load(f))
        return _memo["data"]
    except (TypeError, OSError, ValueError):
        return _memo.get("data", {}) if FILE is None else {}


def _write(**new):
    data = {**_read(), **new}
    _memo.update(data=data, stamp=None)
    if FILE:
        try:
            os.makedirs(os.path.dirname(FILE), exist_ok=True)
            tmp = f"{FILE}.{os.getpid()}.tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(data, f, ensure_ascii=False)
            fajlok.replace(tmp, FILE)
            _memo["stamp"] = os.stat(FILE).st_mtime_ns
        except OSError:  # betelt lemez: a választás a kilépésig él, a számolás megy tovább
            _memo["csak_itt"] = True
    return data


def _runtime():
    """(onnxruntime, a videokártyás futtató neve) vagy (None, None)."""
    if "ort" not in _memo:
        try:
            import onnxruntime as ort
            _memo["ort"] = ort, next((k for k in KINDS if k in ort.get_available_providers()), None)
        except Exception:  # hiányzó vagy sérült csomag, hiányzó rendszerkönyvtár: a processzor mindig megmarad
            _memo["ort"] = None, None
    return _memo["ort"] if _memo["ort"][1] else (None, None)


def _ident():
    ort, kind = _runtime()
    return f"{kind} {ort.__version__} {platform.system()} {platform.release()}" if ort else ""


def _open(path, device, side):
    """Egy háló a videokártyán. A kép mérete előre rögzített, így a kártya egyszer fordítja le, és utána gyors."""
    ort, kind = _runtime()
    o = ort.SessionOptions()
    o.log_severity_level = 3
    o.add_free_dimension_override_by_name("magas", side)
    o.add_free_dimension_override_by_name("szeles", side)
    extra = {}
    if kind == "DmlExecutionProvider":  # a DirectML ezeket kéri
        o.enable_mem_pattern, o.execution_mode, extra = False, ort.ExecutionMode.ORT_SEQUENTIAL, {"device_id": str(device)}
    elif kind == "CUDAExecutionProvider":
        extra = {"device_id": str(device)}
    elif kind == "CoreMLExecutionProvider":
        extra = {"ModelFormat": "MLProgram", "MLComputeUnits": ("CPUAndGPU", "ALL")[device], "RequireStaticInputShapes": "1"}
    s = ort.InferenceSession(path, o, providers=[(kind, extra)])
    if kind not in s.get_providers():
        raise RuntimeError("a videokártya nem indult el")
    name = s.get_inputs()[0].name
    return lambda x: s.run(None, {name: x})[0]


def names():
    """A gép videokártyáinak neve, a kiíráshoz."""
    if "names" not in _memo:
        out = []
        try:
            if platform.system() == "Windows":
                r = subprocess.run(["powershell", "-NoProfile", "-Command", "(Get-CimInstance Win32_VideoController).Name"], capture_output=True, text=True, timeout=20,
                                   creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
                out = [q.strip() for q in r.stdout.splitlines() if q.strip()]
            elif platform.system() == "Darwin":
                out = [subprocess.run(["sysctl", "-n", "machdep.cpu.brand_string"], capture_output=True, text=True, timeout=5).stdout.strip()]
        except (OSError, subprocess.SubprocessError):
            pass
        _memo["names"] = [q for q in out if q and not any(k in q for k in ("Virtual", "Basic Display", "Remote"))]  # a látszólagos kijelzők nem számolnak
    return _memo["names"]


def _trial(channels):
    """Próbakép: zajos ég csillagokkal."""
    g = np.random.default_rng(1)
    y, x = np.mgrid[:SIDE, :SIDE].astype(np.float32)
    img = .2 + .3 * np.exp(-((x - 300) ** 2 + (y - 260) ** 2) / 9000)
    for a, b, s in g.uniform((20, 20, .2), (SIDE - 20, SIDE - 20, .8), (60, 3)):
        img += np.float32(s) * np.exp(-((x - a) ** 2 + (y - b) ** 2) / 4)
    return np.clip(img + g.normal(0, .02, (channels, SIDE, SIDE)), 0, 1).astype(np.float32)[None]


def _clock(run, x, times=2):
    run(x)  # az első futásban benne van a betöltés
    best, out = np.inf, None
    for _ in range(times):
        t = time.perf_counter()
        out = run(x)
        best = min(best, time.perf_counter() - t)
    return best, out


def measure(path, channels=3):
    """Megméri a processzort és a videokártyákat ugyanazzal a hálóval, és elmenti, melyik a jobb."""
    x = _trial(channels)
    net = cv2.dnn.readNetFromONNX(path)

    def cpu(q):
        net.setInput(q)
        return net.forward()
    slow, good = _clock(cpu, x)
    found, error = None, None
    if _runtime()[0]:
        for device in (0, 1):  # Macen a két lehetőség: videokártya, illetve a neurális mag is
            try:
                t, out = _clock(_open(path, device, SIDE), x, 3)
                gap = float(np.abs(out - good).max())
                if gap > CLOSE:
                    error = error or f"eltérő eredmény ({gap:.3f})"
                elif found is None or t < found[1]:
                    found = device, t
            except Exception as e:  # nincs második kártya, kevés a memóriája, régi a meghajtója
                error = error or str(e).splitlines()[0][:200]
    _failed.clear()
    _sessions.clear()
    return _write(gep=_ident(), cpu=round(slow, 3), gpu=found and round(found[1], 3), kartya=found and found[0], hiba=None if found else error)


def device(path=None):
    """A videokártya sorszáma, vagy None, ha a processzor dolgozik. Az első alkalommal mér, ha kap hozzá hálót."""
    if _failed or not _runtime()[0]:
        return None
    data = _read()
    mode = data.get("mod", "auto")
    if mode == "cpu":
        return None
    if data.get("gep") != _ident():
        if path is None:
            return None
        data = measure(path)
    if data.get("gpu") is None:
        return None
    return data["kartya"] if mode == "gpu" or data["gpu"] < GAIN * data["cpu"] else None


def run(name, path, probe, side, x):
    """A háló egy csempén a videokártyán; None, ha a processzornak kell számolnia. x: (1, csatorna, H, W)."""
    d = device(probe)
    if d is None:
        return None
    try:
        key = name, d, side, os.stat(path).st_mtime_ns
        if key not in _sessions:
            _sessions[key] = _open(path, d, side)
        h, w = x.shape[2:]
        full = x if (h, w) == (side, side) else np.pad(x, ((0, 0), (0, 0), (0, side - h), (0, side - w)), mode="reflect" if min(h, w) > side // 2 else "edge")
        out = _sessions[key](np.ascontiguousarray(full))[:, :, :h, :w]
        if not np.isfinite(out).all():
            raise RuntimeError("hibás számok a videokártyától")
        return out
    except Exception as e:
        _failed.append(str(e).splitlines()[0][:200] if str(e) else type(e).__name__)
        _write(hiba=_failed[0])
        return None


def choose(mode):
    if mode not in MODES:
        raise ValueError(mode)
    _failed.clear()
    return _write(mod=mode)


def info():
    """A Beállításoknak és a hibajelentésnek: mi van beállítva, és éppen min fut."""
    data, (ort, kind) = _read(), _runtime()
    d = device()
    return dict(mod=data.get("mod", "auto"), van=bool(ort), fajta=KINDS.get(kind), nevek=names() if ort else [], mert=data.get("gep") == _ident() and "cpu" in data,
                aktiv="gpu" if d is not None else "cpu", cpu=data.get("cpu"), gpu=data.get("gpu"), hiba=(_failed or [data.get("hiba")])[0] if ort else None)
