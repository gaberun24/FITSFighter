# A saját hálók tanítása

Három kis háló van a szerkesztőben: a zajszűrő (`zaj`), az élesítő-nagyító (`nagyit`) és a csillagleszedő (`csillag`). **Mindhárom csak figyelmeztetéssel:** kitalálhatnak olyan részletet, ami nincs az égen.

## Hogyan tanultak?

- **Zajszűrő:** a bemenet néhány adag részstackje, a minta ugyanannak a célpontnak az összes többi adagja. A kettő zaja független, a kép közös, ezért a háló csak a zajt tanulja meg kivenni. Hogy a ködök színét ne nézze zajnak, a párokra valódi, színes ködrészletek és véletlen színezés is kerül.
- **Élesítő:** a mély képek felére kicsinyítve a „jó” minták. Ezeket a program a Seestaréhoz hasonló csillagalakkal elmossa, és a részstackek különbségéből vett valódi zajjal rontja el.
- **Próba:** az M 101 egyik tanításban sem szerepel, a mérések azon készülnek.

## Mérések

A bemenet az M 101 egyetlen adagja (egy adag legfeljebb 100 kép), a mérce a többi adagból készült, független mély kép.

**Zajszűrő** (a szűrés nélküli kép hibája = 1, a kisebb a jobb):

| | Hagyományos | Háló |
|---|---|---|
| finom hiba a galaxison | 0,180 | **0,130** |
| szerkezet hibája a galaxison | 0,735 | **0,489** |
| szerkezet hibája a háttéren | 0,334 | **0,150** |
| megtartott részlet (1 = mind) | 0,93 | **0,97** |
| az M 42 színének megmaradása (1 = mind) | **1,00** | 0,97 |

Az első változat az M 42-ből foltokban elvitte a vöröset, mert nem látott színes ködöt. A mostani ezt javítja. **Korlát:** a színes ködrészletek közt az M 42 is szerepelt, ezért a színek megmaradása ezen a ködön nem független próba. Másik színes köd még nincs a képek között. Az első új ködnél érdemes a kapcsolót ki-be állítva összevetni a színeket.

**Élesítő** a teljes szerkesztőláncban (`meres_lanc.py`). Az egyezés azt mutatja, a kapott részlet mennyire jár együtt a független mély képpel (1 = minden részlet valódi):

| 1 adag, mindkettőn a zajszűrő háló fut | Hagyományos élesítés | Élesítő háló |
|---|---|---|
| egyezés a második legfinomabb rétegben | **0,50** | 0,48 |
| egyezés a harmadik rétegben | 0,81 | 0,81 |
| háttér foltossága (kisebb a jobb) | **2,2** | 3,3 |

A mesterséges mintákon (`meres_eles.py`) az élesítő háló 94%-kal csökkentette a hibát. **Ez a szám félrevezető:** a hiba nagy része zaj, és a háló azt szedte le, nem részletet hozott vissza. Kérésre mégis bekerült a szerkesztőbe, mert szemre élesebb képet ad; a mérések szerint viszont nem több benne a valódi részlet.

**Az élesítő javítása:** az M 42 fényes ködében a háló a legfinomabb rajzolat (1–2 pixel) erejét 0,50-re csökkentette, és elszínezte a sötét részeket. A szerkesztő ezért csak azokat a rétegeket veszi át tőle, amelyek erősebbek lettek, és csak a fényességet. Így teljes erőnél 1,05 / 1,22 / 1,49-szeres a rajzolat az 1–2, 2–4 és 4–8 pixeles méretekben, a színeltérés 0,2 szint.

**Csillagleszedő, első változat** (2027. január 1. óta lecserélve, lásd lentebb; `uj_adat.py csillag`): egy kép csillagtalan rétegére egy másik kép valódi csillagai kerülnek, a minta a csillagtalan réteg. A mérés (`meres_csillag.py`) az M 101 üres helyeire tett csillagokkal készül, ott az eredeti kép a mérce. A hiba a csillag fényéhez képest, három csillagadó képpel (M 51 / M 81 / NGC 2903):

| | Hagyományos | Háló egyedül | Szerkesztőben: együtt |
|---|---|---|---|
| fényes csillag a háttéren | 0,050 / 0,052 / 0,050 | 0,042 / 0,047 / 0,035 | **0,041 / 0,045 / 0,034** |
| halvány csillag a háttéren | 0,313 / 0,484 / 0,423 | 0,454 / 0,443 / 0,410 | 0,327 / 0,469 / 0,414 |
| fényes csillag a galaxison | 0,117 / **0,069** / 0,160 | 0,080 / 0,088 / 0,156 | 0,099 / 0,087 / 0,156 |
| belenyúlás a galaxisba csillag nélküli helyen (ezrelék) | 3,0 / 3,2 / 4,0 | 9,9 / 10,0 / 9,9 | **2,4 / 2,8 / 4,1** |

A háló egyedül a galaxis valódi világos csomóit is elvitte, ezért csak a hagyományos módszer által kijelölt helyeken dolgozik. **Korlát:** egyetlen ismeretlen képen mértük, és a csillagadó képek csillagait a háló tanuláskor már látta. Az 1,5e-3-as tanulási sebességnél a háló elhalt, 5e-4 kell hozzá (`LR=5e-4`).

**Első nagyító, saját képekből** (`uj_adat.py nagyit`, `meres_nagyit.py`): nem került be.** A bemenet a mély kép felére kicsinyítve, a mérce az eredeti. Egyezés a legfinomabb rétegben a kihagyott M 101-en (1 = minden részlet valódi):

| | Köbös nagyítás | Háló |
|---|---|---|
| csillagok | 0,58 | **0,92** |
| galaxis, zaj nélkül | 0,40 | 0,43 |
| galaxis, zajjal | 0,29 | 0,31 |
| háttér, zajjal | 0,20 | 0,20 |

A csillagok kerek alakját megtanulta, a galaxisban viszont nem hoz vissza valódi részletet. Teljes felbontású képen csak a csillagokat teszi 8–14%-kal kisebbé.

## Újratanítás

Külön környezet kell hozzá: `pip install torch onnx onnxscript numpy opencv-python-headless`.

```bash
python adat.py részstackek párok
python tanit.py párok zaj.pt 45 m-101 jelenetek
python meres.py részstackek/m-101-ircut zaj
```

Az élesítőhöz `eles_adat.py`, `tanit.py` és `meres_lanc.py`. A `meres_eles.py` csak a tanulás ellenőrzésére jó. A kész `.onnx` a `fitsfighter/modellek` mappába kerül. Csak akkor cseréld le a modellt, ha a mérés jobbat mutat, és a színhűség sem romlik.

## Élesítő-nagyító, égboltfelmérések képein tanítva

2026. december 31. Ez váltotta le a régi élesítő hálót (`eles`), amely csak saját képeken tanult.

- **Tanítóanyag:** 196 kivágás. Galaxisok az SDSS vörös képeiből, ködök az IPHAS hidrogén-alfa képeiből (`eg_letolt.py`). Az éles kép a minta, a bemenet ugyanez a Seestar csillagméretére, rácsára és zajára lerontva.
- **Csak a fényességet látja,** színt nem találhat ki. Kb. 6,5 pixeles csillagokhoz szokott, a kisebbeket nagyítva kapja.
- **Futtatás:** `tanit_nagyit.py eg nagyit.pt 16`, majd `exportal.py`. RTX 4070-en 16 perc.
- **Mérés** (`meres_eg.py`): a saját galaxisaink az SDSS ugyanazon részével összevetve. Ezek a képek nem szerepeltek a tanításban.

Egyezés a valódi képpel a legfinomabb rajzolatban (1 = tökéletes):

| | Sima nagyítás | Hagyományos élesítés | Háló, 16 perc | Háló, 60 perc |
|---|---|---|---|---|
| M 101 | 0,21 | 0,34 | **0,63** | 0,62 |
| M 51 | 0,19 | 0,25 | **0,58** | 0,44 |
| M 81 | 0,26 | 0,32 | **0,57** | 0,53 |
| NGC 2903 | 0,16 | 0,20 | **0,44** | 0,35 |

**A hosszabb tanítás rosszabb lett,** pedig a mesterséges próbaképeken tovább javult (0,982-ről 0,983-ra). Valószínűleg túl jól megtanulta a mesterséges rontást, ami nem pontosan olyan, mint a valódi. Ezért a 16 perces változat van beépítve. A két állapot közül ezen a négy galaxison választottunk, tehát a táblázat a hálónak kicsit kedvez.

**Korlátok:** a teljes hiba az M 81-en és az NGC 2903-on alig változott, ott főleg a fényességkülönbség adja. Ködön nincs független mérés.

**Üres háttér:** a háló itt halvány foltokat hagyott, ezért ahol nincs jel, ott a zajszűrt eredeti kép marad. A halvány csomók élesítése megmarad (`mottle` a `szerkeszto.py`-ban).

Források: SDSS (sdss.org), IPHAS DR2 (iphas.org).

## Csillagleszedő, felmérések csillagtalan képein tanítva

2027. január 1. Ez váltotta le az első változatot, ami csak saját képeken tanult, és a fényes csillagok helyén gyűrűt hagyott.

- **Tanítóanyag:** 245 színes háttér, 152 galaxis (SDSS i, r, g) és 93 köd (IPHAS hidrogén-alfa, r, i), `eg_szines.py` és `csillag_adat.py`. A csillagokat a program saját módszere szedi le róluk, a maradékot a hiba nem számolja.
- **Mesterséges csillagok menet közben** (`tanit_csillag.py`): 6-1100 darab, 1,7-5,2 képpontos, elnyúlt, kómás, bemozdult, kiégett, tüskés és udvaros is. A csillagos bemeneten és a csillagtalan mintán ugyanaz a zaj van.
- **Háló:** `Deep`, 1,69 millió paraméter, négyszer feleződik. RTX 4070-en 45 perc: `tanit_csillag.py hatter csillag.pt 45`, majd `exportal.py csillag.pt csillag.onnx mely`.
- **Zsákutca:** az egész képet elárasztó mesterséges csillagudvarral a háló 4 perc után is alig tanult. Ami a háttértől nem különböztethető meg, azt nem lehet levenni: az udvar most véges.

**Mérés** (`meres_csillag.py`): hat saját kép üres helyeire egy másik saját kép valódi csillagai kerülnek. Ezeket a képeket és csillagokat a háló nem látta. Mennyi marad a csillag fényéből (kisebb a jobb), és mennyire nyúl bele máshol (ezrelék):

| | Hagyományos | Első háló | Új háló, szabadon | Új háló a szerkesztőben | ugyanez, külön csillagréteggel |
|---|---|---|---|---|---|
| halvány csillag a háttéren | 0,283 | 0,396 | 0,200 | 0,368 | 0,224 |
| fényes csillag a háttéren | 0,071 | 0,075 | 0,050 | 0,068 | 0,066 |
| halvány csillag galaxison, ködön | 0,371 | 0,468 | 0,241 | 0,438 | 0,379 |
| fényes csillag galaxison, ködön | 0,135 | 0,115 | 0,077 | 0,092 | 0,098 |
| belenyúlás, háttér | 5,9 | 2,9 | 5,5 | 3,8 | 5,4 |
| belenyúlás, galaxis és köd | 13,4 | 6,2 | 12,6 | 8,2 | 10,8 |

Külön csillagréteg nélkül a halvány csillagok a képen maradnak: a régi csillagkicsinyítés eltüntetné őket.
A belenyúlásba a képek saját fényes csillagainak udvara is beleszámít, amit az új háló helyesen levesz. Az utolsó oszlop hibájában benne van a visszatett szemcse is.

**Csillagbölcsők** (az M 51 és az M 101 15 katalógusos régiója): a fényükből megmaradó rész középértéke hagyományosan 0,68, az első hálóval 1,00, az új hálóval szabadon 0,60, a szerkesztőben mindkét módban 1,00. **Ezért nem dolgozhat szabadon.** A levett fény alakja dönt (`starlike` a `csillagfeny.py`-ban): a valódi csillagoké a mért csillagméret 0,76-1,0-szerese, a csillagbölcsőké szinte mindig több.

**Hogyan dönt a szerkesztő** (`starless` a `szerkeszto.py`-ban): minden csillagkorongnál vagy a háló képe, vagy a hagyományos kitöltés kerül be, keverve a korong széle látszana. Kitöltés marad, ha a levett fény nem csillag alakú, vagy ha a háló a fény nagy részét ott hagyta: a tanításnál jóval nagyobb csillagot (M 42, ióta Orionis, 13 csillagméretnyi korong) ködnek nézi. A galaxismagot a fénye lassú fogyásáról ismeri fel. A nagyon fényes csillagok udvarában a háló a korongon kívül is dolgozhat.

**Korlátok:** a legfényesebb, csillagszerű régiókat (NGC 5455, NGC 5461, NGC 5471) minden módszer csillagnak nézi; megpróbáltuk a kerekségük alapján megtartani őket, de ugyanaz a szabály sok valódi csillagot is a képen hagyott. A beépítés határait ugyanezen a hat képen és 15 régión állítottuk be, tehát a táblázat az utolsó oszlopnak kicsit kedvez.

## Élesítő csillagtalan képekhez (`eles`)

2027. január 1. A szerkesztőben az élesítés mindig a csillagtalan rétegen fut, ezért a háló is ilyeneken tanult: a csillagleszedőhöz készült 245 háttéren. A csillagos képekhez (nagyítás külön csillagréteg nélkül) a régi `nagyit` maradt.

- **Az eredeti rácson dolgozik,** nem kétszeresen: negyedannyi képpont. A kép a mért csillagmérettel kb. 3,25 képpontos csillagra átméretezve megy bele, mert csillag nélkül a háló nem látja, mennyire életlen. A drizzle-s kép felezve.
- **Összefüggő zaj a tanításban:** az első változat csak képpontonként független zajt látott, és az NGC 2903 zajából férgecskéket rajzolt. A kamera színszűrőinek kitöltése és az illesztés elkeni a zajt, ezt a tanításnak is utánoznia kell.
- **Futtatás:** `MOD=eredeti python tanit_nagyit.py hatter eles.pt 20`, majd `exportal.py eles.pt eles.onnx`.

**Mérés:** ugyanaz a négy galaxis az SDSS képével szemben (`meres_eg.py` `scene(..., more)`), minden háló úgy futtatva, ahogy a szerkesztőben. Egyezés a három legfinomabb rétegben (1 = tökéletes):

| | 1. | 2. | 3. | teljes hiba | háttér foltossága | idő (4070) |
|---|---|---|---|---|---|---|
| élesítés nélkül | 0,178 | 0,506 | 0,838 | 33,6 | 16,8 | |
| régi háló a szerkesztőben | 0,480 | 0,686 | 0,875 | 31,8 | 5,5 | 0,5 mp |
| régi háló, kétszeres képen | 0,506 | 0,716 | 0,892 | 31,6 | 3,7 | 0,4 mp |
| régi háló csillagtalanul újratanítva | 0,520 | 0,702 | 0,877 | 31,7 | 3,8 | 0,4 mp |
| **új élesítő** | **0,538** | **0,731** | **0,901** | **30,8** | **2,3** | 0,1 mp |
| új élesítő, utána külön nagyító háló | 0,510 | 0,716 | 0,895 | 31,6 | 3,1 | |

**A külön nagyító háló (`MOD=nagyit`) nem került be:** a sima köbös nagyítás az élesítés után hűségesebb. A sorrend: élesítés az eredeti rácson, aztán nagyítás.

**Korlátok:** az új háló a legfinomabb rajzolatot a valódinál halványabban hozza vissza (0,60-szeres erő), vagyis inkább óvatos. A négy galaxison választottunk, tehát a táblázat kicsit neki kedvez. Ködön továbbra sincs független mérés.
