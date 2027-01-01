"""Településkereső: ékezet nélkül, más nyelven, a legnagyobb hely elöl."""
from fitsfighter import telepules as t


def test_kereses():
    first = lambda q: t.search(q)[0]["nev"]
    assert first("gyor") == "Győr" and first("GYŐR") == "Győr" and first("becs") == "Vienna" and first("munchen") == "Munich"
    r = t.search("Szeged, hu")
    assert r[0]["nev"] == "Szeged" and abs(r[0]["lat"] - 46.25) < .05 and abs(r[0]["lon"] - 20.15) < .05 and {q["orszag"] for q in r} == {"HU"}
    assert t.search("x") == [] and t.search("") == [] and t.search("qqqqqq") == [] and len(t.search("san")) == 8
