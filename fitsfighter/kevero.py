"""Keverő: a kész kép rétegeinek aránya. Két alaprétege mindig van, az objektum csillagok nélkül és a csillagok; a többi a projekt mellett,
fekete hátterű fényképként, 0..1 között van eltéve (retegforras.py készíti): hidrogén, oxigén, kén, fényesség, és legfeljebb három máshonnan hozott.
A rétegek fényként adódnak össze, így két fényes réteg sem ég ki. Alaphelyzetben a keverő nem nyúl a képhez.
A böngésző ugyanezeket a képleteket számolja (szerkeszto.js kever())."""
import json
import os

import cv2
import numpy as np

W = np.float32([.3, .5, .2])
SLOTS = ("l", "ha", "o3", "s2", "1", "2", "3")  # a külön rétegek helyei; az utolsó három máshonnan hozott kép
FREE = SLOTS[4:]
NAMES = dict(l="Fényesség (L)", ha="Hidrogén (Hα)", o3="Oxigén (OIII)", s2="Kén (SII)")
DEFAULT = dict(kobj=1.0, kcs=1.0, kr=1.0, kg=1.0, kb=1.0, kmod=0, **{f"k_{s}": 0.0 for s in SLOTS},
               s_ha=0xff2450, s_o3=0x18d6d0, s_s2=0xff7a30, s_1=0xffffff, s_2=0xffffff, s_3=0xffffff)
BASE = ("kobj", "kcs", "kr", "kg", "kb", "k_l")  # ezekhez a csillagoknak külön rétegen kell lenniük
SKY = .05  # ha az objektum rétege lehalkul, az ég ennyire marad világos: a teljesen fekete háttér kivágottnak látszik
FOLDER, LIST = "kevero", "lista.json"


def active(p):
    """Változtat-e a keverő a képen."""
    return any(abs(p.get(k, DEFAULT[k]) - DEFAULT[k]) > 1e-6 for k in DEFAULT if k[:2] != "s_" and k != "kmod")


def needs(p):
    return [s for s in SLOTS if p.get(f"k_{s}", 0) > 0]


def level(x, k):
    """A csúszka: 100%-ig arányosan halványít, fölötte úgy erősít, hogy a fényes rész ne vágódjon le."""
    return x * np.float32(k) if k <= 1 else 1 - (1 - x) ** np.float32(k)


def tint(n):
    n = int(n)
    return np.float32([n >> 16 & 255, n >> 8 & 255, n & 255]) / 255


def light(m, p, slot):
    """Egy külön réteg színezve és a csúszkája szerint, (H, W, 3)."""
    x = level(m if m.ndim == 3 else m[:, :, None], p[f"k_{slot}"])
    return x * tint(p.get(f"s_{slot}", 0xffffff))


def base(obj, maps, p):
    """Az objektum a saját csúszkája, a színszűrők aránya és a fényesség szerint."""
    out = level(obj, p["kobj"])
    if p["kobj"] < 1:
        out = 1 - (1 - out) * np.float32(1 - SKY * (1 - p["kobj"]))
    for c, k in enumerate(("kr", "kg", "kb")):
        if abs(p[k] - 1) > 1e-6:
            out = out.copy() if out is obj else out
            out[:, :, c] = level(out[:, :, c], p[k])
    if p["k_l"] > 0 and "l" in maps:
        L = maps["l"]
        t = np.clip(L / np.float32(.1), 0, 1)  # csak ahol a fényességkép lát valamit, az ég marad
        y = out @ W
        new = y + np.float32(min(1.0, p["k_l"])) * t * t * (3 - 2 * t) * (L * np.float32(max(1.0, p["k_l"])) - y)
        out = np.clip(out * (np.clip(new, 0, 1) / np.maximum(y, 1e-3))[:, :, None], 0, 1)
    return out


def add(out, lights, mode):
    """A külön rétegek rárakása. 0: fényként, 1: összeadva, 2: a világosabb marad."""
    for x in lights:
        out = 1 - (1 - out) * (1 - x) if mode == 0 else np.minimum(out + x, 1) if mode == 1 else np.maximum(out, x)
    return out


def combine(obj, stars, maps, p):
    """A kész kép 0..1. stars: None, ha a csillagok az objektummal egy képen vannak."""
    maps = maps or {}
    if stars is None:
        out = obj
    else:
        out = 1 - (1 - base(obj, maps, p)) * (1 - level(stars, p["kcs"]))
    return add(out, [light(maps[s], p, s) for s in needs(p) if s != "l" and s in maps], int(p["kmod"])).astype(np.float32)


# ---- a rétegek fájljai ----

def read_list(folder):
    """{hely: dict(nev, forras, …)} a projekt külön rétegeiről."""
    try:
        with open(os.path.join(folder, FOLDER, LIST), encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def stamp(folder, p):
    """A képhez használt külön rétegek azonosítója a félretett kész képekhez: ha egy réteg megváltozik, azok sem érvényesek."""
    have = read_list(folder) if needs(p) else {}
    return [[s, have[s]] for s in needs(p) if s in have]


class Maps:
    """A projekt külön rétegei a számoláshoz, a kép soraihoz igazítva. size: (szélesség, magasság), ha kicsinyített képhez kellenek."""

    def __init__(self, folder, size=None):
        self.folder, self.size, self.cache = folder, size, {}

    def resized(self, size):
        return Maps(self.folder, size)

    def get(self, slot):
        """Az egész réteg, vagy None. Ha új mesterkép óta nem készült el újra, itt pótolja."""
        if slot not in self.cache:
            from . import retegforras
            path = retegforras.ensure(self.folder, slot)
            m = None if path is None else np.load(path, mmap_mode=None if os.name == "nt" or self.size else "r")
            if m is not None and self.size and (m.shape[1], m.shape[0]) != tuple(self.size):
                m = cv2.resize(m, self.size, interpolation=cv2.INTER_AREA)
            self.cache[slot] = m
        return self.cache[slot]

    def rows(self, p, a=0, b=None):
        """A bekapcsolt rétegek egy sávja lebegőpontosan."""
        out = {}
        for s in needs(p):
            m = self.get(s)
            if m is not None:
                out[s] = np.asarray(m[a:b], np.float32) / 65535
        return out
