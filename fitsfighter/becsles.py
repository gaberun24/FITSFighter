"""Hátralévő idő becslése a már kész adagok mért ideje alapján."""
import time
from datetime import datetime, timedelta

from .eszlelesek import OFF

DRIZZLE_COST = 3.8  # ennyiszer lassabb a drizzle, amíg nincs saját mérés


def finish(window, seconds, now=None):
    """Mikor lesz kész ennyi munka, ha csak a napi munkaidőben halad? Időbélyeg."""
    now = datetime.fromtimestamp(now if now is not None else time.time())
    if not window:
        return (now + timedelta(seconds=seconds)).timestamp()
    a, b = (timedelta(hours=int(x[:2]), minutes=int(x[3:])) for x in window.split("-"))
    if a == b:
        return (now + timedelta(seconds=seconds)).timestamp()
    left = timedelta(seconds=seconds)
    day = now.replace(hour=0, minute=0, second=0, microsecond=0) - timedelta(days=1)
    for _ in range(400):
        start, end = day + a, day + b + (timedelta(days=1) if b < a else timedelta())
        start = max(start, now)
        if end > start:
            if end - start >= left:
                return (start + left).timestamp()
            left -= end - start
        day += timedelta(days=1)
    return None


def batch_share(work):
    """A futó adag kész része, 0..1. Az arányok a mért lépésidőkből jönnek."""
    part = work.get("kesz", 0) / work["ossz"] if work.get("ossz") else 0
    return {"mérés és illesztés": .4 * part, "átlag": .4 + .25 * part, "összegzés": .65 + .3 * part, "mesterkép frissítése": .97}.get(work.get("fazis"), 0.0)


def estimate(con, work, running):
    """{projekt id: hátralévő munka másodpercben}; None, ha még nincs mihez mérni."""
    done = con.execute(
        "SELECT a.projekt, a.ido, COUNT(*) * AVG(k.szel * k.mag) / 1e6 * (CASE WHEN p.kesz_drizzle=2 THEN ? ELSE 1 END) munka"
        " FROM adagok a JOIN kepek k ON k.adag=a.id JOIN projektek p ON p.id=a.projekt"
        " WHERE a.allapot='kesz' AND a.db>0 AND a.ido>0 GROUP BY a.id ORDER BY a.id DESC LIMIT 200", (DRIZZLE_COST,)).fetchall()
    speed = {}
    for key in {None, *(r["projekt"] for r in done)}:
        rows = [r for r in done if key is None or r["projekt"] == key][:12]
        if rows:
            speed[key] = sum(r["ido"] for r in rows) / sum(r["munka"] for r in rows)
    out = {}
    for r in con.execute(
            "SELECT k.projekt, SUM(k.szel * k.mag) / 1e6 mpix, p.drizzle, p.slug FROM kepek k JOIN projektek p ON p.id=k.projekt LEFT JOIN adagok a ON a.id=k.adag"
            " LEFT JOIN eszlelesek e ON e.projekt=k.projekt AND e.ejszaka=k.ejszaka AND e.eszkoz=k.eszkoz"
            " WHERE k.allapot!='hibas' AND p.indul AND COALESCE(e.be,1)=1 AND (k.adag IS NULL OR a.allapot='var') GROUP BY k.projekt"):
        s = speed.get(r["projekt"], speed.get(None))
        if s is None:
            out[r["projekt"]] = None
            continue
        sec = r["mpix"] * s * (DRIZZLE_COST if r["drizzle"] == 2 else 1)
        if running and work.get("projekt") == r["slug"]:
            waiting = con.execute("SELECT COUNT(*) FROM adagok WHERE projekt=? AND allapot='var' AND NOT " + OFF.format("adagok.id"), (r["projekt"],)).fetchone()[0]
            sec *= 1 - batch_share(work) / max(waiting, 1)
        out[r["projekt"]] = sec
    return out
