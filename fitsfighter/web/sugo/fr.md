@udv | Bienvenue dans FITSFighter !
Je t’accompagne sur une image, des brutes au résultat final. Pas besoin de tes propres photos : je dessine une galaxie et nous essayons tout dessus.

@kepek | Voici les images brutes
Deux soirées, 16 images d’une galaxie dessinée. Dans ton propre projet, c’est pareil : dépose un dossier entier et le programme le trie par date.

@kalib | Darks et flats
Si tu en as fait, ils vont ici. Ils sont facultatifs et cet exemple n’en a pas. L’aide explique à quoi ils servent.

@indit | Lance l’empilement
Le programme aligne les images et les additionne. C’est ainsi que le bruit disparaît et que les bras de la galaxie apparaissent.

@fut | Calcul en cours
Pour l’exemple, cela prend environ une demi-minute ; pour tes images, de quelques minutes à plusieurs heures. Une image était couverte par un nuage : elle est écartée automatiquement.

@lepesek | C’est ici que tu développes l’image
Les étapes sont en bas, avance de gauche à droite. Chaque vignette montre la photo jusqu’à cette étape. Tu peux revenir en arrière à tout moment.

@sablon | Commence par le modèle
Le programme a regardé ce qu’il y a sur l’image et préparé un point de départ. Clique dessus et observe l’image.

@zaj | Une étape, quelques curseurs
Déplace le curseur [[Zajszűrés]]. L’essentiel est devant, le reste se trouve sous [[További beállítások]]. L’interrupteur active ou désactive toute l’étape.

@csillag | Les étoiles ont leur propre calque
Travailler la nébuleuse ne les fait donc pas grossir. Essaie le curseur [[Csillagok mérete]].

@elotte | D’où es-tu parti ?
Le bouton [[Előtte–utána]] place l’image de départ à côté du résultat. Tu peux déplacer la limite. Si quelque chose ne te plaît pas, les flèches l’annulent.

@ment | Enregistre
[[Mentés]] calcule aussi l’image en taille réelle. Si tu ajoutes plus tard une autre nuit au projet, elle utilisera les mêmes réglages.

@kivitel | Emporte ton image
Le JPG convient au partage, le TIFF ou le fichier Photoshop à la retouche. Sous chacun, tu vois à quoi il sert.

@vege | C’est tout !
À toi de jouer avec ta propre image. L’aide s’ouvre à tout moment avec le point d’interrogation en haut, et toujours à l’endroit où tu te trouves.

# kezdes | Démarrage rapide | premiers pas débutant tutoriel
Une image en quatre étapes :
1. **Images :** sur la page [[Munkáim]], choisis [[Új projekt]] et dépose tes images brutes.
2. **Empilement :** [[Feldolgozás indítása]]. Ensuite tout se fait seul. Si tu quittes entre-temps, le programme reprend au prochain démarrage.
3. **Développement :** choisis le modèle, puis affine étape par étape, de gauche à droite.
4. **Export :** télécharge l’image dans le format voulu.
![stack] À gauche une seule image brute, à droite 15 images empilées.
Le programme ne modifie jamais tes images brutes : il les lit seulement, et elles restent à leur place.
## Bon à savoir
- La molette zoome dans l’image, et tu la déplaces en la faisant glisser.
- Annuler : Ctrl+Z, sur Mac ⌘Z. Rétablir : la même chose avec Maj.
- Laisse le pointeur sur un curseur pour voir une courte explication.

# kepek | Images et matériel | fits nef raw dark flat bias dossier calibration ajouter
Dépose les images ou tout le dossier. Il peut contenir plusieurs nuits : le programme trie par date et par type. Tu peux ajouter une nuit plus tard, même des années après : [[+ Új észlelés]].
## Que peut-il ouvrir ?
- les images FITS, par exemple d’un Seestar ou d’une caméra d’astronomie
- les photos brutes des appareils : NEF, CR2, CR3, ARW, DNG, RAF, ORF et d’autres
- un empilement déjà fait, en FITS ou TIFF : tu peux le développer tout de suite
## Les images de calibration
- [[Sötétképek]] : télescope couvert, même temps de pose. Elles retirent les pixels chauds et le signal propre du capteur.
- [[Világosképek]] : d’une surface éclairée uniformément. Elles effacent les poussières et les coins sombres.
- [[Bias]] : avec la pose la plus courte possible, télescope couvert. Utile surtout pour les flats.
Aucune n’est obligatoire, et les images du Seestar n’en ont généralement pas besoin.
## S’il manque une information
Les appareils photo n’enregistrent pas ce que tu as photographié, ni la focale d’un télescope. Si tu les indiques, le programme retrouve l’image dans le ciel, règle les couleurs sur de vraies étoiles et peut écrire les noms sur l’image.

# feldolgozas | Empilement | empiler drizzle sigma rejetée temps aligner
Le programme mesure les images, les aligne sur les étoiles, écarte les mauvaises et additionne les autres. C’est l’empilement. Quatre fois plus de lumière donne deux fois moins de bruit.
## Pourquoi une image a-t-elle été écartée ?
Le plus souvent à cause des nuages, du flou ou du bougé. Le tableau [[Képek egyenként]] indique la raison, et tu peux changer la décision : [[Kizárás]] ou [[Visszavétel]].
## Les réglages
Les valeurs par défaut conviennent à la plupart des images. Regarde ici si quelque chose ne te plaît pas :
- [[Drizzle 2×]] : additionne sur une grille plus fine. Il faut au moins 100 images.
- [[Legjobb képek aránya]] : utile si le ciel était changeant. Avec des images régulières, cela ne fait qu’augmenter le bruit.
- [[Alapos pixelszűrés]] : s’il reste une trace de satellite ou une tache.
- [[Érzékelő foltjainak levonása]] : retire le motif commun à de nombreuses images semblables.
- [[Üstökös mód]] : additionne séparément la comète en mouvement et les étoiles.
Après un changement, lance [[Újraszámolás]]. L’image actuelle est conservée en attendant.

## Des astéroïdes sur l’image

En bas de la page d’empilement, le bouton [[Kisbolygók keresése]] examine les images brutes et cherche ce qui a bougé entre les étoiles. Il peut trouver des objets invisibles sur l’image finale, où leur mouvement les étale.

- Il faut une série d’au moins 40 minutes dans la même nuit, plusieurs heures valent bien mieux.
- Le nom vient d’une liste publique, ce qui demande une connexion internet. Ton lieu d’observation n’est pas envoyé.
- Sans nom, ce n’est pas encore une découverte : le plus souvent, c’est un défaut d’image.
- Chaque objet trouvé a aussi sa vidéo, où on le voit se déplacer. [[Videó letöltése]] donne un fichier MP4, lisible sur les téléphones et les réseaux sociaux.

## Courbes de lumière

En bas de la page d’empilement, le bouton [[Csillagok fényének mérése]] mesure chaque étoile sur chaque image brute. Active ensuite [[Fénygörbe]] sur la page de retouche et clique sur n’importe quelle étoile de l’image.

- L’étoile est en haut, ses voisines en gris dessous. Si elles bougent de la même façon, c’est le ciel qui a changé, pas l’étoile.
- Les étoiles entourées de jaune ont vraiment varié. Il faut environ 6 % pour une étoile brillante, 12 à 30 % pour une plus faible.
- Une étoile saturée n’est pas mesurable. Pour une variable brillante, choisis une pose plus courte.
- Le bouton [[Táblázat mentése]] donne un fichier CSV que d’autres programmes savent ouvrir.

# stilus | Style et modèle | modèle départ galaxie nébuleuse amas recommandé
Ici, un seul clic règle toutes les étapes. Le programme choisit le modèle selon la cible. S’il s’est trompé, prends le bon sous [[Mi van a képen?]].
Les styles en dessous donnent une autre ambiance à la même image. Si tes propres réglages te plaisent, garde-les avec [[Saját stílus]].
Un style n’est qu’un point de départ : tu peux tout modifier dans les étapes. L’image empilée, elle, ne change jamais.

# hatter | Fond | dégradé gradient pollution lumineuse tache
![hatter] À gauche un ciel inégal, à droite égalisé.
- [[Átmenetek kiegyenlítése]] : retire la lumière des villes et les dégradés d’un coin à l’autre. [[Égbolthoz mérve]] sait grâce à un relevé du ciel quelle lumière faible est réelle, c’est donc plus sûr pour les nébuleuses.
- [[Egyszínű háttér]] : enlève aussi les taches restantes. Bien pour les galaxies. Prudence avec les nébuleuses, car la lueur la plus faible disparaît aussi.

# zaj | Réduction du bruit | grain bruit de couleur lisser
![zaj] À gauche sans réduction du bruit, à droite avec.
Elle agit seulement sur le calque sans étoiles, qui restent nettes.
- [[Zajszűrés]] : réduit le grain et les points colorés. 50–70% est un bon début.
- [[Halvány részek simítása]] : agit seulement sur les bords faibles des nébuleuses et des bras.
Si l’image prend un aspect plastique, baisse un peu. Un léger bruit paraît plus naturel qu’un détail effacé. Le meilleur remède contre le bruit, c’est plus de lumière.

# eles | Netteté | détail bande de poussière netteté
![eles] À gauche sans accentuation, à droite accentuée.
- [[Részletek]] : fait ressortir les bras et les filaments. Les étoiles ne sont pas touchées.
- [[Sötét porsávok mélyítése]] : rend les bandes sombres plus marquées.
Si le centre lumineux sature ou si des taches sombres apparaissent, baisse. Pour une image bruitée, réduis d’abord le bruit, puis accentue.

# csillagok | Étoiles | taille réduire rondes bougé halo
![csillag] À gauche les étoiles d’origine, à droite réduites.
Avec [[Külön nyújtott csillagok]], les étoiles ont leur propre calque et travailler la nébuleuse ne les fait pas grossir.
- [[Csillagok ereje]] : leur luminosité.
- [[Csillagok mérete]] : réduit les vraies étoiles. Leur lumière et leur couleur restent.
- [[Csillagok széle]] : à 20–30%, elles se fondent plus naturellement dans le ciel.
- [[Csillagok színe]] : du blanc au vif.
L’interrupteur [[Kerek csillagok]] les redessine d’après leur position, leur lumière et leur couleur mesurées. Cela sauve aussi des images bougées, mais c’est un dessin, il est donc indiqué dans la fiche de traitement.

# fenyek | Tons | histogramme point noir tons moyens hdr
![fenyek] À gauche par défaut, à droite zones faibles rehaussées et cœur maîtrisé.
- [[Halvány részek]] : fait ressortir les bras extérieurs et les bords des nébuleuses.
- [[Fényes magok visszafogása (HDR)]] : récupère les détails d’un centre trop lumineux.
- [[Háttér sötétsége]] : le ciel doit être gris très foncé, pas complètement noir. Un fond noir absolu avale les détails faibles.
Tu peux aussi déplacer les repères du graphique : à gauche le point noir, au milieu les tons moyens, à droite le point blanc.

# szinek | Couleurs | saturation balance des blancs vert double bande
![szinek] À gauche presque gris, à droite des couleurs vives.
- [[Színek]] : l’intensité des couleurs.
- [[Színhőmérséklet]] : plus froid ou plus chaud. Plus rapide : [[Fehér kijelölése a képen]], puis clique sur une étoile qui devrait être blanche.
- [[Színfoltok a galaxison]] : lisse les grandes taches vertes et rouges qui ne sont pas réelles.
- [[Kétsávos szűrő]] : avec un filtre LP ou un autre double bande, tu choisis ici une palette, par exemple façon Hubble.
Tout en bas, tu peux aussi renforcer ou atténuer chaque couleur séparément.

# kevero | Mixeur | calques hydrogène oxygène h-alpha superposition photoshop opacité
![kevero] À gauche sans mixage, à droite avec plus d’hydrogène.
Chaque ligne est un calque, son curseur en règle la force. Jusqu’à 100%, il agit comme l’opacité d’un calque en mode « Superposition » (Screen) dans Photoshop. Un clic sur la vignette ne montre que ce calque.
- Avec un filtre double bande, l’hydrogène et l’oxygène sont sur des calques séparés.
- Avec une caméra monochrome, chaque filtre est un calque.
- Avec [[+ Réteg hozzáadása]], tu apportes un calque d’un autre projet ou d’un fichier image. Il s’aligne tout seul sur les étoiles.
C’est ainsi qu’une galaxie gagne des pouponnières d’étoiles rouges : photographie-la aussi avec un filtre LP et ajoute son hydrogène. Le programme en retire la lumière ordinaire de la galaxie.

# vagas | Recadrage | cadre format bords
![vagas] À gauche l’image entière, à droite recadrée.
Tire les coins du cadre ou déplace-le par son centre. Tu peux choisir un format et des lignes de repère. Il vaut mieux couper les bords bruités, où peu d’images se recouvrent.
Le recadrage n’agit que sur l’image finale. Tu peux l’annuler à tout moment, rien n’est perdu.

# kivitel | Export : quel fichier pour quoi ? | télécharger jpg png tiff psd partager
- [[Kész kép, JPG]] : pour partager, petit fichier.
- [[Kész kép, PNG]] : sans perte, aussi pour l’impression.
- [[Feliratos kép]] : avec le nom des objets et les données de prise de vue.
- [[Kidolgozási adatlap]] : tous les réglages sur une image.
- [[Nagyított kép, PNG]] : taille doublée par un réseau de neurones.
- [[Kész kép, 16 bites TIFF]] et [[Photoshop, rétegekben]] : si tu continues ailleurs.
- [[Mesterkép]] : l’image empilée non développée en FITS, pour d’autres logiciels d’astronomie.

# halok | Réseaux de neurones | ia intelligence artificielle gpu carte graphique inventé
[[Neurális zajszűrő]], [[Neurális élesítő]] et [[Neurális csillagleszedő]] sont des calculs entraînés sur de nombreuses images. Le résultat est souvent plus beau qu’avec la méthode classique, mais **ils peuvent aussi dessiner des détails qui n’existent pas dans le ciel**. C’est pourquoi ils sont facultatifs et figurent dans la fiche de traitement.
Ils ont été créés pour ce programme et tournent sur ton ordinateur, sans internet. Avec une carte graphique, c’est bien plus rapide. Tu choisis sur quoi ils tournent dans [[Beállítások]].
Ne les utilise pas pour des mesures scientifiques : pour cela, il y a le fichier [[Mesterkép]].

# egbolt | Ciel, planificateur, statistiques | ce soir lune horizon plan
- [[Égbolt]] : tes projets dans le ciel, et quand ils sont visibles cette nuit.
- [[Tervező]] : quel projet photographier à quel moment ce soir, et quelles nouvelles cibles sont possibles. La Lune est prise en compte, mais pas les nuages.
- [[Statisztika]] : combien de lumière tu as récoltée, avec quoi et quand.
Tout cela demande ton lieu d’observation : [[Beállítások]], [[Észlelési helyek]]. Si tu as un fichier d’horizon, tu peux le charger, et les arbres et les maisons comptent aussi. Ton lieu reste sur ton ordinateur et n’apparaît sur aucune image téléchargée.

# beallitasok | Réglages | langue thème rouge dossier de travail lieu
- [[Megjelenés]] : sombre, clair ou rouge, qui préserve ta vision nocturne sur le terrain.
- [[Nyelv]] : hongrois, anglais, allemand, français ou espagnol.
- [[Neurális hálók futtatása]] : processeur ou carte graphique. Le mode automatique prend le plus rapide.
- [[Munkakönyvtár]] : où se trouvent tes projets. Si la place manque, mets-le sur un disque plus grand.
- [[Észlelési helyek]] : pour calculer ce qui est visible et quand.

# gond | Si quelque chose ne va pas | erreur lent vert noir saturé trace aide
## Beaucoup d’images ont été écartées
Regarde la raison dans le tableau [[Képek egyenként]]. Si le contrôle était trop strict, tu peux reprendre les images une par une.
## L’image est verdâtre ou a des couleurs étranges
Essaie [[Fehér kijelölése a képen]]. Quand le programme sait ce que tu as photographié, il trouve aussi mieux les couleurs tout seul.
## Taches ou dégradé dans le fond
Active [[Átmenetek kiegyenlítése]]. Les taches rondes et sombres de poussière ne partent qu’avec des flats.
## Le centre est saturé
Monte [[Fényes magok visszafogása (HDR)]] et baisse [[Részletek]].
## C’est lent
Les réseaux de neurones et les grandes images prennent du temps. Le premier calcul est le plus long, les suivants sont plus rapides. Pendant la retouche, l’aperçu suffit : la taille réelle n’est calculée qu’à l’enregistrement.
## Tu as trouvé un bug
[[Beállítások]], tout en bas [[Hiba jelentése]]. Le programme n’envoie jamais rien tout seul : c’est toi qui enregistres le rapport et le transmets.

# szotar | Glossaire | terme signification qu’est-ce que
- **Image brute :** une seule pose, non traitée.
- **Empilement :** de nombreuses images additionnées. C’est ce qui réduit le bruit.
- **Étirement :** rendre visibles les parties très sombres. Sans cela, une image empilée est presque noire.
- **Image linéaire :** les données avant étirement, où les nombres sont proportionnels à la lumière.
- **Rapport signal/bruit :** de combien la lumière dépasse le grain. Quatre fois plus de temps le double.
- **Drizzle :** addition sur une grille plus fine, grâce aux minuscules décalages entre les images.
- **Hα, OIII, SII :** la lumière de l’hydrogène, de l’oxygène et du soufre. Les nébuleuses brillent surtout ainsi.
- **Filtre double bande :** ne laisse passer que la lumière de l’hydrogène et de l’oxygène, et presque pas celle des villes. Sur le Seestar, c’est le filtre LP.
- **Magnitude :** l’éclat d’une étoile. Plus le nombre est grand, plus elle est faible.
