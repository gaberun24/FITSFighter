"""A licenc: a hivatalos GPL-szöveg van a tárhelyben és a programban, és minden beépített könyvtár szerepel a listán."""
import glob
import json
import re
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from fitsfighter import web
from fitsfighter.config import Config

ROOT = Path(__file__).resolve().parent.parent
BOOK = ROOT / "fitsfighter" / "licencek"


def test_a_ket_licencfajl_ugyanaz():
    if not (ROOT / "LICENSE").is_file():
        pytest.skip("a szerveren nincs ott a tárhely gyökere")
    text = (ROOT / "LICENSE").read_text(encoding="utf-8")
    assert text == (BOOK / "licenc.txt").read_text(encoding="utf-8")
    assert "GNU GENERAL PUBLIC LICENSE" in text[:80] and "Version 3, 29 June 2007" in text[:160] and "17. Interpretation of Sections 15 and 16." in text
    assert json.loads((ROOT / "asztali" / "package.json").read_text(encoding="utf-8"))["license"] == "GPL-3.0-or-later"


def test_a_program_megmutatja(tmp_path):
    c = TestClient(web.create(Config(raw=tmp_path, data=tmp_path / "s", db=tmp_path / "ff.db", cache=tmp_path / "k", host="", port=0, settle=0, window="", read_mbs=0, batch=10)))
    for name in ("licenc", "jogok", "masok"):
        assert c.get(f"/licenc/{name}.txt").text == (BOOK / f"{name}.txt").read_text(encoding="utf-8")
    assert c.get("/licenc/web.txt").status_code == 422
    page = (ROOT / "fitsfighter" / "web" / "beallitas.js").read_text(encoding="utf-8")
    assert "tilos" not in page[page.index('id="jogi"'):page.index('id="hibg"')]  # a GPL-lel nem fér össze tiltás


def test_minden_beepitett_konyvtar_a_listan_van():
    plain = lambda s: re.sub(r"[^a-z0-9]", "", s.lower())
    text = plain((BOOK / "masok.txt").read_text(encoding="utf-8"))
    other = {"opencvpythonheadless": "opencv", "onnxruntimedirectml": "onnxruntime", "protobuf": "protocolbuffers"}
    found = glob.glob(str(ROOT / "asztali" / "motor" / "*" / "python" / "**" / "*.dist-info"), recursive=True)
    if not found:
        pytest.skip("nincs összerakva a motor")
    for name in {Path(f).name.split("-")[0] for f in found}:
        assert other.get(plain(name), plain(name)) in text, name
