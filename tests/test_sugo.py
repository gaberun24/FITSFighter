"""A súgó és a bemutató szövege: minden nyelven ugyanaz a szerkezet, és csak létező gombra, képre, témára hivatkozik."""
import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from fitsfighter import web
from fitsfighter.config import Config

WEB = Path(web.__file__).parent / "web"
LANGS = ("hu", "en", "de", "fr", "es")
TEXT = {q: (WEB / "sugo" / f"{q}.md").read_text(encoding="utf-8") for q in LANGS}
JS = "".join(f.read_text(encoding="utf-8") for f in WEB.glob("*.js")) + (WEB / "index.html").read_text(encoding="utf-8")


def parts(text):
    """{jel+azonosító: a rész sorai}"""
    out, now = {}, None
    for line in text.splitlines():
        if m := re.match(r"^([@#]) ?(\w+) \| ", line):
            now = out.setdefault(m[1] + m[2], [line])
        elif now is not None:
            now.append(line)
    return out


def shape(lines):
    """A sorok fajtája sorrendben, és a gombok, képek neve."""
    kind = lambda s: "-" if s.startswith("- ") else "1" if re.match(r"\d+\. ", s) else "##" if s.startswith("## ") else "![" + s[2:s.index("]")] if s.startswith("![") else "p"
    return [kind(s) for s in lines[1:] if s.strip()], [sorted(re.findall(r"\[\[(.+?)\]\]", s)) for s in lines[1:] if s.strip()]


@pytest.mark.parametrize("lang", LANGS[1:])
def test_minden_nyelv_ugyanazt_mondja(lang):
    a, b = parts(TEXT["hu"]), parts(TEXT[lang])
    assert list(a) == list(b) and len(a) > 28
    for k in a:
        assert shape(a[k]) == shape(b[k]), k
        assert a[k][0].count("|") == b[k][0].count("|"), k
        assert a[k][0] != b[k][0] or k == "#x", k
    assert not re.search("[őűŐŰ]", re.sub(r"\[\[.+?\]\]", "", TEXT[lang]))  # magyar szöveg maradt benne


def test_a_hivatkozasok_leteznek():
    words = json.loads((WEB / "nyelv" / "en.json").read_text(encoding="utf-8"))
    for k in set(re.findall(r"\[\[(.+?)\]\]", TEXT["hu"])):
        assert k in words and (k in JS or k.rstrip(":") in JS), k  # van ilyen felirat a felületen, és le van fordítva
    pics = set(re.findall(r"!\[(\w+)\]", TEXT["hu"]))
    assert pics == {f.stem for f in (WEB / "sugo").glob("*.jpg")}
    topics = {k[1:] for k in parts(TEXT["hu"]) if k[0] == "#"}
    js = (WEB / "sugo.js").read_text(encoding="utf-8")
    used = re.findall(r"\w+:'(\w+)'", js[js.index("const LEPTEMA="):js.index("/* ahol a felhasználó")])
    assert set(used) | {"kepek", "kivitel", "beallitasok"} <= topics
    steps = {k[1:] for k in parts(TEXT["hu"]) if k[0] == "@"}
    assert steps == set(re.findall(r"\{id:'(\w+)'", js))


def test_a_program_kiszolgalja(tmp_path):
    c = TestClient(web.create(Config(raw=tmp_path, data=tmp_path / "s", db=tmp_path / "ff.db", cache=tmp_path / "k", host="", port=0, settle=0, window="", read_mbs=0, batch=10)))
    for q in LANGS:
        assert c.get(f"/sugo/{q}.md").text == TEXT[q]
    assert c.get("/sugo/zaj.jpg").headers["content-type"] == "image/jpeg"
    assert [c.get("/sugo/" + n).status_code for n in ("xx.md", "..%2fapp.js", "%2e%2e%2fconfig.py", "hu.json")] == [404] * 4


def test_az_oldal_is_ugyanigy_olvassa():
    """A sugo.js szövegolvasója minden lépést és témát megtalál, és nem hagy benne jelölést."""
    if not shutil.which("node"):
        pytest.skip("nincs node")
    js = (WEB / "sugo.js").read_text(encoding="utf-8")
    code = js[js.index("const sor="):js.index("let szoveg=")]
    run = ("const esc=s=>String(s).replace(/&/g,'&amp;').replace(/</g,'&lt;'),Nyelv={tr:s=>s};" + code +
           f"const q=olvas(require('fs').readFileSync('{WEB}/sugo/de.md','utf8'));console.log(JSON.stringify([Object.keys(q.B),q.T.map(t=>t.id),q.T.map(t=>t.html).join('')+Object.values(q.B).map(b=>b.sz).join('')]))")
    steps, topics, html = json.loads(subprocess.run(["node", "-e", run], check=True, capture_output=True, text=True).stdout)
    k = parts(TEXT["de"])
    assert ["@" + s for s in steps] + ["#" + t for t in topics] == list(k)
    assert not re.search(r"\[\[|\]\]|\*\*|!\[|^#|\n- ", html) and html.count("<ul>") == html.count("</ul>") > 10 and html.count("<figure>") == 9
