"""Fájlok biztonságos cseréje minden rendszeren. A Windows nem enged kicserélni vagy törölni olyan fájlt, amit épp olvas valaki
(például egy letöltés), ezért ott türelmesen újrapróbálja. A többi rendszeren ez egyetlen művelet, várakozás nélkül."""
import os
import shutil
import time

import numpy as np

WINDOWS = os.name == "nt"
PATIENCE = 15.0  # ennyi másodpercig próbálkozik


def _again(action):
    end = time.monotonic() + PATIENCE
    pause = .02
    while True:
        try:
            return action()
        except PermissionError:
            if not WINDOWS or time.monotonic() > end:
                raise
            time.sleep(pause)
            pause = min(.5, pause * 1.6)


def replace(tmp, path):
    _again(lambda: os.replace(tmp, path))


def remove(path):
    _again(lambda: os.remove(path))


def remove_tree(path):
    """Egy saját munkamappa minden fájljával."""
    _again(lambda: shutil.rmtree(path))


def flush(path):
    """Lemezre üríti a kész fájlt, hogy áramszünetnél se maradjon csonka. Windowson ehhez írásra kell megnyitni."""
    with open(path, "rb+") as f:
        os.fsync(f.fileno())


def load(path):
    """Nagy tömb olvasása. Leképezve kevesebb memória kell hozzá, de Windowson a leképezett fájlt nem lehetne kicserélni."""
    return np.load(path, mmap_mode=None if WINDOWS else "r")
