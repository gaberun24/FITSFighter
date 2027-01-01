import pytest

from fitsfighter import gep


@pytest.fixture(autouse=True)
def csak_processzor(monkeypatch):
    """A tesztek minden gépen ugyanazt az utat járják: videokártya nélkül. A kártyás utat a test_gep.py utánzott futtatóval nézi."""
    monkeypatch.setattr(gep, "_memo", {"ort": (None, None)})
    monkeypatch.setattr(gep, "_sessions", {})
    monkeypatch.setattr(gep, "_failed", [])
    monkeypatch.setattr(gep, "FILE", None)
