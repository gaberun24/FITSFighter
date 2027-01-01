"""A teljes méretű kidolgozás részeredményei a lemezen. A csillagok leválasztása, a zajszűrés és az élesítés nem függ attól,
melyik csúszka hol áll, ezért amit egyszer kiszámolt, azt a következő letöltés vagy mentés készen kapja, és csak összekeveri.
Új mesterkép, másik háttér, paletta vagy háló, és a program frissítése után magától újra számol."""
import hashlib
import json
import os
import shutil
import threading
import time
import zipfile

import numpy as np

FOLDER = None  # a kiszolgáló állítja be; enélkül nincs tárolás
LIMIT, SPARE = 4_000_000_000, 2_000_000_000  # legfeljebb ennyit foglalhat, és ennyi szabad helynek mindig maradnia kell
SWITCHES = ("hatter", "paletta", "halo", "haloe", "halocs", "kulon", "udvar")
ALWAYS = ("csillag", "csszin")  # olcsó, és majdnem minden képhez kell
HERE = os.path.dirname(__file__)


def _program():
    """A számoló fájlok ujjlenyomata: ha bármelyik változik, a régi részeredmény nem érvényes."""
    h = hashlib.blake2b(digest_size=16)
    for name in ("szerkeszto.py", "retegek.py", "csillagfeny.py", "halo.py", "felmeres.py"):
        with open(os.path.join(HERE, name), "rb") as f:
            h.update(f.read())
    models = os.path.join(HERE, "modellek")
    for name in sorted(os.listdir(models)) if os.path.isdir(models) else ():
        s = os.stat(os.path.join(models, name))
        h.update(f"{name}{s.st_size}{s.st_mtime_ns}".encode())
    return h.hexdigest()


PROGRAM = _program()


def ident(folder):
    """Egy lineáris kép és a hozzá tartozó mérések azonosítója."""
    out = [os.path.abspath(folder)]
    for name in ("linearis.npy", "linearis.json", "meresek.json", "fedes.npy", "zajminta.npy", "felmeres.npy"):
        try:
            out.append(os.stat(os.path.join(folder, name)).st_mtime_ns)
        except OSError:
            out.append(0)
    return out


def _pack(parts):
    arrays, plan = {}, {}
    for k, v in parts.items():
        if v is None:
            plan[k] = None
        elif isinstance(v, np.ndarray):
            arrays[k], plan[k] = v, "tomb"
        else:
            plan[k] = []
            for i, q in enumerate(v):
                if isinstance(q, np.ndarray):
                    arrays[f"{k}.{i}"] = q
                    plan[k].append("tomb")
                else:
                    plan[k].append(float(q))
    return arrays, plan


def _unpack(z, plan):
    return {k: None if v is None else z[k] if v == "tomb" else [z[f"{k}.{i}"] if q == "tomb" else q for i, q in enumerate(v)] for k, v in plan.items()}


class Store:
    """Egy kép részeredményei sávonként. ready: minden sáv megvan, csak olvasni kell."""

    def __init__(self, path, need):
        self.path, self.ready, self.tmp = path, False, None
        try:
            with open(os.path.join(path, "kesz.json")) as f:
                have = set(json.load(f)["reszek"])
            self.ready = need <= have
            if self.ready:
                os.utime(os.path.join(path, "kesz.json"))  # a rég nem használt esik ki először
        except (OSError, ValueError, KeyError):
            have = set()
        self.keys = have if self.ready else have | need | set(ALWAYS)

    def look(self, p):
        """Ezekkel a beállításokkal kell számolni, hogy minden szükséges rész meglegyen."""
        return {**p, **{k: 1.0 for k in self.keys}}

    def load(self, n):
        if not self.ready:
            return None
        try:
            with np.load(os.path.join(self.path, f"{n}.npz")) as z:
                return _unpack(z, json.loads(bytes(z["terv"]).decode()))
        except (OSError, ValueError, KeyError, zipfile.BadZipFile):
            # sérült: ezt a képet most tárolás nélkül fejezi be, legközelebb pedig elölről, egészben készül el
            self.ready, self.tmp = False, False
            shutil.rmtree(self.path, ignore_errors=True)
            return None

    def save(self, n, parts):
        if self.tmp is False or self.ready:
            return
        arrays, plan = _pack(parts)
        try:
            os.makedirs(FOLDER, exist_ok=True)
            if shutil.disk_usage(FOLDER).free < SPARE + sum(a.nbytes for a in arrays.values()):
                raise OSError("kevés a szabad hely")
            if self.tmp is None:
                self.tmp = f"{self.path}.{os.getpid()}-{threading.get_ident()}.tmp"
                shutil.rmtree(self.tmp, ignore_errors=True)
                os.makedirs(self.tmp)
            np.savez(os.path.join(self.tmp, f"{n}.npz"), terv=np.frombuffer(json.dumps(plan).encode(), np.uint8), **arrays)
        except OSError:  # tárolás nélkül is elkészül a kép
            self.drop()

    def drop(self):
        if self.tmp:
            shutil.rmtree(self.tmp, ignore_errors=True)
        self.tmp = False

    def done(self):
        if not self.tmp:
            return
        try:
            with open(os.path.join(self.tmp, "kesz.json"), "w") as f:
                json.dump(dict(reszek=sorted(self.keys)), f)
            shutil.rmtree(self.path, ignore_errors=True)
            os.rename(self.tmp, self.path)
            self.tmp = None
            prune(self.path)
        except OSError:
            self.drop()


def prune(keep=None):
    """A legrégebben használtak törlése, ha túl sok a hely. Félbemaradt mappákat is eltakarít."""
    items = []
    for e in os.scandir(FOLDER):
        if e.name.endswith(".tmp"):
            if time.time() - e.stat().st_mtime > 3600:
                shutil.rmtree(e.path, ignore_errors=True)
            continue
        try:
            items.append((os.stat(os.path.join(e.path, "kesz.json")).st_mtime, sum(f.stat().st_size for f in os.scandir(e.path)), e.path))
        except OSError:
            shutil.rmtree(e.path, ignore_errors=True)
    total = sum(q[1] for q in items)
    for _, size, path in sorted(items):
        if total <= LIMIT:
            break
        if path != keep:
            shutil.rmtree(path, ignore_errors=True)
            total -= size


def find(who, shape, p, need):
    """A képhez és a kapcsolókhoz tartozó tároló, vagy None, ha nincs mit vagy hova tárolni."""
    if not FOLDER or not who or not need:
        return None
    key = json.dumps([PROGRAM, who, list(shape), [p[k] for k in SWITCHES]])
    return Store(os.path.join(FOLDER, hashlib.blake2b(key.encode(), digest_size=16).hexdigest()), set(need))
