@udv | ¡Bienvenido a FITSFighter!
Te guío con una imagen, desde las tomas originales hasta la foto final. No necesitas fotos propias: dibujo una galaxia y lo probamos todo con ella.

@kepek | Estas son las tomas originales
Dos noches, 16 imágenes de una galaxia dibujada. En tu propio proyecto es igual: suelta una carpeta entera y el programa la ordena por fecha.

@kalib | Darks y flats
Si los hiciste, van aquí. Son opcionales y este ejemplo no tiene. La ayuda explica para qué sirven.

@indit | Inicia el apilado
El programa alinea las imágenes y las suma. Así desaparece el ruido y salen a la luz los brazos de la galaxia.

@fut | Trabajando
El ejemplo tarda medio minuto más o menos; tus imágenes, de minutos a horas. Una de las tomas estaba tapada por una nube: se descarta sola.

@lepesek | Aquí se revela la imagen
Los pasos están abajo, avanza de izquierda a derecha. Cada miniatura muestra la foto hasta ese paso. Puedes volver atrás cuando quieras.

@sablon | Empieza por la plantilla
El programa ha mirado qué hay en la imagen y ha preparado un punto de partida. Haz clic y observa la imagen.

@zaj | Un paso, pocos controles
Mueve el control [[Zajszűrés]]. Lo importante está delante y el resto en [[További beállítások]]. Con el interruptor activas o desactivas todo el paso.

@csillag | Las estrellas están en su propia capa
Por eso no engordan al trabajar la nebulosa. Prueba el control [[Csillagok mérete]].

@elotte | ¿De dónde partiste?
El botón [[Előtte–utána]] pone la imagen inicial junto al resultado. Puedes arrastrar el límite. Si algo no te gusta, las flechas lo deshacen.

@ment | Guárdalo
[[Mentés]] también calcula la imagen a tamaño completo. Si más adelante añades otra noche al proyecto, usará los mismos ajustes.

@kivitel | Llévate tu imagen
JPG va bien para compartir; TIFF o el archivo de Photoshop, para seguir editando. Debajo de cada uno pone para qué sirve.

@vege | ¡Eso es todo!
Ahora te toca con tu propia imagen. La ayuda se abre cuando quieras con el signo de interrogación de arriba, y siempre por la parte en la que estás.

# kezdes | Inicio rápido | primeros pasos principiante tutorial
Una imagen en cuatro pasos:
1. **Imágenes:** en la página [[Munkáim]] elige [[Új projekt]] y suelta tus tomas originales.
2. **Apilado:** [[Feldolgozás indítása]]. A partir de ahí va solo. Si sales mientras tanto, continúa la próxima vez que abras el programa.
3. **Revelado:** elige la plantilla y afina paso a paso, de izquierda a derecha.
4. **Exportar:** descarga la imagen en el formato que necesites.
![stack] A la izquierda una sola toma, a la derecha 15 tomas apiladas.
El programa nunca modifica tus tomas originales: solo las lee y se quedan en su sitio.
## Conviene saberlo
- Con la rueda del ratón amplías la imagen y arrastrando la mueves.
- Deshacer: Ctrl+Z, en Mac ⌘Z. Rehacer: lo mismo con Mayús.
- Deja el puntero sobre un control para ver una breve explicación.

# kepek | Imágenes y equipo | fits nef raw dark flat bias carpeta calibración añadir
Suelta las imágenes o la carpeta entera. Puede contener varias noches: el programa las ordena por fecha y tipo. Puedes añadir una noche nueva más adelante, incluso años después: [[+ Új észlelés]].
## ¿Qué puede abrir?
- imágenes FITS, por ejemplo de un Seestar o de una cámara astronómica
- fotos originales de cámaras: NEF, CR2, CR3, ARW, DNG, RAF, ORF y otras
- un apilado ya hecho en FITS o TIFF: puedes revelarlo enseguida
## Imágenes de calibración
- [[Sötétképek]]: con el telescopio tapado y la misma exposición. Quitan los píxeles calientes y la señal propia del sensor.
- [[Világosképek]]: de una superficie iluminada por igual. Quitan las motas de polvo y las esquinas oscuras.
- [[Bias]]: con la exposición más corta posible, tapado. Hace falta sobre todo para los flats.
Ninguna es obligatoria, y las imágenes del Seestar normalmente no las necesitan.
## Si falta algún dato
Las cámaras no guardan qué has fotografiado, ni la distancia focal de un telescopio. Si los indicas, el programa encuentra la imagen en el cielo, ajusta los colores a estrellas reales y puede poner los nombres en la imagen.

# feldolgozas | Apilado | apilar drizzle sigma descartada tiempo alinear
El programa mide las imágenes, las alinea por las estrellas, descarta las malas y suma las demás. Eso es el apilado. Cuatro veces más luz da la mitad de ruido.
## ¿Por qué se descartó una imagen?
Casi siempre por nubes, desenfoque o movimiento. En la tabla [[Képek egyenként]] ves el motivo y puedes cambiar la decisión: [[Kizárás]] o [[Visszavétel]].
## Los ajustes
Los valores por defecto sirven para la mayoría de las imágenes. Mira esto si algo no te gusta:
- [[Drizzle 2×]]: suma en una cuadrícula más fina. Hacen falta al menos 100 imágenes.
- [[Legjobb képek aránya]]: ayuda si el cielo fue cambiante. Con imágenes uniformes solo aumenta el ruido.
- [[Alapos pixelszűrés]]: si quedó un rastro de satélite o una mancha.
- [[Érzékelő foltjainak levonása]]: quita el patrón común de muchas imágenes iguales.
- [[Üstökös mód]]: suma por separado el cometa en movimiento y las estrellas.
Tras un cambio, inícialo con [[Újraszámolás]]. La imagen actual se conserva mientras tanto.

## Asteroides en la imagen

Al final de la página de apilado, el botón [[Kisbolygók keresése]] revisa las imágenes originales en busca de algo que se moviera entre las estrellas. Puede encontrar objetos que no se ven en la imagen final, donde su movimiento los difumina.

- Hace falta una serie de al menos 40 minutos en una misma noche; varias horas es mucho mejor.
- El nombre sale de una lista pública, para lo que hace falta internet. Tu lugar de observación no se envía.
- Sin nombre todavía no es un descubrimiento: casi siempre es un defecto de la imagen.
- De cada hallazgo se crea también un vídeo en el que se ve cómo se mueve. [[Videó letöltése]] da un archivo MP4 que se puede ver en el móvil y en las redes sociales.

## Curvas de luz

Al final de la página de apilado, el botón [[Csillagok fényének mérése]] mide cada estrella en cada imagen original. Después activa [[Fénygörbe]] en la página de edición y haz clic en cualquier estrella de la imagen.

- Arriba está la estrella y debajo, en gris, sus vecinas. Si se mueven igual, cambió el cielo, no la estrella.
- Las estrellas con un círculo amarillo cambiaron de verdad. Hace falta cerca de un 6 % en las brillantes y un 12-30 % en las débiles.
- Una estrella quemada no se puede medir. Para medir una variable brillante, usa una exposición más corta.
- El botón [[Táblázat mentése]] da un archivo CSV que otros programas pueden abrir.

# stilus | Estilo y plantilla | plantilla inicio galaxia nebulosa cúmulo recomendado
Aquí un solo clic ajusta todos los pasos. El programa elige la plantilla según el objeto. Si se equivocó, elige la correcta en [[Mi van a képen?]].
Los estilos de abajo dan otro ambiente a la misma imagen. Si te gustan tus propios ajustes, guárdalos con [[Saját stílus]].
Un estilo es solo el punto de partida: puedes cambiarlo todo en los pasos. La imagen apilada no cambia nunca.

# hatter | Fondo | degradado gradiente contaminación lumínica mancha
![hatter] A la izquierda un cielo desigual, a la derecha igualado.
- [[Átmenetek kiegyenlítése]]: quita la luz de la ciudad y los degradados de una esquina a otra. [[Égbolthoz mérve]] sabe por un atlas del cielo qué luz débil es real, así que es más seguro con nebulosas.
- [[Egyszínű háttér]]: elimina también las manchas que quedan. Bueno para galaxias. Cuidado con las nebulosas, porque también se lleva el resplandor más débil.

# zaj | Reducción de ruido | grano ruido de color suavizar
![zaj] A la izquierda sin reducción de ruido, a la derecha con ella.
Solo actúa en la capa sin estrellas, así que las estrellas siguen nítidas.
- [[Zajszűrés]]: reduce el grano y los puntos de color. 50–70% es un buen comienzo.
- [[Halvány részek simítása]]: actúa solo en los bordes débiles de nebulosas y brazos.
Si la imagen parece de plástico, baja un poco. Algo de ruido resulta más natural que un detalle borrado. La mejor reducción de ruido es más luz.

# eles | Enfoque | detalle banda de polvo nitidez
![eles] A la izquierda sin enfocar, a la derecha enfocada.
- [[Részletek]]: resalta los brazos y los filamentos. No toca las estrellas.
- [[Sötét porsávok mélyítése]]: hace más marcadas las bandas oscuras.
Si el centro brillante se quema o aparecen manchas oscuras, bájalo. Con una imagen ruidosa, primero reduce el ruido y después enfoca.

# csillagok | Estrellas | tamaño reducir redondas movidas halo
![csillag] A la izquierda las estrellas originales, a la derecha más pequeñas.
Con [[Külön nyújtott csillagok]] las estrellas tienen su propia capa y no engordan al trabajar la nebulosa.
- [[Csillagok ereje]]: lo brillantes que son.
- [[Csillagok mérete]]: encoge las estrellas reales. Su luz y su color se mantienen.
- [[Csillagok széle]]: con 20–30% se funden con el cielo de forma más natural.
- [[Csillagok színe]]: del blanco al intenso.
El interruptor [[Kerek csillagok]] las vuelve a dibujar según su posición, luz y color medidos. También arregla imágenes movidas, pero es un dibujo, por eso figura en la ficha de procesado.

# fenyek | Tonos | histograma punto negro medios tonos hdr
![fenyek] A la izquierda por defecto, a la derecha con las zonas débiles realzadas y el núcleo contenido.
- [[Halvány részek]]: resalta los brazos exteriores y los bordes de las nebulosas.
- [[Fényes magok visszafogása (HDR)]]: recupera el detalle de un centro demasiado brillante.
- [[Háttér sötétsége]]: el cielo debe ser gris muy oscuro, no del todo negro. Un fondo negro absoluto se traga los detalles débiles.
También puedes arrastrar las marcas del gráfico: a la izquierda el punto negro, en el centro los medios tonos, a la derecha el punto blanco.

# szinek | Colores | saturación balance de blancos verde doble banda
![szinek] A la izquierda casi gris, a la derecha con colores vivos.
- [[Színek]]: lo intensa que es la imagen.
- [[Színhőmérséklet]]: más fría o más cálida. Más rápido: [[Fehér kijelölése a képen]] y haz clic en una estrella que deba ser blanca.
- [[Színfoltok a galaxison]]: suaviza las manchas verdes y rojas grandes que no son reales.
- [[Kétsávos szűrő]]: con un filtro LP u otro de doble banda eliges aquí una paleta, por ejemplo de estilo Hubble.
Abajo del todo también puedes reforzar o atenuar cada color por separado.

# kevero | Mezclador | capas hidrógeno oxígeno h-alfa trama photoshop opacidad
![kevero] A la izquierda sin mezclar, a la derecha con más hidrógeno.
Cada fila es una capa y su control, la intensidad. Hasta el 100% funciona como la opacidad de una capa en modo Trama (Screen) en Photoshop. Un clic en la miniatura muestra solo esa capa.
- Con un filtro de doble banda, el hidrógeno y el oxígeno están en capas separadas.
- Con una cámara monocromo, cada filtro es una capa.
- Con [[+ Réteg hozzáadása]] traes una capa de otro proyecto o de un archivo de imagen. Se alinea sola por las estrellas.
Así una galaxia consigue regiones rojas de formación estelar: fotografíala también con filtro LP y añade su hidrógeno. El programa le resta la luz normal de la galaxia.

# vagas | Recorte | marco proporción bordes
![vagas] A la izquierda la imagen completa, a la derecha recortada.
Arrastra las esquinas del marco o muévelo por el centro. Puedes elegir proporción y líneas de guía. Conviene cortar los bordes ruidosos, donde se superponen pocas imágenes.
El recorte solo afecta a la imagen final. Puedes deshacerlo cuando quieras, no se pierde nada.

# kivitel | Exportar: ¿qué archivo para qué? | descargar jpg png tiff psd compartir
- [[Kész kép, JPG]]: para compartir, archivo pequeño.
- [[Kész kép, PNG]]: sin pérdida, también para imprimir.
- [[Feliratos kép]]: con los nombres de los objetos y los datos de la toma.
- [[Kidolgozási adatlap]]: todos los ajustes en una imagen.
- [[Nagyított kép, PNG]]: el doble de tamaño con una red neuronal.
- [[Kész kép, 16 bites TIFF]] y [[Photoshop, rétegekben]]: si sigues en otro programa.
- [[Mesterkép]]: la imagen apilada sin revelar en FITS, para otros programas de astronomía.

# halok | Redes neuronales | ia inteligencia artificial gpu tarjeta gráfica inventado
[[Neurális zajszűrő]], [[Neurális élesítő]] y [[Neurális csillagleszedő]] son cálculos entrenados con muchas imágenes. Suelen dar un resultado más bonito que el método clásico, pero **también pueden dibujar detalles que no existen en el cielo**. Por eso son opcionales y figuran en la ficha de procesado.
Se hicieron para este programa y funcionan en tu ordenador, sin internet. Con una tarjeta gráfica van mucho más rápido. En [[Beállítások]] eliges dónde se ejecutan.
No las uses para mediciones científicas: para eso está el archivo [[Mesterkép]].

# egbolt | Cielo, planificador, estadísticas | esta noche luna horizonte plan
- [[Égbolt]]: tus proyectos en el cielo y cuándo se ven esta noche.
- [[Tervező]]: qué proyecto conviene fotografiar a qué hora esta noche y qué objetos nuevos son posibles. Tiene en cuenta la Luna, pero no sabe nada de las nubes.
- [[Statisztika]]: cuánta luz has reunido, con qué y cuándo.
Para todo esto hace falta tu lugar de observación: [[Beállítások]], [[Észlelési helyek]]. Si tienes un archivo de horizonte, también puedes cargarlo y se tendrán en cuenta árboles y casas. Tu lugar se queda en tu ordenador y no aparece en ninguna imagen descargada.

# beallitasok | Ajustes | idioma tema rojo carpeta de trabajo lugar
- [[Megjelenés]]: oscuro, claro o rojo, que protege tu visión nocturna en el campo.
- [[Nyelv]]: húngaro, inglés, alemán, francés o español.
- [[Neurális hálók futtatása]]: procesador o tarjeta gráfica. El modo automático elige lo más rápido.
- [[Munkakönyvtár]]: dónde están tus proyectos. Si falta espacio, ponla en un disco más grande.
- [[Észlelési helyek]]: para calcular qué se ve y cuándo.

# gond | Si algo no va bien | error lento verde negro quemado rastro ayuda
## Se descartaron muchas imágenes
Mira el motivo en la tabla [[Képek egyenként]]. Si el control fue demasiado estricto, puedes recuperar las imágenes una a una.
## La imagen sale verdosa o con colores raros
Prueba [[Fehér kijelölése a képen]]. Si el programa sabe qué has fotografiado, también acierta mejor los colores por sí solo.
## Manchas o degradado en el fondo
Activa [[Átmenetek kiegyenlítése]]. Las motas redondas y oscuras de polvo solo se quitan con flats.
## El centro está quemado
Sube [[Fényes magok visszafogása (HDR)]] y baja [[Részletek]].
## Va lento
Las redes neuronales y las imágenes grandes necesitan tiempo. El primer cálculo es el más largo, los siguientes van más rápido. Mientras editas basta la vista previa, el tamaño completo solo se calcula al guardar.
## Has encontrado un fallo
[[Beállítások]], abajo del todo [[Hiba jelentése]]. El programa nunca envía nada por sí solo: tú guardas el informe y tú lo entregas.

# szotar | Glosario | término significado qué es
- **Toma original:** una sola exposición sin procesar.
- **Apilado:** muchas imágenes sumadas. Es lo que reduce el ruido.
- **Estirado:** hacer visibles las partes muy oscuras. Sin esto, una imagen apilada es casi negra.
- **Imagen lineal:** los datos antes de estirar, donde los números son proporcionales a la luz.
- **Relación señal/ruido:** cuánto supera la luz al grano. Cuatro veces más tiempo la duplica.
- **Drizzle:** suma en una cuadrícula más fina, aprovechando los pequeños desplazamientos entre imágenes.
- **Hα, OIII, SII:** la luz del hidrógeno, el oxígeno y el azufre. Las nebulosas brillan sobre todo con ella.
- **Filtro de doble banda:** deja pasar solo la luz del hidrógeno y del oxígeno, y casi nada de la luz de la ciudad. En el Seestar es el filtro LP.
- **Magnitud:** el brillo de una estrella. Cuanto mayor es el número, más débil es.
