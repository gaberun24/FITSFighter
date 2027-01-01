"""Min fussanak a neurális hálók: választás, mérés, és hogy a videokártya hibája ne vigye el a képet."""
import os
import types

import numpy as np
import pytest

from fitsfighter import gep, halo

NET = os.path.join(halo.FOLDER, "zaj.onnx")
pytestmark = pytest.mark.skipif(not os.path.isfile(NET), reason="nincs modell")


def card(monkeypatch, tmp_path, gpu=.01, cpu=.1, answer=None):
    """Utánzott videokártya: answer(x) a kimenete; az idők előre megadottak."""
    monkeypatch.setitem(gep._memo, "ort", (types.SimpleNamespace(__version__="0"), "DmlExecutionProvider"))
    monkeypatch.setitem(gep._memo, "names", ["Próbakártya"])
    monkeypatch.setattr(gep, "FILE", str(tmp_path / "gep.json"))
    calls = []

    def start(path, device, side):
        if device:
            raise RuntimeError("nincs második kártya")
        return lambda x: (calls.append(x.shape), (answer or (lambda q: q))(x))[1]
    monkeypatch.setattr(gep, "_open", start)
    plain = np.zeros((1, 3, gep.SIDE, gep.SIDE), np.float32)
    times = iter([(cpu, plain), (gpu, plain)])
    monkeypatch.setattr(gep, "_clock", lambda run, x, n=2: next(times))
    return calls


def test_a_gyorsabbat_valasztja_es_megjegyzi(monkeypatch, tmp_path):
    card(monkeypatch, tmp_path)
    assert gep.info()["aktiv"] == "cpu" and not gep.info()["mert"]  # mérés nélkül nem tippel
    assert gep.device(NET) == 0
    i = gep.info()
    assert i["aktiv"] == "gpu" and i["mert"] and i["nevek"] == ["Próbakártya"] and i["gpu"] == .01 and not i["hiba"]
    gep._memo.pop("data"), gep._memo.pop("stamp", None)
    assert gep.device() == 0  # a másik folyamat is ugyanezt olvassa ki a fájlból, újabb mérés nélkül


def test_lassu_kartyanal_a_processzor_marad_de_valaszthato(monkeypatch, tmp_path):
    card(monkeypatch, tmp_path, gpu=.2)
    assert gep.device(NET) is None
    gep.choose("gpu")
    assert gep.device() == 0 and gep.info()["mod"] == "gpu"
    gep.choose("cpu")
    assert gep.device() is None
    with pytest.raises(ValueError):
        gep.choose("barmi")


def test_a_kep_akkor_is_elkeszul_ha_a_kartya_hibazik(monkeypatch, tmp_path):
    st = np.random.default_rng(1).uniform(.1, .3, (300, 420, 3)).astype(np.float32)
    want = halo._compute("zaj", st)
    for bad in (lambda x: (_ for _ in ()).throw(RuntimeError("elfogyott a videomemória")), lambda x: x * np.nan):
        card(monkeypatch, tmp_path, answer=bad)
        monkeypatch.setattr(gep, "_failed", [])
        gep._sessions.clear()
        (tmp_path / "gep.json").write_text('{"gep": "%s", "cpu": 0.1, "gpu": 0.01, "kartya": 0}' % gep._ident())
        assert np.array_equal(halo._compute("zaj", st), want)
        assert gep.info()["aktiv"] == "cpu" and gep.info()["hiba"]


def test_a_kartya_mindig_teljes_csempet_kap(monkeypatch, tmp_path):
    calls = card(monkeypatch, tmp_path)
    st = np.random.default_rng(2).uniform(.1, .3, (300, 700, 3)).astype(np.float32)
    out = halo._compute("zaj", st)
    assert set(calls) == {(1, 3, halo.TILE + 2 * halo.EDGE, halo.TILE + 2 * halo.EDGE)} and len(calls) == 2
    assert np.abs(out - st).max() < 1e-6  # az utánzott háló nem változtat: a csempék a helyükre kerültek


def test_onnx_runtime_nelkul_minden_a_processzoron_megy():
    i = gep.info()
    assert not i["van"] and i["aktiv"] == "cpu" and i["mod"] == "auto" and gep.run("zaj", NET, NET, 576, np.zeros((1, 3, 576, 576), np.float32)) is None


def test_ha_nem_menthet_akkor_is_mukodik(monkeypatch, tmp_path):
    card(monkeypatch, tmp_path)
    (tmp_path / "foglalt").write_text("")
    monkeypatch.setattr(gep, "FILE", str(tmp_path / "foglalt" / "gep.json"))  # mappa helyén fájl: ide nem írhat
    assert gep.device(NET) == 0 and gep.info()["aktiv"] == "gpu"
    monkeypatch.setattr(gep, "FILE", str(tmp_path / "uj" / "mappa" / "gep.json"))  # friss telepítés: a mappa még nincs meg
    gep._memo.pop("csak_itt")
    gep.choose("cpu")
    assert os.path.isfile(gep.FILE) and gep.device() is None
