"""SQLite adatbázis. A webszerver és a feldolgozó is ezen keresztül beszél egymással."""
import json
import sqlite3
import time

SCHEMA = """
CREATE TABLE IF NOT EXISTS projektek(
  id INTEGER PRIMARY KEY, slug TEXT UNIQUE, nev TEXT NOT NULL, szuro TEXT NOT NULL, ra REAL, dec REAL,
  cel REAL NOT NULL DEFAULT 20, csak_stack INTEGER NOT NULL DEFAULT 0, sor REAL NOT NULL,
  drizzle INTEGER NOT NULL DEFAULT 1, szigma REAL NOT NULL DEFAULT 3, sulyozas TEXT NOT NULL DEFAULT 'zaj_elesseg',
  gen INTEGER NOT NULL DEFAULT 1, kesz_gen INTEGER NOT NULL DEFAULT 0, kesz_db INTEGER NOT NULL DEFAULT 0, kesz_drizzle INTEGER,
  ref TEXT, meret TEXT, frissitve REAL, hiba TEXT, kulso TEXT);
CREATE TABLE IF NOT EXISTS kepek(
  id INTEGER PRIMARY KEY, projekt INTEGER REFERENCES projektek(id), ut TEXT UNIQUE NOT NULL, uid TEXT UNIQUE,
  meret INTEGER, mtime REAL, ido TEXT, ejszaka TEXT, exp REAL, eszkoz TEXT, szel INTEGER, mag INTEGER, bayer TEXT,
  allapot TEXT NOT NULL DEFAULT 'uj', ok TEXT, kezi INTEGER NOT NULL DEFAULT 0,
  fwhm REAL, csillag INTEGER, hatter REAL, zaj REAL, atlatszo REAL, suly REAL, h TEXT, sik TEXT, adag INTEGER, ivmp REAL);
CREATE INDEX IF NOT EXISTS kepek_projekt ON kepek(projekt, ido);
CREATE INDEX IF NOT EXISTS kepek_adag ON kepek(adag);
CREATE TABLE IF NOT EXISTS adagok(
  id INTEGER PRIMARY KEY, projekt INTEGER NOT NULL REFERENCES projektek(id), ejszaka TEXT, allapot TEXT NOT NULL DEFAULT 'var',
  gen INTEGER NOT NULL DEFAULT 0, fajl TEXT, db INTEGER NOT NULL DEFAULT 0, kizart REAL, ido REAL);
CREATE TABLE IF NOT EXISTS kalibralok(
  id INTEGER PRIMARY KEY, ut TEXT UNIQUE NOT NULL, uid TEXT, meret INTEGER, mtime REAL, fajta TEXT NOT NULL, eszkoz TEXT, szel INTEGER, mag INTEGER,
  exp REAL, gain REAL, hofok REAL, szuro TEXT, ejszaka TEXT);
CREATE TABLE IF NOT EXISTS valtozatok(
  id INTEGER PRIMARY KEY, projekt INTEGER NOT NULL REFERENCES projektek(id), nev TEXT NOT NULL, beallitas TEXT NOT NULL, ido REAL NOT NULL);
CREATE TABLE IF NOT EXISTS naplo(id INTEGER PRIMARY KEY, ido REAL NOT NULL, projekt INTEGER, szoveg TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS kihagyott(ut TEXT PRIMARY KEY, meret INTEGER, mtime REAL, ok TEXT);
CREATE TABLE IF NOT EXISTS eszlelesek(
  projekt INTEGER NOT NULL REFERENCES projektek(id), ejszaka TEXT NOT NULL, eszkoz TEXT NOT NULL, be INTEGER NOT NULL DEFAULT 1, hely INTEGER, fej TEXT,
  PRIMARY KEY(projekt, ejszaka, eszkoz));
CREATE TABLE IF NOT EXISTS felszerelesek(eszkoz TEXT PRIMARY KEY, adat TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS helyek(id INTEGER PRIMARY KEY, nev TEXT NOT NULL, leiras TEXT, lat REAL NOT NULL, lon REAL NOT NULL, horizont TEXT);
CREATE TABLE IF NOT EXISTS ertekek(kulcs TEXT PRIMARY KEY, ertek TEXT);
"""


def connect(path):
    path.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(path, timeout=30, isolation_level=None, check_same_thread=False)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA journal_mode=WAL")
    con.execute("PRAGMA synchronous=NORMAL")
    con.execute("PRAGMA foreign_keys=ON")
    con.executescript(SCHEMA)
    extra = {"projektek": ("kesz_drizzle INTEGER", "wcs TEXT", "wcs_kep TEXT", "szerk TEXT", "ustokos INTEGER NOT NULL DEFAULT 0", "mintazat INTEGER NOT NULL DEFAULT 0", "szinpont INTEGER NOT NULL DEFAULT 0", "alapos INTEGER NOT NULL DEFAULT 0", "legjobb INTEGER NOT NULL DEFAULT 100", "kezi INTEGER NOT NULL DEFAULT 0", "indul INTEGER NOT NULL DEFAULT 1", "torolt INTEGER NOT NULL DEFAULT 0"),
             "adagok": ("minta TEXT",),
             "kepek": ("gain REAL", "hofok REAL", "szuro TEXT", "kalib TEXT")}
    for table, cols in extra.items():
        have = {r[1] for r in con.execute(f"PRAGMA table_info({table})")}
        for col in cols:  # későbbi verziókban hozzáadott oszlopok
            if col.split()[0] not in have:
                try:
                    con.execute(f"ALTER TABLE {table} ADD COLUMN {col}")
                except sqlite3.OperationalError:  # a másik folyamat épp most adta hozzá
                    pass
    return con


def get(con, key, default=None):
    r = con.execute("SELECT ertek FROM ertekek WHERE kulcs=?", (key,)).fetchone()
    return default if r is None else json.loads(r[0])


def put(con, key, value):
    con.execute("INSERT INTO ertekek VALUES(?,?) ON CONFLICT(kulcs) DO UPDATE SET ertek=excluded.ertek", (key, json.dumps(value)))


def log(con, text, project=None):
    con.execute("INSERT INTO naplo(ido, projekt, szoveg) VALUES(?,?,?)", (time.time(), project, text))
    con.execute("DELETE FROM naplo WHERE id < (SELECT MAX(id) FROM naplo) - 2000")
