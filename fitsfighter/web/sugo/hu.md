@udv | Üdv a FITSFighterben!
Végigvezetlek egy képen a nyers fotóktól a kész képig. Nem kell hozzá saját felvétel: rajzolok egy galaxist, és azon próbálunk ki mindent.

@kepek | Itt vannak a nyers képek
Két este, 16 kép egy rajzolt galaxisról. A saját projektedbe is így kerülnek a képek: egy egész mappát behúzhatsz, a program dátum szerint szétválogatja.

@kalib | Sötétkép és világoskép
Ha készítettél ilyet, ide jön. Nem kötelező, a mintában sincs. A súgó elmondja, mire jók.

@indit | Indítsd el a feldolgozást
A program egymásra igazítja és összeadja a képeket. Így tűnik el a zaj, és így bukkannak elő a galaxis karjai.

@fut | Most dolgozik
Ez a mintánál fél perc körül van, saját képeknél percektől órákig tarthat. Az egyik képet felhő takarta: azt magától kihagyja.

@lepesek | Ez a kidolgozás
Lent a lépések, balról jobbra haladj. Mindegyik kis kép azt mutatja, milyen a fotó addig a lépésig. Bármikor visszaléphetsz.

@sablon | Kezdd a sablonnal
A program megnézte, mi van a képen, és adott hozzá egy kiindulást. Kattints rá, és figyeld a képet.

@zaj | Egy lépés, néhány csúszka
Húzd meg a [[Zajszűrés]] csúszkát. Ami nagyon kell, elöl van, a többi a [[További beállítások]] alatt. A kapcsolóval az egész lépést ki-be teheted.

@csillag | A csillagok külön rétegen vannak
Ezért a köd állítása nem hizlalja meg őket. Próbáld ki a [[Csillagok mérete]] csúszkát.

@elotte | Honnan indultál?
Az [[Előtte–utána]] gomb a kiinduló képet teszi a kész mellé. A határt húzhatod. Ha valami nem tetszik, a nyíl gombok visszavonják.

@ment | Mentsd el
A [[Mentés]] teljes méretben is elkészíti a képet. Ha később új éjszakát teszel a projektbe, az is ezzel a beállítással készül.

@kivitel | Vidd magaddal a képet
Megosztáshoz a JPG, további szerkesztéshez a TIFF vagy a Photoshop-fájl jó. Mindegyik alatt ott van, mire való.

@vege | Ennyi volt!
Most jöhet a saját képed. A súgót fent, a kérdőjelnél bármikor megnyithatod, és mindig annál a résznél nyílik, ahol éppen vagy.

# kezdes | Gyors kezdés | első lépések kezdő bemutató
Négy lépés egy kép:
1. **Képek:** a [[Munkáim]] oldalon [[Új projekt]], és húzd bele a nyers képeidet.
2. **Összeadás:** [[Feldolgozás indítása]]. Innentől magától megy. Ha közben kilépsz, a következő indításkor folytatja.
3. **Kidolgozás:** válaszd ki a sablont, és a lépéseken balról jobbra haladva finomíts.
4. **Kivitel:** töltsd le a képet abban a formában, ami kell.
![stack] Balra egyetlen nyers kép, jobbra 15 kép összeadva.
A nyers képeidhez a program soha nem nyúl: csak olvassa őket, a helyükön maradnak.
## Jó tudni
- A képet görgővel nagyíthatod, és húzva mozgathatod.
- Visszavonás: Ctrl+Z, Macen ⌘Z. Újra: ugyanez Shifttel.
- Ha egy csúszkára nyugszik az egér, rövid magyarázatot kapsz.

# kepek | Képek és felszerelés | fits nef raw dark flat bias mappa kalibráló hozzáadás
Húzd be a képeket vagy az egész mappát. Több éjszaka is lehet benne: a program dátum és fajta szerint szétválogatja. Új éjszakát később is hozzátehetsz, akár évek múlva: [[+ Új észlelés]].
## Mit tud megnyitni?
- FITS képek, például Seestar vagy csillagászati kamera képei
- fényképezőgépek nyers képei: NEF, CR2, CR3, ARW, DNG, RAF, ORF és mások
- kész stack FITS vagy TIFF fájlban: ezt rögtön kidolgozhatod
## A kalibráló képek
- [[Sötétképek]]: lefedett távcsővel, ugyanolyan záridővel. A forró pixeleket és az érzékelő jelét vonják le.
- [[Világosképek]]: egyenletesen világos felületről. A porszemeket és a sötét sarkokat tüntetik el.
- [[Bias]]: a lehető legrövidebb záridővel, lefedve. Főleg a világosképekhez kell.
Egyik sem kötelező, a Seestar képeihez általában nem is kellenek.
## Ha hiányzik egy adat
A fényképezőgépek nem írják a fájlba, mit fotóztál, és távcsőnél a fókusztávolságot sem. Ha ezeket megadod, a program megkeresi a képet az égen, a színeket a valódi csillagokhoz igazítja, és neveket is tud írni a képre.

# feldolgozas | Feldolgozás | stack stackelés összeadás drizzle szigma kizárt idő
A program megméri a képeket, a csillagok alapján egymásra igazítja, a rosszakat kihagyja, a többit összeadja. Ez a stackelés. Négyszer annyi fény feleakkora zajt ad.
## Miért maradt ki egy kép?
A leggyakoribb ok a felhő, az életlenség vagy a bemozdulás. A [[Képek egyenként]] táblázatban látod az okot, és a döntést meg is változtathatod: [[Kizárás]] vagy [[Visszavétel]].
## A beállítások
Az alapértékek a legtöbb képhez jók. Ezeket akkor nézd meg, ha valami nem tetszik:
- [[Drizzle 2×]]: finomabb rácsra ad össze. Legalább 100 kép kell hozzá.
- [[Legjobb képek aránya]]: akkor segít, ha vegyes volt az ég. Egyenletes képeknél csak a zajt növeli.
- [[Alapos pixelszűrés]]: ha műhold csíkja vagy folt maradt a képen.
- [[Érzékelő foltjainak levonása]]: sok egyforma kép közös mintázatát veszi ki.
- [[Üstökös mód]]: a mozgó üstököst és a csillagokat külön adja össze.
Változtatás után az [[Újraszámolás]] gombbal indul. A mostani kép addig megmarad.

## Kisbolygók a képen

A Feldolgozás lap alján a [[Kisbolygók keresése]] gomb végignézi a nyers képeket, mozdult-e el valami a csillagok között. Azt is megtalálhatja, ami a kész képen nem látszik, mert ott a mozgása miatt szétkenődik.

- Egy éjszakán legalább 40 percig tartó sorozat kell hozzá, több óra sokkal jobb.
- A név egy nyilvános listából jön, ehhez internet kell. Az észlelési helyed nem megy el.
- Ha nincs neve, az még nem felfedezés: többnyire képhiba.
- A találatokról videó is készül, amin látszik, ahogy mozognak. A [[Videó letöltése]] MP4 fájlt ad, ezt a telefonok és a közösségi oldalak is lejátsszák.

## Fénygörbék

A Feldolgozás lap alján a [[Csillagok fényének mérése]] gomb minden csillagot megmér minden nyers képen. Utána a Kidolgozás lapon a [[Fénygörbe]] gombot kapcsold be, és a képen bármelyik csillagra rákattinthatsz.

- Felül a csillag látszik, alatta szürkén a szomszédai. Ha ők is ugyanúgy mozdulnak, az ég változott, nem a csillag.
- A sárga karikás csillagoknak tényleg változott a fénye. Fényes csillagnál kb. 6%, halványabbnál 12-30% változás kell ehhez.
- A beégett csillag nem mérhető. Ha fényes változócsillagot akarsz mérni, fotózd rövidebb záridővel.
- A [[Táblázat mentése]] gomb CSV fájlt ad, ezt más programok is megnyitják.

# stilus | Stílus és sablon | sablon kiindulás galaxis köd halmaz ajánlott
Itt egyetlen kattintással az összes lépést beállítod. A sablont a program a célponthoz választja. Ha rosszul ismerte fel, a [[Mi van a képen?]] listában kiválaszthatod a jót.
A stílusok alatta ugyanarra a képre adnak más-más hangulatot. Ha egy saját beállításod bevált, a [[Saját stílus]] gombbal elteheted.
A stílus csak kiindulás: utána a lépéseknél mindent átállíthatsz. Az összeadott mesterkép soha nem változik.

# hatter | Háttér | átmenet gradiens fényszennyezés folt
![hatter] Balra egyenetlen ég, jobbra kiegyenlítve.
- [[Átmenetek kiegyenlítése]]: a városi fényt és az egyik saroktól a másikig húzódó átmenetet vonja le. Az [[Égbolthoz mérve]] egy égboltfelmérésből tudja, melyik halvány fény valódi, ezért ködöknél biztosabb.
- [[Egyszínű háttér]]: a maradék foltokat is elviszi. Galaxisnál jó. Ködnél vigyázz vele, mert a leghalványabb derengést is eltünteti.

# zaj | Zajszűrés | szemcse színzaj simítás
![zaj] Balra szűrés nélkül, jobbra szűrve.
A szűrés csak a csillagok nélküli rétegen dolgozik, a csillagok élesek maradnak.
- [[Zajszűrés]]: a szemcsét és a színes pöttyöket csökkenti. 50–70% a jó kezdés.
- [[Halvány részek simítása]]: csak a köd és a karok halvány szélén dolgozik.
Ha a kép műanyagszerű lesz, vegyél vissza belőle. A kevés zaj természetesebb, mint az elmosott részlet. A legjobb zajszűrő a több fény.

# eles | Élesítés | részlet porsáv élesség
![eles] Balra élesítés nélkül, jobbra élesítve.
- [[Részletek]]: a karokat és a ködszálakat emeli ki. A csillagokhoz nem nyúl.
- [[Sötét porsávok mélyítése]]: a sötét sávokat teszi határozottabbá.
Ha a fényes közép kiég, vagy sötét foltok jelennek meg, húzd lejjebb. Zajos képet előbb szűrj, utána élesíts.

# csillagok | Csillagok | méret kicsinyítés kerek bemozdult udvar
![csillag] Balra az eredeti csillagok, jobbra kisebbre véve.
A [[Külön nyújtott csillagok]] bekapcsolásával a csillagok saját rétegre kerülnek, és a köd állítása nem hizlalja meg őket.
- [[Csillagok ereje]]: milyen fényesek.
- [[Csillagok mérete]]: a valódi csillagokat húzza össze. A fényük és a színük marad.
- [[Csillagok széle]]: 20–30%-tól természetesebben olvadnak az égbe.
- [[Csillagok színe]]: fehértől az élénkig.
A [[Kerek csillagok]] kapcsoló újrarajzolja őket a mért helyük, fényük és színük szerint. Bemozdult képet is rendbe tesz, de ez már rajz, ezért az adatlapon szerepel.

# fenyek | Fények | hisztogram feketepont középtónus hdr
![fenyek] Balra alapállás, jobbra kiemelt halvány részekkel és visszafogott maggal.
- [[Halvány részek]]: a külső karokat és a köd szélét emeli ki.
- [[Fényes magok visszafogása (HDR)]]: a túl fényes közép részleteit hozza vissza.
- [[Háttér sötétsége]]: az ég legyen nagyon sötétszürke, ne teljesen fekete. A koromfekete háttér elnyeli a halvány részleteket.
A grafikonon a jelölőket is húzhatod: balra a feketepont, középen a középtónus, jobbra a fehérpont.

# szinek | Színek | telítettség fehéregyensúly zöld kétsávos
![szinek] Balra szinte szürke, jobbra élénk színekkel.
- [[Színek]]: mennyire élénk a kép.
- [[Színhőmérséklet]]: hidegebb vagy melegebb. Gyorsabb út a [[Fehér kijelölése a képen]]: kattints egy fehérnek szánt csillagra.
- [[Színfoltok a galaxison]]: a nagy, nem valódi zöld és piros foltokat simítja ki.
- [[Kétsávos szűrő]]: LP vagy más kétsávos szűrőnél itt választhatsz palettát, például Hubble-szerűt.
Az egyes színeket külön is erősítheted vagy gyengítheted, legalul.

# kevero | Keverő | rétegek hidrogén oxigén h-alfa screen photoshop opacity
![kevero] Balra keverés nélkül, jobbra erősebb hidrogénnel.
Minden sor egy réteg, a csúszkája az erőssége. 100%-ig úgy működik, mint a Photoshopban a screen módú réteg átlátszósága. A kis képre kattintva csak azt a réteget látod.
- Kétsávos szűrőnél külön rétegen van a hidrogén és az oxigén.
- Fekete-fehér kameránál minden szűrő külön réteg.
- A [[+ Réteg hozzáadása]] gombbal egy másik projektből vagy képfájlból is hozhatsz réteget. A csillagok alapján magától illeszti.
Galaxishoz így lesz vörös csillagbölcső: ugyanarról készíts LP szűrős képet is, és add hozzá a hidrogénjét. A galaxis rendes fényét a program levonja belőle.

# vagas | Vágás | keret képarány széle
![vagas] Balra a teljes kép, jobbra vágva.
Húzd a keret sarkait, vagy fogd meg a közepét. Választhatsz képarányt és segédvonalat is. A zajos széleket, ahol kevés kép fedi egymást, érdemes levágni.
A vágás csak a kész képre hat. Bármikor visszaveheted, semmi nem vész el.

# kivitel | Kivitel: melyik fájl mire jó? | letöltés jpg png tiff psd megosztás
- [[Kész kép, JPG]]: megosztáshoz, kis fájl.
- [[Kész kép, PNG]]: veszteség nélkül, nyomtatáshoz is.
- [[Feliratos kép]]: az objektumok nevével és a felvétel adataival.
- [[Kidolgozási adatlap]]: minden beállítás egy képen.
- [[Nagyított kép, PNG]]: kétszeres méret neurális hálóval.
- [[Kész kép, 16 bites TIFF]] és [[Photoshop, rétegekben]]: ha máshol dolgozol tovább.
- [[Mesterkép]]: az összeadott, kidolgozás nélküli kép FITS-ben, más csillagászati programhoz.

# halok | Neurális hálók | ai mesterséges intelligencia gpu videokártya kitalált
A [[Neurális zajszűrő]], a [[Neurális élesítő]] és a [[Neurális csillagleszedő]] sok képen tanult számítás. Többnyire szebb eredményt adnak, mint a hagyományos módszer, de **olyan részletet is rajzolhatnak, ami nincs az égen**. Ezért kapcsolhatók, és az adatlapra rákerülnek.
Mindegyik ehhez a programhoz készült, és a te gépeden fut, internet nélkül. Videokártyával sokkal gyorsabb. Hogy min fusson, azt a [[Beállítások]] között választhatod ki.
Tudományos méréshez ne használd őket: arra a [[Mesterkép]] való.

# egbolt | Égbolt, tervező, statisztika | ma este hold horizont terv
- [[Égbolt]]: a projektjeid az égen, és hogy ma éjjel mikor látszanak.
- [[Tervező]]: melyik projektedet mikor érdemes fotózni ma este, és milyen új célpont jöhet szóba. A Holdat is számolja, a felhőket nem ismeri.
- [[Statisztika]]: mennyi fényt gyűjtöttél, mivel és mikor.
Mindhez kell az észlelési helyed: [[Beállítások]], [[Észlelési helyek]]. Ha van horizontfájlod, azt is betöltheted, és a fák, házak takarását is beszámítja. A helyed a gépeden marad, egyetlen letöltött képre sem kerül rá.

# beallitasok | Beállítások | nyelv téma piros munkakönyvtár hely
- [[Megjelenés]]: sötét, világos, vagy piros, ami a terepen nem rontja el a sötéthez szokott szemedet.
- [[Nyelv]]: magyar, angol, német, francia vagy spanyol.
- [[Neurális hálók futtatása]]: processzor vagy videokártya. Az automatikus a gyorsabbat választja.
- [[Munkakönyvtár]]: hol legyenek a projektek. Ha kevés a hely, tedd egy nagyobb meghajtóra.
- [[Észlelési helyek]]: ebből számolja, mi mikor látszik.

# gond | Ha valami nem jó | hiba lassú zöld fekete kiégett csík segítség
## Sok kép kimaradt
Nézd meg az okát a [[Képek egyenként]] táblázatban. Ha csak a mérés volt szigorú, a képeket egyenként visszaveheted.
## Zöldes vagy furcsa színű a kép
Próbáld a [[Fehér kijelölése a képen]] gombot. Ha a program tudja, mit fotóztál, magától is jobban eltalálja a színeket.
## Folt vagy átmenet van a háttéren
Kapcsold be az [[Átmenetek kiegyenlítése]] lehetőséget. A kerek, sötét porfoltokat csak világosképpel lehet eltüntetni.
## Kiégett a közepe
Vedd feljebb a [[Fényes magok visszafogása (HDR)]] csúszkát, és lejjebb a [[Részletek]] csúszkát.
## Lassú
A neurális hálók és a nagy képek viszik az időt. Az első számolás a leghosszabb, utána már gyorsabb. Szerkesztés közben elég az előnézet, a teljes méret csak mentéskor készül el.
## Hibát találtál
[[Beállítások]], legalul [[Hiba jelentése]]. A program semmit nem küld el magától: a jelentést te mented el, és te adod oda.

# szotar | Szótár | fogalom mit jelent
- **Nyers kép:** egyetlen, feldolgozatlan felvétel.
- **Stack:** sok kép összeadva. Ettől csökken a zaj.
- **Nyújtás:** a nagyon sötét részek láthatóvá tétele. E nélkül egy mesterkép szinte fekete.
- **Lineáris kép:** nyújtás előtti adat, ahol a szám arányos a fénnyel.
- **Jel/zaj:** mennyivel erősebb a fény a szemcsénél. Négyszer annyi idő a duplájára emeli.
- **Drizzle:** összeadás finomabb rácsra, a képek apró elmozdulásait kihasználva.
- **Hα, OIII, SII:** a hidrogén, az oxigén és a kén saját fénye. A ködök főleg ezekben világítanak.
- **Kétsávos szűrő:** csak a hidrogén és az oxigén fényét engedi át, a városi fényt alig. A Seestarban ez az LP.
- **Magnitúdó:** a csillagok fényessége. Minél nagyobb a szám, annál halványabb.
