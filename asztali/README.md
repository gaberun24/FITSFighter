# Asztali program

Electron-ablak, mellette a becsomagolt Python-motor. Ugyanaz a kód fut benne, mint a szerveren. A motor csak a 127.0.0.1 címen figyel.

## Építés (Macen, mindhárom rendszerre)

1. `npm install` ebben a mappában.
2. Az önálló Python letöltése a `~/Library/Caches/fitsfighter-epites/python` mappába: [python-build-standalone 20261215](https://github.com/astral-sh/python-build-standalone/releases/tag/20261215), 3.13.18, `install_only_stripped`, `<rendszer>.tar.gz` néven. Az ellenőrzőösszeg a kiadás `SHA256SUMS` fájljában van.
3. `python motor.py mac` (vagy `win`, `linux`): összerakja a motort a `motor` mappába. A csomagok verziói a `motor.txt`-ben vannak.
4. `npm run mac` (vagy `win`, `linux`): a telepítő a `kesz` mappába kerül.

## Próba

`FITSFighter --onproba eredmeny.json`: ablak nélkül elindul, betölti a felületet, képet ment róla, leírja az eredményt, és kilép.

Munkakönyvtár: a `FITSFIGHTER_PROBA_AT=mappa` környezeti változóval az önpróba végén átviszi a munkakönyvtárat oda, és leírja, mi maradt itt.

Kilépés: `ESET=munka npx electron proba-kilepes.js` (vagy `ures`, `fut`). El nem mentett munkánál és futó feldolgozásnál a program rákérdez, mielőtt bezárul; az Electron magától csak némán megtagadná.

Teljes kör: `--onproba-kepek mappa` hozzáadásával új projektet hoz létre a mappa képeiből, feldolgozza, és megmutatja.

## Amit az első próba megmutatott (2026. december 31.)

| | Telepítő | Motor indulása | Ablak | Tesztek a becsomagolt motorral |
|---|---|---|---|---|
| Mac (M-sorozat) | 219 MB | 4 s | működik | a fejlesztői Pythonnal futottak |
| Windows x64 | 217 MB | 5,6 s (leterhelt gépen 35-48 s) | működik | 119 zöld |
| Linux x64 | 283 MB | nem mértük | **nincs kipróbálva** | 115 zöld |

- **Mac:** az OpenCV legalább macOS 15-öt kér. Intel Macre még nincs csomag.
- **Windows:** megnyitott fájlt nem enged kicserélni vagy törölni. Minden csere a `fajlok.py`-n megy át, amely ilyenkor újrapróbálja. Az OpenCV videós DLL-je kell az összeadás videójához.
- **Fényképezőgépek nyers képei:** a `rawpy` (LibRaw) mindhárom csomagban benne van, a licencei a csomag `licenses` mappájában. Négy nikonos NEF-ből a teljes kör a kész programmal: Mac 21 s, Windows 25 s.
- **Kapu:** a Windows adhat olyan kaput, amit a Chromium tilt (`ERR_UNSAFE_PORT`, például 4045), ilyenkor az ablak nem tölt be. A `kapu.js` ezért 20000 fölül választ.
- **Leállás:** a motor akkor is kilép, ha az ablak összeomlik (`fitsfighter/asztali.py`).
- **Csillagkatalógus:** a `motor.py` az `adat/tycho2.npy` fájlt (40,6 MB, a git nem tárolja) a licencével együtt a csomag `katalogus` mappájába teszi. A licenc: `licencek/tycho2.txt`; a szerző 2015-ben a BSD feltételeihez járult hozzá.
- **Próba égi hellyel:** `--onproba-kepek mappa --onproba-fokusz 530`. Négy M 42 NEF: Macen és Windowson is ugyanaz a hely, 538 mm mért fókusz.
- **Önpróba törléssel:** a teljes kör végén a program törli a próbaprojektet, és megnézi, hogy a fájljai tényleg eltűntek-e (`torles` az eredményben).
- **Memória:** a feldolgozó a gép memóriájának a felét kapja (`asztali.py`). Egy 45 megapixeles Z7 NEF Windowson, 32 GB mellett 65 s.
- **Internet:** csak az égboltkép részletéhez kell (CDS, hips2fits), ehhez a kép égi koordinátáját küldi el. A Beállítások lap kiírja.
- **Kipróbálatlan:** maga a telepítés, a Windows és a Mac figyelmeztetése aláírás nélküli programnál.

## Ikon

A logó egy srégen kettévágott M 51: bal fent a nyers, jobb lent a kidolgozott kép. Az SVG-t az `eszkozok/logo.py` rajzolja, a képfájlokat (`icon.png`, `icon.ico`, `icon.icns`) az `eszkozok/logo.js` készíti belőle. 48 képpont alatt egyszerűbb, vastagabb karú rajz van bennük.
