"""Beállítások környezeti változókból; a szerveren a systemd-egység adja meg őket."""
import os
from dataclasses import dataclass
from pathlib import Path


@dataclass
class Config:
    raw: Path          # nyers képek, csak olvassuk
    data: Path         # részstackek és mesterképek (NAS)
    db: Path           # adatbázis (helyi lemez)
    cache: Path        # előnézetek (helyi lemez)
    host: str
    port: int
    settle: int        # ennyi másodpercig nem változhat a mappa, mielőtt nekilát
    window: str        # napi munkaidő, pl. 07:00-23:30; üres = mindig
    read_mbs: float    # NAS-olvasási korlát, MB/s; 0 = nincs
    batch: int         # képek száma egy adagban (1080p)
    memory: float = 3.0  # ennyi GB-ot használhat a feldolgozó
    survey: bool = False  # letölthet-e égboltképet a háttérhez (csak az égi koordinátát küldi el)
    desktop: bool = False  # asztali program: a felhasználó a gépe bármelyik mappájából hozzáadhat képeket
    catalog: Path = None  # Tycho-2 a plate solvinghoz; ha nincs meg, a program enélkül is működik


def load():
    e = os.environ.get
    home = Path(e("FF_HOME", "adat"))
    base = Path(e("FF_DB", home / "fitsfighter.db"))
    return Config(
        raw=Path(e("FF_RAW", "nyers")), data=Path(e("FF_DATA", home / "stack")), db=Path(e("FF_DB", home / "fitsfighter.db")),
        cache=Path(e("FF_CACHE", home / "elonezet")), host=e("FF_HOST", "127.0.0.1"), port=int(e("FF_PORT", "8000")),
        settle=int(e("FF_SETTLE", "300")), window=e("FF_WINDOW", "07:00-23:30"), read_mbs=float(e("FF_READ_MBS", "50")),
        batch=int(e("FF_BATCH", "100")), memory=float(e("FF_MEMORY_GB", "3")),
        catalog=Path(e("FF_CATALOG", base.parent / "tycho2.npy")), survey=e("FF_FELMERES", "1") == "1", desktop=e("FF_ASZTALI") == "1")
