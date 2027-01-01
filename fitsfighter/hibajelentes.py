"""Hibajelentés: összeszedi, ami egy hiba megértéséhez kell, és kitakarja belőle, ami a felhasználóra vagy a helyére utal.

A program sehova nem küldi el. A felhasználó látja a teljes szöveget, elmenti vagy kimásolja, és ő adja oda, akinek akarja."""
import json
import os
import platform
import re
import shutil
import socket
import sys
import time
import traceback
from importlib import metadata

from . import __version__, db, eszlelesek, gep, platesolve

KEEP = 6  # ennyi utolsó hiba marad meg
OWN = ("cel", "drizzle", "szigma", "sulyozas", "ustokos", "mintazat", "szinpont", "alapos", "legjobb", "gen", "kesz_gen", "kesz_db", "kesz_drizzle")
IMAGES = r"fits?|fts|nef|nrw|cr2|cr3|arw|dng|raf|rw2|orf|pef|tiff?|jpe?g|png|xisf|ser"


# ---- a program hibái, amíg a felhasználó nem jelenti ----

def remember(con, where, error):
    """Egy váratlan hiba helye és szövege az adatbázisba, hogy a jelentésbe utólag is bekerülhessen."""
    text = "".join(traceback.format_exception(error))[-3000:]
    old = [q for q in db.get(con, "hibak", []) if q[2] != text]  # ugyanaz a hiba csak egyszer, a legutóbbi időponttal
    db.put(con, "hibak", [*old, [time.time(), where, text]][-KEEP:])


# ---- kitakarás ----

class Cleaner:
    """Kiveszi a szövegből a mappákat, a képfájlok nevét, a gyári számokat, az észlelési helyeket, a felhasználó és a gép nevét."""

    def __init__(self, con, cfg):
        words = {}
        for r in con.execute("SELECT DISTINCT eszkoz FROM kepek UNION SELECT DISTINCT eszkoz FROM kalibralok"):
            serial = (r[0] or "")[len(eszlelesek.device(r[0])):].strip()
            if serial:
                words[serial] = "<gyári szám>"
        for r in con.execute("SELECT nev, leiras FROM helyek"):
            for part in [r["nev"], *(r["leiras"] or "").split(",")]:
                words[(part or "").strip()] = "<hely>"
        home = os.path.expanduser("~")
        for name, mark in ((os.path.basename(home), "<felhasználó>"), (socket.gethostname(), "<gép>"), (socket.gethostname().split(".")[0], "<gép>")):
            if name.lower() not in ("fitsfighter", "root", "localhost"):
                words[name] = mark
        self.words = [(re.compile(rf"(?<!\w){re.escape(w)}(?!\w)", re.I), m) for w, m in sorted(words.items(), key=lambda q: -len(q[0])) if len(w) >= 3]
        self.roots = sorted({str(q) for q in (home, cfg.raw, cfg.data, cfg.cache, os.path.dirname(cfg.db)) if len(str(q)) > 3}, key=len, reverse=True)

    @staticmethod
    def path(p):
        """Egy teljes útvonalból a program saját fájljainál a programon belüli rész marad, másnál csak a kiterjesztés."""
        q = p.replace("\\", "/")
        for mark in ("/site-packages/", "/python3.", "/fitsfighter/"):
            i = q.rfind(mark)
            if i >= 0 and q.endswith((".py", ".pyd", ".so", ".dll", ".onnx")):
                return "…" + q[i:]
        return "<mappa>/<fájl>" + (os.path.splitext(q)[1] if re.search(r"\.\w{1,6}$", q) else "")

    def __call__(self, text):
        s = str(text)
        # előbb az idézőjelek közötti útvonalak, mert azokban szóköz is lehet
        s = re.sub(r"""(['"])((?:[A-Za-z]:)?[\\/]{1,2}[^'"\n]+)\1""", lambda m: m[1] + self.path(m[2]) + m[1], s)
        # idézőjel nélkül: egy képfájl nevéig minden az útvonalhoz tartozik, a szóközös mappanevek is
        s = re.sub(rf"(?<![\w.:/\\<…])(?:[A-Za-z]:[\\/]|\\\\|/)[^\n'\"<>|]*?\.(?:{IMAGES})\b", lambda m: self.path(m[0]), s, flags=re.I)
        for root in self.roots:
            s = re.sub(re.escape(root) + r"(?:[\\/][^\s'\"<>|,;()]*)?", lambda m: self.path(m[0]), s)
        s = re.sub(r"(?<![\w.:/\\<…])(?:[A-Za-z]:[\\/]|\\\\|/)(?:[^\s\\/:'\"<>|,;()]+[\\/])+[^\s\\/:'\"<>|,;()]*", lambda m: self.path(m[0]), s)
        s = re.sub(rf"[^\s'\"/\\<>]+\.({IMAGES})\b", r"<kép>.\1", s, flags=re.I)
        s = re.sub(r"\b(?!127\.0\.0\.1\b)[1-9]\d{1,2}(?:\.\d{1,3}){3}\b(?!\.\d)", "<cím>", s)  # egyjegyűvel verziószám kezdődik
        for word, mark in self.words:
            s = word.sub(mark, s)
        return s


# ---- a jelentés részei ----

def _version(name):
    try:
        return metadata.version(name)
    except metadata.PackageNotFoundError:
        return "nincs"


def _machine(cfg):
    out = [("Rendszer", platform.platform()), ("Processzor", f"{platform.machine()}, {os.cpu_count()} mag"), ("Python", platform.python_version())]
    if have := memory():
        out.append(("Memória", f"{have:.1f} GB, max. {cfg.memory:.1f} GB"))
    try:
        out.append(("Szabad hely", f"{shutil.disk_usage(cfg.data if os.path.isdir(cfg.data) else os.path.dirname(cfg.db)).free / 1e9:.0f} GB"))
    except OSError:
        pass
    g = gep.info()
    speed = f", processzor {g['cpu']} mp, videokártya {g['gpu']} mp" if g["mert"] else ""
    out.append(("Hálók", f"{'videokártya' if g['aktiv'] == 'gpu' else 'processzor'} ({g['mod']}{speed}) {g['fajta'] or 'nincs ONNX Runtime'} {', '.join(g['nevek'])}{' HIBA: ' + g['hiba'] if g['hiba'] else ''}".strip()))
    out.append(("Csomagok", ", ".join(f"{n} {_version(n)}" for n in ("numpy", "opencv-python-headless", "onnxruntime", "onnxruntime-directml", "fastapi", "rawpy"))))
    return out


def memory():
    """A gép memóriája GB-ban; None, ha nem derül ki."""
    try:
        if os.name == "nt":
            import ctypes
            info = (ctypes.c_ulonglong * 8)()  # MEMORYSTATUSEX: az első nyolc bájtban a méret és a terhelés, utána a teljes memória
            ctypes.cast(info, ctypes.POINTER(ctypes.c_ulong))[0] = ctypes.sizeof(info)
            return info[1] / 1e9 if ctypes.windll.kernel32.GlobalMemoryStatusEx(info) else None
        return os.sysconf("SC_PAGE_SIZE") * os.sysconf("SC_PHYS_PAGES") / 1e9
    except (OSError, ValueError, AttributeError):
        return None


def _project(con, p):
    """A projekt beállításai és számai; a képek helye és neve nincs benne."""
    get = lambda q, *a: con.execute(q, (p["id"], *a)).fetchall()
    out = [("Név", f"{p['nev']}, {p['szuro']}" + (", kész stack" if p["csak_stack"] else ""))]
    if rows := get("SELECT allapot, COUNT(*) n, ROUND(SUM(exp)) mp FROM kepek WHERE projekt=? GROUP BY allapot"):
        out.append(("Képek", ", ".join(f"{r['n']} {r['allapot']} ({r['mp'] / 60:.0f} perc)" for r in rows)))
        out.append(("Felszerelés", "; ".join(f"{eszlelesek.device(r['eszkoz'])}, {r['szel']} × {r['mag']}, {r['bayer']}, {r['exp']:g} s, {r['n']} kép, {r['db']} éjszaka" for r in get(
            "SELECT eszkoz, szel, mag, bayer, exp, COUNT(*) n, COUNT(DISTINCT ejszaka) db FROM kepek WHERE projekt=? GROUP BY 1,2,3,4,5 ORDER BY n DESC LIMIT 6"))))
        if why := get("SELECT ok, COUNT(*) n FROM kepek WHERE projekt=? AND ok IS NOT NULL GROUP BY ok ORDER BY n DESC LIMIT 8"):
            out.append(("Kihagyva", ", ".join(f"{r['n']} {r['ok']}" for r in why)))
        r = get("SELECT AVG(fwhm) f, AVG(csillag) c, AVG(hatter) h, AVG(zaj) z, AVG(ivmp) s FROM kepek WHERE projekt=? AND fwhm IS NOT NULL")[0]
        if r["f"]:
            out.append(("Átlagos kép", f"csillagméret {r['f']:.1f} px, {r['c']:.0f} csillag, háttér {r['h']:.0f}, zaj {r['z']:.1f}" + (f", {r['s']:.2f}″/px" if r["s"] else ", ismeretlen lépték")))
        out.append(("Adagok", ", ".join(f"{r['n']} {r['allapot']}" for r in get("SELECT allapot, COUNT(*) n FROM adagok WHERE projekt=? GROUP BY allapot")) or "nincs"))
    out.append(("Beállítások", ", ".join(f"{k}={p[k]}" for k in OWN)))
    sky = json.loads(p["wcs"]) if p["wcs"] else {}
    out.append(("Égi hely", f"megvan, {sky['db']} csillag, {platesolve.pixel_scale(sky):.2f}″/px, hiba {sky['rms']:.2f}″" if "cd" in sky else "nem sikerült" if sky else "célpont nélkül nem kereshető" if p["ra"] is None else "nincs"))
    out.append(("Kész kép", " × ".join(map(str, json.loads(p["meret"]))) if p["meret"] else "nincs"))
    if p["szerk"]:
        out.append(("Kidolgozás", ", ".join(f"{k}={v}" for k, v in json.loads(p["szerk"]).items() if v not in (None, 0, 0.0, "", False))))
    if p["hiba"]:
        out.append(("Hiba", p["hiba"]))
    return out


def _tail(folder, name, size=1500):
    try:
        with open(os.path.join(folder, name), "rb") as f:
            f.seek(max(0, os.fstat(f.fileno()).st_size - size))
            return f.read().decode("utf-8", "replace").strip()
    except OSError:
        return ""


def report(con, cfg, p=None):
    """[(cím, [(név, érték) vagy szöveges sor, …]), …], már kitakarva."""
    clean, stamp = Cleaner(con, cfg), lambda t: time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(t))
    work = db.get(con, "dolgozo", {})
    out = [("Program", [("Verzió", f"{__version__}, {'asztali program' if cfg.desktop else 'szerver'}"),
                        ("Feldolgozó", ", ".join(str(work[k]) for k in ("allapot", "fazis") if work.get(k)) + ("" if time.time() - work.get("ido", 0) < 60 else f", utoljára {stamp(work['ido'])}" if work.get("ido") else ", még nem futott")),
                        ("Projektek", str(con.execute("SELECT COUNT(*) FROM projektek WHERE torolt=0").fetchone()[0]))]),
           ("Számítógép", _machine(cfg))]
    if p is not None:
        out.append(("Projekt", _project(con, p)))
    if errors := db.get(con, "hibak", []):
        out.append(("Hibák", [line for t, where, text in reversed(errors) for line in (f"[{stamp(t)}] {where}", *text.strip().split("\n"), "")]))
    out.append(("Napló", [f"[{stamp(r['ido'])}] {r['szoveg']}" for r in con.execute("SELECT ido, szoveg FROM naplo ORDER BY id DESC LIMIT 40")]))
    if folder := os.environ.get("FF_NAPLO"):  # az asztali program ide írja, amit a két folyamat a képernyőre írna: összeomlásnál ez az egyetlen nyom
        for name in ("web.log", "feldolgozo.log"):
            if text := _tail(folder, name):
                out.append((name, text.split("\n")))
    return [[title, [[q[0], clean(q[1])] if isinstance(q, tuple) else clean(q) for q in lines]] for title, lines in out]


if __name__ == "__main__":
    from . import config
    c = config.load()
    for title, lines in report(db.connect(c.db), c):
        print(f"== {title}", *(": ".join(q) if isinstance(q, list) else q for q in lines), sep="\n", file=sys.stdout)
