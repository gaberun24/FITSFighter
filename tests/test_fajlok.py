"""Fájlcsere foglalt fájlnál, és az asztali indító leállása."""
import os
import subprocess
import sys

import pytest

from fitsfighter import fajlok


def test_foglalt_fajlnal_ujraprobalja(tmp_path, monkeypatch):
    (tmp_path / "uj").write_text("uj")
    (tmp_path / "regi").write_text("regi")
    real, tries = os.replace, []

    def busy(a, b):
        tries.append(1)
        if len(tries) < 3:
            raise PermissionError("foglalt")
        real(a, b)

    monkeypatch.setattr(fajlok.os, "replace", busy)
    monkeypatch.setattr(fajlok, "WINDOWS", True)
    fajlok.replace(tmp_path / "uj", tmp_path / "regi")
    assert len(tries) == 3 and (tmp_path / "regi").read_text() == "uj"
    tries.clear()
    monkeypatch.setattr(fajlok, "PATIENCE", 0)
    with pytest.raises(PermissionError):
        fajlok.replace(tmp_path / "uj", tmp_path / "regi")


def test_urites(tmp_path):
    (tmp_path / "a").write_bytes(b"x" * 100)
    fajlok.flush(tmp_path / "a")
    assert (tmp_path / "a").read_bytes() == b"x" * 100


@pytest.mark.parametrize("what", ("web", "feldolgozo"))
def test_asztali_indito_leall_ha_az_ablak_eltunik(tmp_path, what):
    """A bemenet lezárása után magától kilép, nem marad árva folyamat."""
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    env = dict(os.environ, PYTHONPATH=os.pathsep.join([root, os.environ.get("PYTHONPATH", "")]), FF_HOME=str(tmp_path / "adat"), FF_RAW=str(tmp_path), FF_PORT="0", FF_WINDOW="")
    p = subprocess.Popen([sys.executable, "-m", "fitsfighter.asztali", what], stdin=subprocess.PIPE, stderr=subprocess.PIPE, env=env, cwd=root)
    with pytest.raises(subprocess.TimeoutExpired):
        p.wait(3)
    p.stdin.close()
    p.wait(25)
    assert b"Traceback" not in p.stderr.read()


def test_asztali_beallitasok(tmp_path):
    """A memóriakeret a gép felét kapja, a katalógus a csomagból jön; amit kívülről megadtak, azt nem írja felül."""
    from fitsfighter import asztali
    env = {}
    asztali.prepare(env, 32, str(tmp_path))
    assert env == {"FF_MEMORY_GB": "16.0"}  # katalógus nélküli csomagban nem mutat nem létező fájlra
    (tmp_path / "katalogus").mkdir()
    (tmp_path / "katalogus" / "tycho2.npy").write_bytes(b"x")
    asztali.prepare(env := {"FF_MEMORY_GB": "5"}, 32, str(tmp_path))
    assert env == {"FF_MEMORY_GB": "5", "FF_CATALOG": str(tmp_path / "katalogus" / "tycho2.npy")}
    main = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "asztali", "main.js")
    if os.path.exists(main):  # az indító ablak nem írhatja felül a géphez igazított keretet
        assert "FF_MEMORY_GB" not in open(main, encoding="utf-8").read()
