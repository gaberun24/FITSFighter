"""Égitestek katalógusa: név, fajta, hely, méret. Ebből tudja a program, mi van a képen, internet nélkül is.
Adat: OpenNGC (Mattia Verga, github.com/mattiaverga/OpenNGC), CC BY-SA 4.0; az innen készült egitestek.tsv.gz is ezzel a feltétellel
adható tovább. Frissítés: eszkozok/egitestek.py."""
import gzip
import os
import threading

FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "egitestek.tsv.gz")
_lock, _data = threading.Lock(), None


def rows():
    """[(nevek, fajta, RA, Dec, méret ívpercben)]"""
    global _data
    with _lock:
        if _data is None:
            with gzip.open(FILE, "rt", encoding="utf-8") as f:
                _data = [(n.split(","), k, float(ra), float(dec), float(size)) for n, k, ra, dec, size in (r.split("\t") for r in f.read().split("\n"))]
        return _data


def named(name):
    """Az égitest a neve alapján, vagy None."""
    return next((q for q in rows() if name in q[0]), None)
