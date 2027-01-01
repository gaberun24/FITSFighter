"""Tycho-2 csillagkatalógus tömör, helyi változata és gyors keresés benne."""
import glob
import os
import sys

import numpy as np

from . import fajlok

ROW = np.dtype([("ra", "<u4"), ("dec", "<i4"), ("pmra", "<i2"), ("pmde", "<i2"), ("vt", "<i2"), ("bv", "<i2")])
NO_COLOR = 32767
BANDS = 360  # fél fokos sávok
RA_UNIT, DEC_UNIT = 360 / 2 ** 32, 90 / 2 ** 31


def pack(ra, dec, pmra, pmde, vt, bv):
    """Tömörítés és rendezés: sávonként rektaszcenzió szerint."""
    t = np.zeros(len(ra), ROW)
    t["ra"] = np.round(np.mod(ra, 360) / RA_UNIT).astype(np.int64) % 2 ** 32
    t["dec"] = np.clip(np.round(np.asarray(dec) / DEC_UNIT), -2 ** 31, 2 ** 31 - 1)
    t["pmra"], t["pmde"] = np.clip(np.round(pmra), -32000, 32000), np.clip(np.round(pmde), -32000, 32000)
    t["vt"] = np.round(np.asarray(vt) * 1000)
    bv = np.asarray(bv, np.float64)
    t["bv"] = np.where(np.isfinite(bv), np.clip(np.nan_to_num(bv) * 1000, -5000, 9000), NO_COLOR)
    return t[np.lexsort((t["ra"], band_of(t["dec"] * DEC_UNIT)))]


def band_of(dec):
    return np.clip(((np.asarray(dec) + 90) * BANDS / 180).astype(int), 0, BANDS - 1)


class Catalog:
    def __init__(self, table):
        self.t = table
        self.start = np.searchsorted(band_of(table["dec"] * DEC_UNIT), np.arange(BANDS + 1))

    @classmethod
    def open(cls, path):
        return cls(np.load(path, mmap_mode="r"))

    def cone(self, ra, dec, radius, year=2000.0):
        """Csillagok a megadott körben: (ra, dec, V, B-V), fényesség szerint, sajátmozgással a megfigyelés évére."""
        lo, hi = band_of(max(-90, dec - radius)), band_of(min(90, dec + radius))
        edge = min(89.9999, max(abs(dec - radius), abs(dec + radius)))
        width = 180.0 if abs(dec) + radius >= 89.5 else min(180.0, radius / np.cos(np.radians(edge)))
        parts = []
        for b in range(int(lo), int(hi) + 1):
            z = self.t[self.start[b]:self.start[b + 1]]
            a, c = ra - width, ra + width
            spans = [(0, 360)] if width >= 180 else [(a, c)] if 0 <= a and c < 360 else [(a % 360, 360), (0, c % 360)]
            for p, q in spans:
                i, j = np.searchsorted(z["ra"], [int(p / RA_UNIT), min(2 ** 32 - 1, int(q / RA_UNIT))])
                parts.append(np.array(z[i:j]))
        t = np.concatenate(parts) if parts else np.zeros(0, ROW)
        r, d = t["ra"] * RA_UNIT, t["dec"] * DEC_UNIT
        dt = year - 2000.0
        d = d + t["pmde"] * dt / 3.6e6
        r = r + t["pmra"] * dt / 3.6e6 / np.maximum(np.cos(np.radians(d)), 1e-6)
        x, y, ok = project(r, d, ra, dec)
        ok &= np.hypot(x, y) <= np.degrees(np.tan(np.radians(radius)))
        bv = np.where(t["bv"] == NO_COLOR, np.nan, t["bv"] / 1000.0)
        out = np.stack([np.mod(r, 360), d, t["vt"] / 1000.0, bv], 1)[ok]
        return out[np.argsort(out[:, 2])]


def project(ra, dec, ra0, dec0):
    """Érintősíkra vetítés (TAN): kelet és észak felé mért távolság fokban."""
    a, d, d0 = np.radians(np.asarray(ra) - ra0), np.radians(dec), np.radians(dec0)
    c = np.sin(d0) * np.sin(d) + np.cos(d0) * np.cos(d) * np.cos(a)
    ok = c > 0.05
    c = np.where(ok, c, 1)
    x = np.cos(d) * np.sin(a) / c
    y = (np.cos(d0) * np.sin(d) - np.sin(d0) * np.cos(d) * np.cos(a)) / c
    return np.degrees(x), np.degrees(y), ok


def unproject(x, y, ra0, dec0):
    x, y, d0 = np.radians(x), np.radians(y), np.radians(dec0)
    den = np.cos(d0) - y * np.sin(d0)
    ra = ra0 + np.degrees(np.arctan2(x, den))
    dec = np.degrees(np.arctan2(np.sin(d0) + y * np.cos(d0), np.hypot(x, den)))
    return np.mod(ra, 360), dec


def build(folder, out):
    """A VizieR-ről letöltött sávokból (*.tsv) elkészíti a tömör katalógust."""
    rows = []
    for path in sorted(glob.glob(os.path.join(folder, "*.tsv"))):
        with open(path, encoding="latin-1") as f:
            for line in f:
                p = line.rstrip("\n").split("\t")
                if len(p) != 8 or not p[7].strip()[-1:].isdigit() or line[0] == "#":
                    continue
                v = [float(q) if q.strip() else np.nan for q in p]
                rows.append(v)
    a = np.unique(np.array(rows), axis=0)  # a sávhatárokon lévő csillagok kétszer jönnek
    mean = np.isfinite(a[:, 0])
    ra, dec = np.where(mean, a[:, 0], a[:, 6]), np.where(mean, a[:, 1], a[:, 7])
    bt, vt = a[:, 4], a[:, 5]
    mag = np.where(np.isfinite(vt), vt, bt)
    ok = np.isfinite(mag)
    t = pack(ra[ok], dec[ok], np.nan_to_num(a[ok, 2]), np.nan_to_num(a[ok, 3]), mag[ok], (bt - vt)[ok])
    np.save(out + ".tmp.npy", t)
    fajlok.replace(out + ".tmp.npy", out)
    return len(a), len(t)


if __name__ == "__main__":
    print("%d sor, %d csillag a katalógusban" % build(sys.argv[1], sys.argv[2]))
