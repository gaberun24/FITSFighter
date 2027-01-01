"""A tervező égi számításai az astropy-hoz mérve (node kell hozzá)."""
import json
import os
import shutil
import subprocess

import numpy as np
import pytest

FILE = os.path.join(os.path.dirname(__file__), "..", "fitsfighter", "web", "egbolt.js")
pytestmark = pytest.mark.skipif(not shutil.which("node"), reason="node nélkül nem fut")


def js(code):
    r = subprocess.run(["node", "-e", f"const E=require({json.dumps(os.path.abspath(FILE))});const out=(()=>{{{code}}})();console.log(JSON.stringify(out))"],
                       capture_output=True, text=True, env={**os.environ, "TZ": "Europe/Budapest"})
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout)


def test_nap_es_hold_az_astropyhoz_kepest():
    ap = pytest.importorskip("astropy.coordinates")
    from astropy import units as u
    from astropy.time import Time
    from astropy.utils import iers
    iers.conf.auto_download = False  # hálózat nélkül is fusson
    iers.conf.iers_degraded_accuracy = "warn"
    times = [1767225600 + 86400 * 13.37 * k for k in range(40)]
    got = js(f"return {times}.map(t=>{{const d=new Date(t*1000),s=E.sun(d),m=E.moon(d);return[s.ra,s.dec,m.ra,m.dec,m.arany,E.alt(m,d,47,17),E.alt(s,d,47,17)]}})")
    t = Time(times, format="unix")
    place = ap.EarthLocation(lat=47 * u.deg, lon=17 * u.deg)
    sun, moon = ap.get_sun(t), ap.get_body("moon", t)
    pos = np.array(got)
    of = lambda c, a, b: ap.SkyCoord(pos[:, a] * u.deg, pos[:, b] * u.deg, frame=ap.PrecessedGeocentric(equinox=t, obstime=t)).separation(
        c.transform_to(ap.PrecessedGeocentric(equinox=t, obstime=t))).deg
    assert of(sun, 0, 1).max() < .05 and of(moon, 2, 3).max() < .5
    el = sun.separation(moon).rad
    assert np.abs(pos[:, 4] - (1 - np.cos(el)) / 2).max() < .01
    alt = lambda c: c.transform_to(ap.AltAz(obstime=t, location=place)).alt.deg
    assert np.abs(pos[:, 6] - alt(sun)).max() < .1 and np.abs(pos[:, 5] - alt(moon)).max() < 1.5  # a Hold parallaxisa nélkül


def test_holdfeny_es_ertek():
    r = js("""const N=E.night(new Date(2026,11,24),47,17),M=E.night(new Date(2027,0,7),47,17),o={ra:83.8,dec:-5.4};
      const a=E.track(o,N,47,17,false),b=E.track(o,M,47,17,false),c=E.track(o,N,47,17,true);
      return{teli:N[60].hold.arany,uj:M[60].hold.arany,a:a.orak,b:b.orak,c:c.orak,ablak:b.ablak,mag:b.mag,glow:[E.glow(60,50,90,0),E.glow(60,50,20,0),E.glow(60,50,90,90),E.glow(60,-5,90,0)]}""")
    assert r["teli"] > .97 and r["uj"] < .05
    assert r["a"] < .35 * r["b"] and r["a"] < r["c"] < r["b"]  # telihold közel az Orionhoz; keskenysávval kevésbé árt
    assert 35 < r["mag"] < 39 and 19 * 60 < r["ablak"][0] < r["ablak"][1] < 27 * 60
    near = r["glow"]
    assert near[1] > near[0] > near[2] > near[3] == 0


PLAN = """const N=E.night(new Date(2026,11,31),47,17),O={m35:[92.25,24.35],m42:[83.8,-5.4],m51:[202.47,47.2],m101:[210.8,54.35],n2903:[143.04,21.5]};
const go=van=>{const K=Object.keys(van),T=K.map(k=>{const o={ra:O[k][0],dec:O[k][1]};return{...E.track(o,N,47,17,false),van:Math.abs(van[k]),fontos:van[k]<0?.1:1,norma:E.norm(o,47)}});
return E.plan(T,N).map(q=>({k:K[q.j],a:q.a,b:q.b,w:T[q.j].P.filter((p,i)=>N[i].m>=q.a&&N[i].m<q.b).every(p=>p.w>0)}))};"""


def test_menetrend():
    r = js(PLAN + "const t=Date.now(),a=go({m35:.9,m42:.7,m51:2.4,m101:6.7,n2903:1.3});return{a,ms:Date.now()-t,sok:go({m35:30,m42:.7}),kesz:go({m35:-20,m42:.7}),semmi:go({}),sotet:N.filter(n=>n.sotet>0).map(n=>n.m)}")
    a = r["a"]
    assert all(x["b"] <= y["a"] for x, y in zip(a, a[1:])) and all(x["w"] for x in a) and 2 <= len(a) <= 6
    assert a[0]["a"] >= r["sotet"][0] and a[-1]["b"] <= r["sotet"][-1] + 30
    m42 = [x for x in a if x["k"] == "m42"]  # sosem jár 38 foknál magasabban, de most delel jókor: ilyenkor kell fotózni
    assert len(m42) == 1 and m42[0]["a"] <= 22.6 * 60 <= m42[0]["b"] and m42[0]["b"] - m42[0]["a"] >= 60
    long = lambda p, k: sum(x["b"] - x["a"] for x in p if x["k"] == k)
    assert long(r["sok"], "m42") >= long(a, "m42") and long(r["kesz"], "m42") >= long(a, "m42")  # amiből már sok van, az kevesebbet kap
    assert r["semmi"] == [] and r["ms"] < 1500


def test_a_hold_mellett_nem_ajanl():
    r = js("""const N=E.night(new Date(2027,0,20),47,17),o={ra:94.5,dec:22.5},far={ra:210.8,dec:54.3},k=N.findIndex(q=>q.m===22*60),h=N[k];
      return{rho:E.sep(o,h.hold),w:E.worth(o,h,47,17,true).w,f:E.worth(far,N[N.length-21],47,17,true).w}""")
    assert r["rho"] < 15 and r["w"] < .1 < r["f"]


def test_irany_az_astropyhoz_kepest():
    ap = pytest.importorskip("astropy.coordinates")
    from astropy import units as u
    from astropy.time import Time
    from astropy.utils import iers
    iers.conf.auto_download = False
    iers.conf.iers_degraded_accuracy = "warn"
    spots, times = [(83.8, -5.4), (202.5, 47.2), (270.9, -24.4), (10.7, 41.3), (250.4, 36.5)], [1767225600 + 3600 * 7.7 * k for k in range(12)]
    got = np.array(js(f"return {json.dumps(spots)}.map(([ra,dec])=>{times}.map(t=>{{const d=new Date(t*1000);return[E.az({{ra,dec}},d,47,17),E.alt({{ra,dec}},d,47,17)]}}))"))
    t = Time(times, format="unix")
    frame = ap.AltAz(obstime=t, location=ap.EarthLocation(lat=47 * u.deg, lon=17 * u.deg))
    for (ra, dec), row in zip(spots, got):
        c = ap.SkyCoord(ra * u.deg, dec * u.deg).transform_to(frame)
        off = (row[:, 0] - c.az.deg + 180) % 360 - 180
        assert np.abs(off * np.cos(c.alt.rad)).max() < .5 and np.abs(row[:, 1] - c.alt.deg).max() < .5  # a precesszió 26 éve kb. 0,35 fok


def test_horizont_olvasasa_es_magassaga():
    """Több program fájlja, körbeérő irányok, a pontok között egyenes vonal."""
    r = js(r"""const f=T=>E.readHorizon(T),h=E.horizon([[90,10],[180,20],[270,0]]);
      return{a:f("359 18.3\n360 17.6\n1 14.6\n"),b:f("# saját\nAzimuth;Altitude\n0;12,5\n90;3,4\r\n180;5\n"),c:f("az,alt\n0,10\n90,20\n180,30"),d:f("semmi\n1 2"),e:f("0\t5\n90\t6\n400 9\n180\t7"),
      h:[90,135,180,225,270,0,360,-90].map(h),ures:E.horizon(null),keves:E.horizon([[1,2]])}""")
    assert r["a"] == [[359, 18.3], [360, 17.6], [1, 14.6]] and r["b"] == [[0, 12.5], [90, 3.4], [180, 5]] and r["c"] == [[0, 10], [90, 20], [180, 30]]
    assert r["d"] is None and r["e"] == [[0, 5], [90, 6], [180, 7]]
    assert r["h"] == [10, 15, 20, 10, 0, 5, 5, 0] and r["ures"] is None and r["keves"] is None


def test_horizont_a_tervezoben():
    """Ami fal mögött van, azt nem ajánlja; szabad horizonttal lejjebb is enged, a magasan járókon nem változtat."""
    r = js("""const flat=E.horizon([[0,5],[120,5],[240,5]]),wall=E.horizon([[0,5],[89,5],[90,60],[270,60],[271,5]]),east=E.horizon([[0,5],[89,5],[90,80],[179,80],[180,5]]);
      const t=(o,day,hz)=>{const N=E.night(day,47,17),r=E.track(o,N,47,17,true,hz);return{orak:r.orak,csucs:r.csucs,tak:r.P.filter((p,i)=>p.tak&&N[i].sotet>0).length,min:Math.min(...r.P.filter(p=>p.w>0).map(p=>p.a),99),ok:r.P.every(p=>!(p.tak&&p.w>0))}};
      const m8={ra:270.9,dec:-24.4},m42={ra:83.8,dec:-5.4},tel=new Date(2026,11,31),nyar=new Date(2027,6,5);
      const N=E.night(tel,47,17),k=N.findIndex(q=>q.m===20*60);
      return{m8:t(m8,nyar,null),m8h:t(m8,nyar,flat),m42:t(m42,tel,null),m42h:t(m42,tel,flat),fal:t(m42,tel,wall),kelet:t(m42,tel,east),free:[E.free(m42,N[k].d,47,17,null),E.free(m42,N[k].d,47,17,east),E.free(m42,N[k+24].d,47,17,east)]}""")
    assert r["m8"]["orak"] == 0 and r["m8h"]["orak"] > .3 and r["m8h"]["min"] >= 15  # a Lagúna-köd nálunk 19 fokig emelkedik
    assert r["m42"]["min"] >= 30 > r["m42h"]["min"] >= 15 and r["m42h"]["csucs"] == r["m42"]["csucs"]
    assert r["fal"]["orak"] == 0 and r["fal"]["tak"] > 20
    assert 0 < r["kelet"]["orak"] < .75 * r["m42h"]["orak"] and r["kelet"]["ok"]
    assert r["free"][1:] == [False, True]


def test_celpontlista():
    from fitsfighter import objektumok as o
    t = {q["nev"]: q for q in o.targets(o.ALIAS)}
    assert {n for n, *_ in o.LIST} == set(t) | set(o.KISEROK) and not set(t) & set(o.KISEROK)
    assert t["M 42"]["szuro"] == "LP" and t["M 78"]["szuro"] == t["M 101"]["szuro"] == "IRCUT" and t["NGC 2237"]["alias"] == "Rozetta-köd"
    assert {q["fajta"] for q in t.values()} == {"köd", "galaxis", "gömbhalmaz", "nyílthalmaz"}


def test_csillagbolcsok_a_galaxisukban():
    """Minden csillagbölcső a saját galaxisa korongján belül van (elírt koordináta ellen)."""
    from fitsfighter import objektumok as o
    home = {n: (ra, dec, size) for n, ra, dec, size in o.LIST}
    home["NGC 2403"] = (114.214, 65.603, 22)
    for name, ra, dec, _ in o.REGIOK:
        far = min(np.hypot((ra - a) * np.cos(np.radians(d)), dec - d) * 60 / (s / 2) for a, d, s in home.values())
        assert far < 1, name
    assert len({r[0] for r in o.REGIOK}) == len(o.REGIOK) and not {r[0] for r in o.REGIOK} & set(home)
