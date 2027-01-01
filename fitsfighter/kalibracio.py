"""Dark, bias és flat képek: mesterképek készítése és alkalmazása a nyers fényképekre.

A Seestar képeihez ez nem kell. Más távcsöveknél a mappába másolt kalibrációs képeket a program
a fejlécük alapján ismeri fel, és távcső, képméret, érzékenység, idő, hőmérséklet és szűrő szerint párosítja."""
import hashlib
import json
import os

import numpy as np

from . import fajlok, kepfajl

KINDS = {"dark": "dark", "bias": "bias", "offset": "bias", "zero": "bias", "flat": "flat", "darkflat": "darkflat", "flatdark": "darkflat"}


def kind(imagetyp):
    """'Dark Frame' -> dark, 'Master Flat' -> None (kész mestert nem veszünk át), 'Light' -> None."""
    s = "".join(ch for ch in str(imagetyp).lower() if ch.isalpha()).replace("frame", "").replace("field", "")
    return KINDS.get(s)


def shift_bayer(pattern, dx, dy):
    """A Bayer-minta eltolása, ha a kép nem a minta első pixelén kezdődik."""
    if len(pattern) != 4:
        return pattern
    dx, dy = int(dx or 0) % 2, int(dy or 0) % 2
    return "".join(pattern[((y + dy) % 2) * 2 + (x + dx) % 2] for y in (0, 1) for x in (0, 1))


def combine(paths, tick=None):
    """Kiugró értékek nélküli átlag két menetben, a képek tárolása nélkül."""
    n, s1, s2, used = 0, None, None, []
    for i, p in enumerate(paths):
        if tick:
            tick("kalibráció", i, len(paths))
        try:
            x = kepfajl.read(p)[1].astype(np.float32)
        except (kepfajl.FitsError, FileNotFoundError):
            continue
        if s1 is None:
            s1, s2 = np.zeros_like(x), np.zeros_like(x)
        # a flat képek fényessége eltérhet: közös szintre hozva átlagol
        used.append((p, float(np.median(x[::7, ::7]))))
        s1 += x
        s2 += x * x
        n += 1
    if not n:
        return None
    if n < 4:
        return s1 / n
    mean, total, count = s1 / n, np.zeros_like(s1), np.zeros_like(s1)
    level = float(np.median([m for _, m in used]))
    std = np.sqrt(np.maximum(s2 / n - mean * mean, 1.0))
    for i, (p, m) in enumerate(used):
        if tick:
            tick("kalibráció", i, len(used))
        x = kepfajl.read(p)[1].astype(np.float32)
        shift = m - level
        ok = np.abs(x - shift - mean) <= 3 * std
        total += np.where(ok, x, 0)
        count += ok
    return np.where(count > 0, total / np.maximum(count, 1), mean).astype(np.float32)


class Library:
    """A kalibrációs képek csoportjai és a belőlük készült mesterképek."""

    def __init__(self, con, raw, folder):
        self.con, self.raw, self.folder, self.cache = con, raw, folder, {}

    def groups(self, kind, r):
        rows = self.con.execute(
            "SELECT id, ut, exp, gain, hofok, szuro, ejszaka FROM kalibralok WHERE fajta=? AND eszkoz=? AND szel=? AND mag=? ORDER BY id", (kind, r["eszkoz"], r["szel"], r["mag"])).fetchall()
        return [x for x in rows if r["gain"] is None or x["gain"] is None or x["gain"] == r["gain"]]

    def pick(self, r):
        """A fényképhez illő kalibrációs képek: {'dark': [...], 'flat': [...], ...}"""
        out = {}
        same = lambda a, b, tol: a is None or b is None or abs(a - b) <= tol
        dark = [x for x in self.groups("dark", r) if abs(x["exp"] - r["exp"]) <= 0.03 * r["exp"] and same(x["hofok"], r["hofok"], 4)]
        if len(dark) >= 3:
            out["dark"] = dark
        bias = self.groups("bias", r)
        if len(bias) >= 3:
            out["bias"] = bias
        flat = [x for x in self.groups("flat", dict(r, gain=None)) if (x["szuro"] or "") == (r["szuro"] or "")]
        if len(flat) >= 3:  # ha több este készült flat, a fényképhez időben legközelebbi estéé
            nights = sorted({x["ejszaka"] or "" for x in flat}, key=lambda n: abs(_days(n) - _days(r["ejszaka"])))
            near = [x for x in flat if (x["ejszaka"] or "") == nights[0]]
            out["flat"] = near if len(near) >= 3 else flat
            fd = self.groups("darkflat", dict(r, gain=None))
            if len(fd) >= 3:
                out["darkflat"] = fd
        return out

    def signature(self, r):
        p = self.pick(r)
        if not ("dark" in p or "flat" in p or "bias" in p):
            return ""
        return hashlib.sha1(json.dumps({k: [x["id"] for x in v] for k, v in sorted(p.items())}).encode()).hexdigest()[:12]

    def master(self, rows, tick):
        key = hashlib.sha1(",".join(str(x["id"]) for x in rows).encode()).hexdigest()[:16]
        if key in self.cache:
            return self.cache[key]
        path = os.path.join(self.folder, f"{key}.npy")
        if os.path.exists(path):
            m = np.load(path)
        else:
            m = combine([os.path.join(self.raw, x["ut"]) for x in rows], tick)
            if m is None:
                return None
            os.makedirs(self.folder, exist_ok=True)
            np.save(path + ".tmp.npy", m)
            fajlok.replace(path + ".tmp.npy", path)
        if len(self.cache) > 3:
            self.cache.pop(next(iter(self.cache)))
        self.cache[key] = m
        return m

    def frames(self, r, tick=None):
        """(levonandó, osztó, alap) a fényképhez; a levonás után az alapszint visszakerül, hogy a zaj ne csonkuljon."""
        p = self.pick(r)
        get = lambda k: self.master(p[k], tick) if k in p else None
        bias = get("bias")
        off = get("dark")
        if off is None:
            off = bias
        div = None
        flat = get("flat")
        if flat is not None:
            base = get("darkflat")
            base = bias if base is None else base
            div = flat - (base if base is not None else 0)
            for y in (0, 1):  # színenként egységnyi átlag, így a flat nem változtat a színeken
                for x in (0, 1):
                    s = div[y::2, x::2]
                    div[y::2, x::2] = s / max(float(np.mean(s[s.shape[0] // 4:-(s.shape[0] // 4), s.shape[1] // 4:-(s.shape[1] // 4)])), 1e-3)
            div = np.clip(div, 0.05, 20)
        return off, div, float(np.median(off[::9, ::9])) if off is not None else 0.0


def _days(night):
    try:
        from datetime import date
        return date.fromisoformat(night).toordinal()
    except (TypeError, ValueError):
        return 0


def apply(cfa, frames):
    off, div, base = frames
    if off is None and div is None:
        return cfa
    x = cfa.astype(np.float32)
    if off is not None:
        x -= off
    if div is not None:
        x /= div
    return np.clip(x + base + 0.5, 0, 65535).astype(np.uint16)
