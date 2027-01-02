<p align="center"><img src="asztali/ikon/icon.png" width="128" alt="FITSFighter"></p>

# FITSFighter

**Magyar** · [English](#english)

Ingyenes, nyílt forráskódú program mélyég-fotókhoz: a nyers képektől a kész képig, egy helyen. Seestarhoz, csillagászati kamerához és fényképezőgéphez.

> **Próbaváltozat (0.1.1).** Működik, de még változik. Az eredeti képeidről mindig legyen másolatod.

![Balra egyetlen nyers kép, jobbra 15 kép összeadva](fitsfighter/web/sugo/stack.jpg)

*Balra egyetlen nyers kép, jobbra 15 kép összeadva. A képen a program rajzolt mintagalaxisa látható, nem valódi felvétel.*

## Mit tud?

- **Összeadás (stackelés):** csillagok alapján illeszt, súlyoz, a felhős és bemozdult képeket kihagyja. Új éjszakát később is hozzátehetsz, a régieket nem számolja újra.
- **Kidolgozás lépésenként:** háttér, zajszűrés, élesítés, csillagok, fények, színek, keverő, vágás. Mindegyik lépésnek saját kis képe és kapcsolója van.
- **Sablonok:** felismeri, mi van a képen, és ahhoz való kiindulást ad.
- **Saját neurális hálók:** zajszűrő, élesítő és csillagleszedő, processzoron és videokártyán is. Kapcsolhatók, mert kitalált részletet is rajzolhatnak.
- **Keverő:** hidrogén-, oxigén- és csillagréteg, réteg másik projektből vagy képfájlból.
- **Kivitel:** PNG, JPG, 16 bites TIFF, Photoshop-rétegek, feliratos kép, adatlap, FITS.
- **Kisbolygókereső:** a nyers képeken megkeresi, mi mozdult el a csillagok között, megmondja a nevét, és videót készít róla.
- **Fénygörbék:** a képen egy csillagra kattintva látod, hogyan változott a fénye az éjszaka alatt, és a program megjelöli a változócsillagokat.
- **Tervező, égbolt, statisztika:** mit érdemes ma este fotózni, és mennyi fényt gyűjtöttél eddig.
- Beépített bemutató és súgó, magyarul, angolul, németül, franciául és spanyolul.

A képeid és az észlelési helyed a gépeden maradnak. Internetet két dologra használ: a háttér kiegyenlítéséhez letölt egy részletet egy égboltfelmérésből, a kisbolygók nevét pedig egy nyilvános listából kérdezi le. Ehhez csak azt küldi el, hova néz a képed az égen, és kisbolygókeresésnél a felvétel időpontját.

## Telepítés

A telepítők a [Releases](../../releases) oldalon vannak.

| Rendszer | Mi kell hozzá |
|---|---|
| Windows | Windows 10 vagy 11, 64 bites |
| Mac | macOS 15 vagy újabb, M-sorozatú processzor |
| Linux | egyelőre csak forráskódból, lásd lentebb |

Legalább 8 GB memória kell, 16 ajánlott. A program nincs fizetős tanúsítvánnyal aláírva, ezért az első indításkor figyelmeztetést kapsz:

- **Windows:** „További információ”, majd „Futtatás mindenképpen”.
- **Mac:** az első, sikertelen indítás után Rendszerbeállítások, Adatvédelem és biztonság, „Megnyitás mindenképp”.

## Hibát találtál?

A programban a Beállítások alján a „Hiba jelentése” összeállít egy szöveget, amiben nincs benne az észlelési helyed, a mappáid neve és a távcsöved gyári száma. Ezt tedd be egy új [hibajegybe](../../issues).

## Futtatás forráskódból

Python 3.12 vagy 3.13 kell hozzá.

```bash
python -m venv .venv
.venv/bin/pip install -r requirements.txt
mkdir -p munka kepek
export FF_HOME=munka FF_RAW=kepek FF_WINDOW=
.venv/bin/python -m fitsfighter.worker &
.venv/bin/python -m fitsfighter.web
```

A `munka` mappába kerül az adatbázis és minden eredmény, a `kepek` mappából olvassa a nyers képeket. A felület ezután a böngészőben, a `http://localhost:8000` címen nyílik meg. Az égi hely felismeréséhez kell a csillagkatalógus is: töltsd le a `tycho2.npy` fájlt a [Releases](../../releases) oldalról a `munka` mappába.

- Az asztali csomag építése: [asztali/README.md](asztali/README.md)
- A neurális hálók tanítása és mérései: [tanitas/README.md](tanitas/README.md)
- Tesztek: `.venv/bin/pip install pytest pytest-xdist httpx astropy`, majd `.venv/bin/python -m pytest -q tests -n 3`

A kód megjegyzései és a fájlnevek magyarul vannak.

## Licenc

Copyright (C) 2026–2027 Hájas Gábor

[GNU GPL 3](LICENSE) vagy (választásod szerint) bármely későbbi változat. Semmilyen garancia nem jár hozzá. [Kiegészítések](fitsfighter/licencek/jogok.txt), [mások munkája a programban](fitsfighter/licencek/masok.txt). A képeid a tieid, rájuk a licenc nem vonatkozik.

---

<a id="english"></a>

# FITSFighter in English

Free, open source software for deep-sky photos: from raw frames to the finished image, in one place. For the Seestar, astronomy cameras and ordinary cameras.

> **Trial version (0.1.1).** It works, but it is still changing. Always keep a copy of your original images.

## What can it do?

- **Stacking:** aligns by the stars, weights the frames and leaves out cloudy or trailed ones. You can add another night later without recalculating the earlier ones.
- **Step-by-step processing:** background, noise reduction, sharpening, stars, tones, colors, mixer, crop. Each step has its own thumbnail and switch.
- **Templates:** it recognizes what is in the image and offers a matching starting point.
- **Its own neural networks:** noise reduction, sharpening and star removal, on the processor or the graphics card. They are optional, because they can also draw detail that is not there.
- **Mixer:** hydrogen, oxygen and star layers, and layers from another project or an image file.
- **Export:** PNG, JPG, 16-bit TIFF, Photoshop layers, annotated image, processing report, FITS.
- **Asteroid finder:** searches the raw images for anything that moved among the stars, tells you its name, and makes a video of it.
- **Light curves:** click a star in the image to see how its brightness changed during the night; the program also marks variable stars.
- **Planner, sky map, statistics:** what is worth photographing tonight, and how much light you have collected so far.
- A built-in tour and help in English, German, French, Spanish and Hungarian.

Your images and your observing site stay on your computer. It uses the internet for two things: to even out the background it downloads part of a sky survey, and it looks up asteroid names in a public list. For this it only sends where your image points in the sky, and for asteroids the time of the images.

## Installing

The installers are on the [Releases](../../releases) page.

| System | Requirements |
|---|---|
| Windows | Windows 10 or 11, 64-bit |
| Mac | macOS 15 or later, Apple silicon |
| Linux | from source only for now, see below |

At least 8 GB of memory is needed, 16 is recommended. The program is not signed with a paid certificate, so you will see a warning the first time you start it:

- **Windows:** “More info”, then “Run anyway”.
- **Mac:** after the first failed start, System Settings, Privacy & Security, “Open Anyway”.

## Found a bug?

“Report a problem” at the bottom of Settings puts together a text that leaves out your observing site, your folder names and your telescope’s serial number. Paste it into a new [issue](../../issues).

## Running from source

You need Python 3.12 or 3.13.

```bash
python -m venv .venv
.venv/bin/pip install -r requirements.txt
mkdir -p work images
export FF_HOME=work FF_RAW=images FF_WINDOW=
.venv/bin/python -m fitsfighter.worker &
.venv/bin/python -m fitsfighter.web
```

The database and all results go into `work`, and raw frames are read from `images`. The interface then opens in your browser at `http://localhost:8000`. To recognize the position on the sky it also needs the star catalog: download `tycho2.npy` from the [Releases](../../releases) page into the `work` folder.

Tests: `.venv/bin/pip install pytest pytest-xdist httpx astropy`, then `.venv/bin/python -m pytest -q tests -n 3`. Code comments and file names are in Hungarian.

## License

Copyright (C) 2026–2027 Gábor Hájas

[GNU GPL 3](LICENSE) or (at your option) any later version. There is no warranty. [Additional terms](fitsfighter/licencek/jogok.txt), [other people’s work in the program](fitsfighter/licencek/masok.txt). Your images are yours; the license does not apply to them.
