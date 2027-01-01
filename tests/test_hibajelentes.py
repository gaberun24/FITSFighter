"""Hibajelentés: benne van, ami kell, és nincs benne, ami a felhasználóra vagy a helyére utal."""
import io
import json
import os
import shutil
import socket
import subprocess
import zipfile

import pytest
from fastapi.testclient import TestClient

from fitsfighter import hibajelentes as hj, web, worker
from test_server import H1, drain, env, rows, shoot  # noqa: F401  az env közös fixture

HOME, USER = os.path.expanduser("~"), os.path.basename(os.path.expanduser("~"))


@pytest.fixture
def ready(env):
    shoot(env.raw / "Kovács család" / "titkos mappa", 6, INSTRUME="Seestar S50", TELESCOP="S50_a1b2c3d4", SITELAT=45.1234, SITELONG=21.5678)
    w, c = worker.Worker(env), TestClient(web.create(env), raise_server_exceptions=False)
    c.post("/api/helyek", json=dict(nev="Nagymama kertje", leiras="Zalaapáti, Zala, Magyarország", lat=46.7345, lon=17.1111), headers=H1)
    drain(w)
    return env, w, c


def test_kitakaras(ready):
    env, w, _ = ready
    clean = hj.Cleaner(w.con, env)
    for text, want in {
        f"File \"{HOME}/Documents/FITSFighter/fitsfighter/worker.py\", line 12, in batch": 'File "…/fitsfighter/worker.py", line 12, in batch',
        "[Errno 2] No such file or directory: '/Volumes/Közös/Kovács család/M 31 képek/Light_001 (2).fit'": "[Errno 2] No such file or directory: '<mappa>/<fájl>.fit'",
        r"PermissionError: 'C:\\Users\\Kovacs Bela\\Pictures\\DSC_0001.NEF'": "PermissionError: '<mappa>/<fájl>.NEF'",
        r"nem nyílik: D:\foto\2024\DSC_1.nef": "nem nyílik: <mappa>/<fájl>.nef",
        f"hiba itt: {env.raw}/Kovács család/x.fit": "hiba itt: <mappa>/<fájl>.fit",
        "Seestar S50 S50_a1b2c3d4: kész": "Seestar S50 <gyári szám>: kész",
        "Nagymama kertje, Zalaapáti": "<hely>, <hely>",
        "http://192.168.1.20:8000 és 127.0.0.1:8000": "http://<cím>:8000 és 127.0.0.1:8000",
        "Light_M 51_10.0s_IRCUT_20250403.fit kihagyva": "Light_M <kép>.fit kihagyva",
        "85 képből 84 a stackben, 1080/1920 px, 0,5″ hiba, opencv 5.1.0.95": "85 képből 84 a stackben, 1080/1920 px, 0,5″ hiba, opencv 5.1.0.95",
    }.items():
        assert clean(text) == want, text
    assert USER not in clean(f"szia {USER}!") and socket.gethostname() not in clean(f"gép: {socket.gethostname()}")


def test_jelentes_tartalma(ready):
    env, w, c = ready
    hj.remember(w.con, "feldolgozó", FileNotFoundError(2, "No such file", str(env.raw / "Kovács család" / "titkos mappa" / "a.fit")))
    c.put("/api/projekt/m-51-ircut/szerkeszto", json=dict(zaj=.5), headers=H1)
    r = c.get("/api/hibajelentes", params=dict(slug="m-51-ircut")).json()
    text, parts = json.dumps(r, ensure_ascii=False), {k: v for k, v in r}
    assert list(parts) == ["Program", "Számítógép", "Projekt", "Hibák", "Napló"]
    for secret in ("Kovács", "titkos", "a1b2c3d4", "45.12", "45,12", "21.56", "46.73", "46,73", "Nagymama", "Zalaapáti", str(env.raw), str(env.data), HOME, USER):
        assert secret.lower() not in text.lower(), secret
    p = dict(parts["Projekt"])
    assert p["Név"] == "M 51, IRCUT" and p["Képek"].startswith("6 jo") and "Seestar S50, 420 × 520, GRBG, 10 s, 6 kép" in p["Felszerelés"] and "zaj=0.5" in p["Kidolgozás"]
    assert "FileNotFoundError" in text and "mesterkép kész" in text and "numpy" in dict(parts["Számítógép"])["Csomagok"]
    assert [k for k, _ in c.get("/api/hibajelentes").json()] == ["Program", "Számítógép", "Hibák", "Napló"]
    assert c.get("/api/hibajelentes", params=dict(slug="nincs")).status_code == 404


def test_varatlan_hibak_megmaradnak(ready, monkeypatch):
    env, w, c = ready
    monkeypatch.setattr(web.eszlelesek, "statistics", lambda *a: 1 / 0)
    r = c.get("/api/statisztika")
    assert r.status_code == 500 and r.json() == {"detail": "A program hibát jelzett"}  # a részletek nem kerülnek az oldalra
    c.get("/api/statisztika")
    errors = [json.loads(q[0]) for q in rows(w, "SELECT ertek FROM ertekek WHERE kulcs='hibak'")][0]
    assert len(errors) == 1 and errors[0][1] == "weboldal, GET /api/statisztika" and "ZeroDivisionError" in errors[0][2]  # az ismétlődő hiba csak egyszer
    monkeypatch.setattr(w, "work", lambda p: {}["nincs"])
    w.step()
    errors = json.loads(rows(w, "SELECT ertek FROM ertekek WHERE kulcs='hibak'")[0][0])
    assert [e[1] for e in errors] == ["weboldal, GET /api/statisztika", "feldolgozó"] and "KeyError" in errors[1][2]
    for k in range(9):
        hj.remember(w.con, "x", ValueError(k))
    assert len(json.loads(rows(w, "SELECT ertek FROM ertekek WHERE kulcs='hibak'")[0][0])) == hj.KEEP


def test_mentes_keppel_es_asztali_naplo(ready, tmp_path, monkeypatch):
    env, w, c = ready
    text = "Pontosan ez a szöveg, ékezettel."
    assert c.post("/api/hibajelentes.zip", json=dict(szoveg=text)).status_code == 403
    z = zipfile.ZipFile(io.BytesIO(c.post("/api/hibajelentes.zip", json=dict(szoveg=text, slug="m-51-ircut"), headers=H1).content))
    assert z.namelist() == ["hibajelentes.txt", "kep.jpg"] and z.read("hibajelentes.txt").decode() == text
    assert z.read("kep.jpg") == (env.cache / "m-51-ircut" / "kep.jpg").read_bytes()
    assert zipfile.ZipFile(io.BytesIO(c.post("/api/hibajelentes.zip", json=dict(szoveg=text), headers=H1).content)).namelist() == ["hibajelentes.txt"]
    (tmp_path / "naplo").mkdir()
    (tmp_path / "naplo" / "feldolgozo.log").write_text(f"x\nSegmentation fault {HOME}/valami/kep.fit\n")
    monkeypatch.setenv("FF_NAPLO", str(tmp_path / "naplo"))
    parts = dict(c.get("/api/hibajelentes").json())
    assert "Segmentation fault" in parts["feldolgozo.log"][-1] and USER not in json.dumps(parts) and "web.log" not in parts


DESKTOP = os.path.join(os.path.dirname(__file__), "..", "asztali", "jelentes.js")


@pytest.mark.skipif(not shutil.which("node") or not os.path.exists(DESKTOP), reason="node vagy asztali mappa nélkül nem fut")
def test_inditasi_jelentes():
    """Ha a motor el sem indul, az ablak ezt a szöveget menti: a hiba benne van, a felhasználóra utaló részek nincsenek."""
    log = f"Traceback\n  File \"{HOME}/Apps/motor/fitsfighter/web.py\", line 3\nOSError: [Errno 28] nincs hely: '{HOME}/Library/Kovács család/ff.db'\n{USER} itt járt"
    code = f"const j=require({json.dumps(os.path.abspath(DESKTOP))});console.log(JSON.stringify([j.startReport('0.1.0','A motor leállt (1).',f=>f==='web.log'?{json.dumps(log)}:''),Object.values(j.TEXTS).map(t=>t.length)]))"
    r = subprocess.run(["node", "-e", code], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    text, sizes = json.loads(r.stdout)
    assert "FITSFighter 0.1.0" in text and "A motor leállt (1)." in text and "Errno 28" in text and "…/fitsfighter/web.py" in text and sizes == [8] * 5
    assert HOME not in text and USER not in text and "Kovács" not in text


@pytest.mark.skipif(not shutil.which("node") or not os.path.exists(DESKTOP), reason="node vagy asztali mappa nélkül nem fut")
def test_szabad_kapu():
    """A Chromium által tiltott kapukat (mind 10080 alatt) nem adja, a foglaltat kihagyja."""
    code = f"""const f=require({json.dumps(os.path.abspath(os.path.join(os.path.dirname(DESKTOP), 'kapu.js')))}),net=require('net');(async()=>{{
      const got=[];for(let i=0;i<40;i++)got.push(await f());
      const s=net.createServer();await new Promise(r=>s.listen(got[0],'127.0.0.1',r));const q=[got[0],got[0],got[1]];const next=await f(5,()=>q.shift());
      let none='';try{{await f(3,()=>got[0])}}catch(e){{none=e.message}}s.close();console.log(JSON.stringify([Math.min(...got),Math.max(...got),new Set(got).size,next===got[1],none]))}})()"""
    r = subprocess.run(["node", "-e", code], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    low, high, many, skipped, none = json.loads(r.stdout)
    assert 20000 <= low < high < 60000 and many > 30 and skipped and "Nincs szabad kapu" in none
