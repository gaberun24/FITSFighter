@udv | Willkommen bei FITSFighter!
Ich führe dich durch ein Bild, von den Rohbildern bis zum fertigen Foto. Eigene Aufnahmen brauchst du dafür nicht: Ich zeichne eine Galaxie, und daran probieren wir alles aus.

@kepek | Das sind die Rohbilder
Zwei Abende, 16 Bilder einer gezeichneten Galaxie. In deinem eigenen Projekt geht es genauso: Zieh einen ganzen Ordner hinein, das Programm sortiert ihn nach Datum.

@kalib | Darks und Flats
Falls du welche aufgenommen hast, kommen sie hierher. Sie sind freiwillig, und dieses Beispiel hat keine. In der Hilfe steht, wofür sie gut sind.

@indit | Starte das Stacken
Das Programm richtet die Bilder aus und addiert sie. So verschwindet das Rauschen, und die Spiralarme treten hervor.

@fut | Es arbeitet
Beim Beispiel dauert das etwa eine halbe Minute, bei eigenen Bildern Minuten bis Stunden. Ein Bild war von Wolken verdeckt: Es wird von selbst ausgelassen.

@lepesek | Hier entwickelst du das Bild
Unten sind die Schritte, geh von links nach rechts. Jedes kleine Bild zeigt das Foto bis zu diesem Schritt. Du kannst jederzeit zurückgehen.

@sablon | Beginne mit der Vorlage
Das Programm hat erkannt, was auf dem Bild ist, und einen Ausgangspunkt vorbereitet. Klick darauf und beobachte das Bild.

@zaj | Ein Schritt, wenige Regler
Bewege den Regler [[Zajszűrés]]. Das Wichtigste steht vorne, der Rest unter [[További beállítások]]. Mit dem Schalter kannst du den ganzen Schritt ein- und ausschalten.

@csillag | Die Sterne liegen auf einer eigenen Ebene
Deshalb werden sie nicht dicker, wenn du den Nebel bearbeitest. Probiere den Regler [[Csillagok mérete]] aus.

@elotte | Wo hast du angefangen?
Die Schaltfläche [[Előtte–utána]] stellt das Ausgangsbild neben das Ergebnis. Die Grenze kannst du verschieben. Gefällt dir etwas nicht, machen es die Pfeile rückgängig.

@ment | Speichere es
[[Mentés]] berechnet das Bild auch in voller Größe. Wenn du später eine weitere Nacht ins Projekt legst, gelten dieselben Einstellungen.

@kivitel | Nimm dein Bild mit
Zum Teilen ist JPG gut, zum Weiterbearbeiten TIFF oder die Photoshop-Datei. Bei jeder steht, wofür sie gedacht ist.

@vege | Das war’s!
Jetzt ist dein eigenes Bild dran. Die Hilfe öffnest du jederzeit oben mit dem Fragezeichen, und sie öffnet sich immer dort, wo du gerade bist.

# kezdes | Schnellstart | erste Schritte Anfänger Einführung
Ein Bild in vier Schritten:
1. **Bilder:** auf der Seite [[Munkáim]] auf [[Új projekt]] klicken und die Rohbilder hineinziehen.
2. **Stacken:** [[Feldolgozás indítása]]. Ab hier läuft es von selbst. Beendest du das Programm zwischendurch, macht es beim nächsten Start weiter.
3. **Entwickeln:** Vorlage wählen und dann von links nach rechts verfeinern.
4. **Export:** das Bild im gewünschten Format herunterladen.
![stack] Links ein einzelnes Rohbild, rechts 15 Bilder gestackt.
Deine Rohbilder verändert das Programm nie: Es liest sie nur, und sie bleiben an ihrem Platz.
## Gut zu wissen
- Mit dem Mausrad zoomst du das Bild, mit Ziehen verschiebst du es.
- Rückgängig: Strg+Z, am Mac ⌘Z. Wiederholen: dasselbe mit Umschalt.
- Ruht der Mauszeiger auf einem Regler, erscheint eine kurze Erklärung.

# kepek | Bilder und Ausrüstung | fits nef raw dark flat bias Ordner Kalibrierung hinzufügen
Zieh die Bilder oder den ganzen Ordner hinein. Es dürfen mehrere Nächte sein: Das Programm sortiert nach Datum und Art. Eine neue Nacht kannst du auch später hinzufügen, sogar nach Jahren: [[+ Új észlelés]].
## Was kann es öffnen?
- FITS-Bilder, zum Beispiel vom Seestar oder einer Astrokamera
- Rohbilder von Fotokameras: NEF, CR2, CR3, ARW, DNG, RAF, ORF und weitere
- einen fertigen Stack als FITS oder TIFF: den kannst du sofort entwickeln
## Kalibrierbilder
- [[Sötétképek]]: mit abgedecktem Teleskop und derselben Belichtungszeit. Sie entfernen Hotpixel und das Eigensignal des Sensors.
- [[Világosképek]]: von einer gleichmäßig hellen Fläche. Sie entfernen Staubflecken und dunkle Ecken.
- [[Bias]]: mit der kürzesten möglichen Belichtung, abgedeckt. Vor allem für die Flats nötig.
Keines davon ist Pflicht, und Seestar-Bilder brauchen sie meist nicht.
## Wenn eine Angabe fehlt
Fotokameras speichern nicht, was du aufgenommen hast, und beim Teleskop auch nicht die Brennweite. Gibst du beides an, findet das Programm das Bild am Himmel, passt die Farben an echte Sterne an und kann Namen ins Bild schreiben.

# feldolgozas | Stacken | stack drizzle sigma aussortiert Zeit ausrichten
Das Programm vermisst die Bilder, richtet sie an den Sternen aus, lässt schlechte weg und addiert den Rest. Das ist Stacken. Viermal so viel Licht ergibt halb so viel Rauschen.
## Warum wurde ein Bild ausgelassen?
Meist wegen Wolken, Unschärfe oder Verwacklung. In der Tabelle [[Képek egyenként]] siehst du den Grund und kannst die Entscheidung ändern: [[Kizárás]] oder [[Visszavétel]].
## Die Einstellungen
Die Vorgaben passen für die meisten Bilder. Sieh hier nach, wenn dir etwas nicht gefällt:
- [[Drizzle 2×]]: addiert auf ein feineres Raster. Braucht mindestens 100 Bilder.
- [[Legjobb képek aránya]]: hilft bei wechselhaftem Himmel. Bei gleichmäßigen Bildern erhöht es nur das Rauschen.
- [[Alapos pixelszűrés]]: wenn eine Satellitenspur oder ein Fleck im Bild geblieben ist.
- [[Érzékelő foltjainak levonása]]: entfernt das gemeinsame Muster vieler gleicher Bilder.
- [[Üstökös mód]]: addiert den bewegten Kometen und die Sterne getrennt.
Nach einer Änderung startest du mit [[Újraszámolás]]. Das bisherige Bild bleibt so lange erhalten.

## Asteroiden im Bild

Unten auf der Stacking-Seite durchsucht die Schaltfläche [[Kisbolygók keresése]] die Rohbilder nach allem, was sich zwischen den Sternen bewegt hat. Sie findet auch Objekte, die im fertigen Bild nicht zu sehen sind, weil ihre Bewegung sie verschmiert.

- Nötig ist eine Serie von mindestens 40 Minuten in einer Nacht, mehrere Stunden sind viel besser.
- Der Name kommt aus einer öffentlichen Liste, dafür ist Internet nötig. Dein Beobachtungsort wird nicht gesendet.
- Ohne Namen ist es noch keine Entdeckung: Meist ist es ein Bildfehler.
- Zu jedem Fund gibt es auch ein Video, auf dem man die Bewegung sieht. [[Videó letöltése]] liefert eine MP4-Datei, die auch Handys und soziale Netzwerke abspielen.

## Lichtkurven

Unten auf der Stacking-Seite misst die Schaltfläche [[Csillagok fényének mérése]] jeden Stern auf jedem Rohbild. Schalte danach auf der Bearbeitungsseite [[Fénygörbe]] ein und klicke im Bild auf einen beliebigen Stern.

- Oben ist der Stern, darunter in Grau seine Nachbarn. Bewegen sie sich genauso, hat sich der Himmel verändert, nicht der Stern.
- Sterne mit gelbem Kreis haben sich wirklich verändert. Bei hellen Sternen sind dafür etwa 6% nötig, bei schwächeren 12-30%.
- Ein ausgebrannter Stern lässt sich nicht messen. Für einen hellen Veränderlichen belichte kürzer.
- Die Schaltfläche [[Táblázat mentése]] liefert eine CSV-Datei, die auch andere Programme öffnen.

# stilus | Stil und Vorlage | Vorlage Start Galaxie Nebel Haufen empfohlen
Ein Klick stellt hier alle Schritte ein. Die Vorlage wählt das Programm passend zum Objekt. Hat es sich geirrt, wähle unter [[Mi van a képen?]] die richtige.
Die Stile darunter geben demselben Bild eine andere Stimmung. Gefällt dir deine eigene Einstellung, hebst du sie mit [[Saját stílus]] auf.
Ein Stil ist nur der Ausgangspunkt: In den Schritten kannst du alles ändern. Das gestackte Bild selbst bleibt immer unverändert.

# hatter | Hintergrund | Verlauf Gradient Lichtverschmutzung Fleck
![hatter] Links ungleichmäßiger Himmel, rechts ausgeglichen.
- [[Átmenetek kiegyenlítése]]: entfernt Stadtlicht und Verläufe von einer Ecke zur anderen. [[Égbolthoz mérve]] weiß aus einer Himmelsdurchmusterung, welches schwache Licht echt ist, und ist deshalb bei Nebeln sicherer.
- [[Egyszínű háttér]]: nimmt auch die restlichen Flecken weg. Gut bei Galaxien. Bei Nebeln vorsichtig verwenden, denn auch das schwächste Leuchten verschwindet.

# zaj | Entrauschen | Korn Farbrauschen glätten
![zaj] Links ohne, rechts mit Entrauschen.
Es wirkt nur auf die Ebene ohne Sterne, die Sterne bleiben scharf.
- [[Zajszűrés]]: verringert Korn und farbige Punkte. 50–70% sind ein guter Anfang.
- [[Halvány részek simítása]]: wirkt nur an den schwachen Rändern von Nebeln und Armen.
Sieht das Bild nach Plastik aus, nimm etwas zurück. Ein wenig Rauschen wirkt natürlicher als verwischte Details. Das beste Mittel gegen Rauschen ist mehr Licht.

# eles | Schärfen | Detail Staubband Schärfe
![eles] Links ohne Schärfen, rechts geschärft.
- [[Részletek]]: hebt Arme und Filamente hervor. Die Sterne bleiben unberührt.
- [[Sötét porsávok mélyítése]]: macht die dunklen Bänder deutlicher.
Brennt die helle Mitte aus oder erscheinen dunkle Flecken, geh zurück. Ein verrauschtes Bild erst entrauschen, dann schärfen.

# csillagok | Sterne | Größe verkleinern rund verwackelt Hof
![csillag] Links die ursprünglichen Sterne, rechts verkleinert.
Mit [[Külön nyújtott csillagok]] bekommen die Sterne eine eigene Ebene, und die Arbeit am Nebel macht sie nicht dicker.
- [[Csillagok ereje]]: wie hell sie sind.
- [[Csillagok mérete]]: verkleinert die echten Sterne. Ihr Licht und ihre Farbe bleiben.
- [[Csillagok széle]]: bei 20–30% fügen sie sich natürlicher in den Himmel ein.
- [[Csillagok színe]]: von weiß bis kräftig.
Der Schalter [[Kerek csillagok]] zeichnet sie nach gemessener Position, Helligkeit und Farbe neu. Das rettet auch verwackelte Bilder, ist aber eine Zeichnung und steht deshalb im Datenblatt.

# fenyek | Tonwerte | Histogramm Schwarzpunkt Mitteltöne hdr
![fenyek] Links Grundstellung, rechts mit angehobenen schwachen Bereichen und gebändigtem Kern.
- [[Halvány részek]]: hebt äußere Arme und Nebelränder hervor.
- [[Fényes magok visszafogása (HDR)]]: holt Details in einer zu hellen Mitte zurück.
- [[Háttér sötétsége]]: Der Himmel sollte sehr dunkelgrau sein, nicht ganz schwarz. Ein pechschwarzer Hintergrund verschluckt schwache Details.
Auch die Markierungen im Diagramm lassen sich ziehen: links der Schwarzpunkt, in der Mitte die Mitteltöne, rechts der Weißpunkt.

# szinek | Farben | Sättigung Weißabgleich grün Dualband
![szinek] Links fast grau, rechts mit kräftigen Farben.
- [[Színek]]: wie kräftig das Bild ist.
- [[Színhőmérséklet]]: kälter oder wärmer. Schneller geht es mit [[Fehér kijelölése a képen]]: Klick auf einen Stern, der weiß sein soll.
- [[Színfoltok a galaxison]]: glättet große, unechte grüne und rote Flecken.
- [[Kétsávos szűrő]]: Bei LP oder einem anderen Dualbandfilter wählst du hier eine Palette, zum Beispiel eine Hubble-artige.
Einzelne Farben kannst du ganz unten auch getrennt verstärken oder abschwächen.

# kevero | Mischer | Ebenen Wasserstoff Sauerstoff h-alpha screen photoshop Deckkraft
![kevero] Links ohne Mischen, rechts mit stärkerem Wasserstoff.
Jede Zeile ist eine Ebene, ihr Regler die Stärke. Bis 100% wirkt er wie die Deckkraft einer Ebene im Modus „Negativ multiplizieren“ in Photoshop. Ein Klick auf das kleine Bild zeigt nur diese Ebene.
- Beim Dualbandfilter liegen Wasserstoff und Sauerstoff auf getrennten Ebenen.
- Bei einer Monokamera ist jeder Filter eine eigene Ebene.
- Mit [[+ Réteg hozzáadása]] holst du eine Ebene aus einem anderen Projekt oder einer Bilddatei. Sie wird anhand der Sterne von selbst ausgerichtet.
So bekommt eine Galaxie rote Sternentstehungsgebiete: Nimm sie auch mit LP-Filter auf und füge ihren Wasserstoff hinzu. Das normale Licht der Galaxie zieht das Programm davon ab.

# vagas | Zuschneiden | Rahmen Seitenverhältnis Rand
![vagas] Links das ganze Bild, rechts zugeschnitten.
Zieh an den Ecken des Rahmens oder fass ihn in der Mitte an. Seitenverhältnis und Hilfslinien kannst du wählen. Verrauschte Ränder, an denen sich nur wenige Bilder überlappen, schneidest du am besten ab.
Der Zuschnitt wirkt nur auf das fertige Bild. Du kannst ihn jederzeit zurücknehmen, nichts geht verloren.

# kivitel | Export: Welche Datei wofür? | herunterladen jpg png tiff psd teilen
- [[Kész kép, JPG]]: zum Teilen, kleine Datei.
- [[Kész kép, PNG]]: verlustfrei, auch zum Drucken.
- [[Feliratos kép]]: mit Objektnamen und Aufnahmedaten.
- [[Kidolgozási adatlap]]: alle Einstellungen auf einem Bild.
- [[Nagyított kép, PNG]]: doppelte Größe mit neuronalem Netz.
- [[Kész kép, 16 bites TIFF]] und [[Photoshop, rétegekben]]: wenn du woanders weiterarbeitest.
- [[Mesterkép]]: das gestackte, nicht entwickelte Bild als FITS, für andere Astronomieprogramme.

# halok | Neuronale Netze | KI künstliche Intelligenz gpu Grafikkarte erfunden
[[Neurális zajszűrő]], [[Neurális élesítő]] und [[Neurális csillagleszedő]] sind Berechnungen, die an vielen Bildern gelernt haben. Meist ist das Ergebnis schöner als mit der klassischen Methode, aber **sie können auch Details zeichnen, die es am Himmel nicht gibt**. Deshalb sind sie abschaltbar und stehen im Datenblatt.
Sie wurden für dieses Programm gemacht und laufen auf deinem Rechner, ohne Internet. Mit einer Grafikkarte geht es viel schneller. Worauf sie laufen, wählst du unter [[Beállítások]].
Für wissenschaftliche Messungen nimm sie nicht: Dafür ist das Bild unter [[Mesterkép]] da.

# egbolt | Himmel, Planer, Statistik | heute Nacht Mond Horizont Plan
- [[Égbolt]]: deine Projekte am Himmel und wann sie heute Nacht zu sehen sind.
- [[Tervező]]: welches Projekt sich heute Nacht wann lohnt und welche neuen Ziele infrage kommen. Der Mond ist berücksichtigt, Wolken kennt er nicht.
- [[Statisztika]]: wie viel Licht du womit und wann gesammelt hast.
Dafür braucht es deinen Beobachtungsort: [[Beállítások]], [[Észlelési helyek]]. Eine Horizontdatei kannst du auch laden, dann zählen Bäume und Häuser mit. Dein Ort bleibt auf deinem Rechner und steht auf keinem heruntergeladenen Bild.

# beallitasok | Einstellungen | Sprache Thema rot Arbeitsordner Ort
- [[Megjelenés]]: dunkel, hell oder rot, das draußen die Dunkelanpassung der Augen schont.
- [[Nyelv]]: Ungarisch, Englisch, Deutsch, Französisch oder Spanisch.
- [[Neurális hálók futtatása]]: Prozessor oder Grafikkarte. Automatisch nimmt das Schnellere.
- [[Munkakönyvtár]]: wo deine Projekte liegen. Bei wenig Platz verschiebe ihn auf ein größeres Laufwerk.
- [[Észlelési helyek]]: daraus berechnet das Programm, wann was zu sehen ist.

# gond | Wenn etwas nicht stimmt | Fehler langsam grün schwarz ausgebrannt Spur Hilfe
## Viele Bilder wurden ausgelassen
Den Grund findest du in der Tabelle [[Képek egyenként]]. War die Prüfung nur zu streng, kannst du Bilder einzeln zurückholen.
## Das Bild ist grünlich oder hat seltsame Farben
Probiere [[Fehér kijelölése a képen]]. Weiß das Programm, was du aufgenommen hast, trifft es die Farben auch von selbst besser.
## Flecken oder Verläufe im Hintergrund
Schalte [[Átmenetek kiegyenlítése]] ein. Runde, dunkle Staubflecken lassen sich nur mit Flats entfernen.
## Die Mitte ist ausgebrannt
Dreh [[Fényes magok visszafogása (HDR)]] auf und [[Részletek]] herunter.
## Es ist langsam
Neuronale Netze und große Bilder kosten die Zeit. Die erste Berechnung dauert am längsten, danach geht es schneller. Beim Bearbeiten reicht die Vorschau, die volle Größe entsteht erst beim Speichern.
## Du hast einen Fehler gefunden
[[Beállítások]], ganz unten [[Hiba jelentése]]. Das Programm sendet nie etwas von selbst: Du speicherst den Bericht und gibst ihn weiter.

# szotar | Glossar | Begriff Bedeutung was ist
- **Rohbild:** eine einzelne, unbearbeitete Aufnahme.
- **Stack:** viele addierte Bilder. Dadurch sinkt das Rauschen.
- **Strecken:** sehr dunkle Bereiche sichtbar machen. Ohne das ist ein Stack fast schwarz.
- **Lineares Bild:** die Daten vor dem Strecken, bei denen die Zahlen proportional zum Licht sind.
- **Signal-Rausch-Verhältnis:** wie viel stärker das Licht ist als das Korn. Die vierfache Zeit verdoppelt es.
- **Drizzle:** Addieren auf ein feineres Raster, das die winzigen Verschiebungen zwischen den Bildern nutzt.
- **Hα, OIII, SII:** das Licht von Wasserstoff, Sauerstoff und Schwefel. Nebel leuchten vor allem darin.
- **Dualbandfilter:** lässt nur das Licht von Wasserstoff und Sauerstoff durch, Stadtlicht kaum. Beim Seestar ist das der LP-Filter.
- **Magnitude:** die Helligkeit eines Sterns. Je größer die Zahl, desto schwächer.
