"""A nyelvi fájlok egyformák-e, és minden oldal elérhető-e."""
import dataclasses
import json
import re
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from fitsfighter import web
from fitsfighter.config import Config

FOLDER = Path(web.__file__).parent / "web"
LANGS = {q: json.loads((FOLDER / "nyelv" / f"{q}.json").read_text(encoding="utf-8")) for q in ("en", "de", "fr", "es")}


@pytest.mark.parametrize("lang", LANGS)
def test_ugyanazok_a_szovegek_es_helyorzok(lang):
    d = LANGS[lang]
    assert set(d) == set(LANGS["en"]) and len(d) > 600
    for k, v in d.items():
        assert v.strip() and sorted(re.findall(r"\{\d\}", k)) == sorted(re.findall(r"\{\d\}", v)), k
        assert not re.search("[őűŐŰ]", v), v  # magyar szöveg maradt benne


def test_a_felulet_uj_szovegei_le_vannak_forditva():
    """A t('…') hívások szövege szerepeljen a szótárban."""
    for f in FOLDER.glob("*.js"):
        for k in re.findall(r"\bt\('([^']+)'", f.read_text(encoding="utf-8")):
            assert k in LANGS["en"], (f.name, k)


def test_minden_oldal_elerheto(tmp_path):
    cfg = Config(raw=tmp_path, data=tmp_path / "s", db=tmp_path / "ff.db", cache=tmp_path / "k", host="", port=0, settle=0, window="", read_mbs=0, batch=10)
    c = TestClient(web.create(cfg))
    html = c.get("/").text
    assert "data-asztali" not in html and "data-asztali" in TestClient(web.create(dataclasses.replace(cfg, desktop=True))).get("/").text
    for name in re.findall(r'(?:src|href)="([a-z]+\.(?:js|css))"', html):
        assert c.get("/" + name).status_code == 200, name
    assert {f.name for f in FOLDER.iterdir() if f.is_file()} == set(web.PAGES)
    assert c.get("/nyelv/de.json").json()["Mentés"] == "Speichern" and c.get("/nyelv/xx.json").status_code == 422 and c.get("/config.py").status_code == 404
