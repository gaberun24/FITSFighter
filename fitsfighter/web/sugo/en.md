@udv | Welcome to FITSFighter!
I will walk you through one image, from raw frames to the finished picture. You do not need your own photos: I will draw a galaxy and we will try everything on that.

@kepek | These are the raw frames
Two evenings, 16 frames of a drawn galaxy. Your own projects work the same way: drop in a whole folder and the program sorts it by date.

@kalib | Darks and flats
If you took any, they go here. They are optional, and this sample has none. The help explains what they are for.

@indit | Start stacking
The program aligns the frames and adds them together. This is how the noise fades and the spiral arms appear.

@fut | Working on it
The sample takes about half a minute, your own images can take minutes to hours. One frame was covered by cloud: it is left out automatically.

@lepesek | This is where you develop the image
The steps are at the bottom, go from left to right. Each thumbnail shows the image up to that step. You can go back at any time.

@sablon | Begin with the template
The program looked at what is in the image and prepared a starting point. Click it and watch the image.

@zaj | One step, a few sliders
Move the [[Zajszűrés]] slider. What you really need is in front, the rest is under [[További beállítások]]. The switch turns the whole step on or off.

@csillag | The stars are on their own layer
That is why working on the nebula does not bloat them. Try the [[Csillagok mérete]] slider.

@elotte | Where did you start?
The [[Előtte–utána]] button puts the starting image next to the result. You can drag the divider. If you do not like something, the arrow buttons undo it.

@ment | Save it
[[Mentés]] also renders the image at full size. If you add another night to the project later, it will use these settings too.

@kivitel | Take your image with you
JPG is good for sharing, TIFF or the Photoshop file for further editing. Each one says what it is for.

@vege | That was it!
Now it is your turn. You can open the help at any time with the question mark at the top, and it always opens at the part you are working on.

# kezdes | Quick start | first steps beginner tutorial
One image in four steps:
1. **Images:** on the [[Munkáim]] page choose [[Új projekt]] and drop in your raw frames.
2. **Stacking:** [[Feldolgozás indítása]]. From here it runs by itself. If you quit meanwhile, it carries on the next time you start the program.
3. **Developing:** pick the template, then refine step by step from left to right.
4. **Export:** download the image in the format you need.
![stack] Left: a single raw frame. Right: 15 frames stacked.
The program never touches your raw frames: it only reads them and they stay where they are.
## Good to know
- Zoom the image with the mouse wheel and drag to move it.
- Undo: Ctrl+Z, on a Mac ⌘Z. Redo: the same with Shift.
- Rest the pointer on a slider to get a short explanation.

# kepek | Images and gear | fits nef raw dark flat bias folder calibration add
Drop in the images or a whole folder. It can hold several nights: the program sorts them by date and type. You can add a new night later, even years from now: [[+ Új észlelés]].
## What can it open?
- FITS images, for example from a Seestar or an astronomy camera
- raw photos from cameras: NEF, CR2, CR3, ARW, DNG, RAF, ORF and others
- a finished stack in a FITS or TIFF file: you can develop it straight away
## Calibration frames
- [[Sötétképek]]: with the telescope covered, at the same exposure time. They remove hot pixels and the sensor’s own signal.
- [[Világosképek]]: of an evenly lit surface. They remove dust spots and dark corners.
- [[Bias]]: at the shortest possible exposure, covered. Mostly needed for the flats.
None of them is required, and Seestar images usually do not need them.
## If something is missing
Cameras do not record what you photographed, nor the focal length of a telescope. If you enter these, the program finds the image on the sky, matches the colors to real stars and can label the objects.

# feldolgozas | Stacking | stack drizzle sigma rejected time align
The program measures the frames, aligns them by their stars, leaves out the bad ones and adds up the rest. This is stacking. Four times the light gives half the noise.
## Why was a frame left out?
The usual reasons are cloud, poor focus or movement. The [[Képek egyenként]] table shows the reason, and you can change the decision: [[Kizárás]] or [[Visszavétel]].
## The settings
The defaults suit most images. Look at these if you are not happy with the result:
- [[Drizzle 2×]]: stacks onto a finer grid. Needs at least 100 frames.
- [[Legjobb képek aránya]]: helps when the sky was changeable. With even frames it only adds noise.
- [[Alapos pixelszűrés]]: if a satellite trail or a blotch is left in the image.
- [[Érzékelő foltjainak levonása]]: removes the pattern shared by many similar frames.
- [[Üstökös mód]]: stacks the moving comet and the stars separately.
After a change, start it with [[Újraszámolás]]. The current image stays until the new one is ready.

## Asteroids in the image

At the bottom of the stacking page the [[Kisbolygók keresése]] button searches the raw images for anything that moved among the stars. It can find objects you cannot see in the finished image, where their motion smears them out.

- It needs a series of at least 40 minutes in one night, several hours are much better.
- The name comes from a public list, which needs an internet connection. Your observing site is not sent.
- No name does not mean a discovery: most of the time it is an image defect.
- You also get a video of each find that shows it moving. [[Videó letöltése]] gives you an MP4 file that phones and social media can play.

## Light curves

At the bottom of the stacking page the [[Csillagok fényének mérése]] button measures every star in every raw image. Then turn on [[Fénygörbe]] on the editing page and click any star in the image.

- The star is at the top, its neighbours below in grey. If they move the same way, the sky changed, not the star.
- Stars with a yellow circle really changed. This takes about 6% for bright stars and 12-30% for fainter ones.
- A burnt-out star cannot be measured. To measure a bright variable star, use a shorter exposure.
- The [[Táblázat mentése]] button gives you a CSV file that other programs can open.

# stilus | Style and template | template start galaxy nebula cluster recommended
One click here sets all the steps. The program picks the template to match the target. If it guessed wrong, choose the right one under [[Mi van a képen?]].
The styles below give the same image a different mood. If you like your own settings, keep them with [[Saját stílus]].
A style is only a starting point: you can change everything in the steps. The stacked image itself never changes.

# hatter | Background | gradient light pollution blotch
![hatter] Left: uneven sky. Right: evened out.
- [[Átmenetek kiegyenlítése]]: removes city light and gradients that run from corner to corner. [[Égbolthoz mérve]] uses a sky survey to know which faint light is real, so it is safer with nebulae.
- [[Egyszínű háttér]]: removes the remaining blotches too. Good for galaxies. Be careful with nebulae, because it also takes away the faintest glow.

# zaj | Noise reduction | grain color noise smooth
![zaj] Left: without noise reduction. Right: with it.
It works only on the layer without stars, so the stars stay sharp.
- [[Zajszűrés]]: reduces grain and colored specks. 50–70% is a good start.
- [[Halvány részek simítása]]: works only on the faint edges of nebulae and arms.
If the image starts to look like plastic, turn it down. A little noise looks more natural than blurred detail. The best noise reduction is more light.

# eles | Sharpening | detail dust lane sharpness
![eles] Left: without sharpening. Right: sharpened.
- [[Részletek]]: brings out arms and filaments. It leaves the stars alone.
- [[Sötét porsávok mélyítése]]: makes the dark lanes more distinct.
If the bright center burns out or dark spots appear, turn it down. With a noisy image, reduce the noise first and sharpen after that.

# csillagok | Stars | size reduce round trailed halo
![csillag] Left: the original stars. Right: made smaller.
With [[Külön nyújtott csillagok]] the stars get their own layer, and working on the nebula does not bloat them.
- [[Csillagok ereje]]: how bright they are.
- [[Csillagok mérete]]: shrinks the real stars. Their light and color stay.
- [[Csillagok széle]]: at 20–30% they blend into the sky more naturally.
- [[Csillagok színe]]: from white to vivid.
The [[Kerek csillagok]] switch redraws them from their measured position, light and color. It can rescue trailed frames too, but this is a drawing, so it is listed in the processing report.

# fenyek | Tones | histogram black point midtones hdr
![fenyek] Left: default. Right: faint parts lifted and the core tamed.
- [[Halvány részek]]: brings out the outer arms and the edges of nebulae.
- [[Fényes magok visszafogása (HDR)]]: restores detail in a center that is too bright.
- [[Háttér sötétsége]]: keep the sky very dark gray, not completely black. A pitch-black background swallows faint detail.
You can also drag the markers on the graph: the black point on the left, midtones in the middle, the white point on the right.

# szinek | Colors | saturation white balance green dual-band
![szinek] Left: almost gray. Right: vivid.
- [[Színek]]: how vivid the image is.
- [[Színhőmérséklet]]: cooler or warmer. [[Fehér kijelölése a képen]] is a quicker way: click a star that should be white.
- [[Színfoltok a galaxison]]: smooths out large green and red blotches that are not real.
- [[Kétsávos szűrő]]: with an LP or other dual-band filter you can choose a palette here, such as a Hubble-like one.
Individual colors can be boosted or reduced too, at the very bottom.

# kevero | Mixer | layers hydrogen oxygen h-alpha screen photoshop opacity
![kevero] Left: without mixing. Right: stronger hydrogen.
Each row is a layer and its slider is the strength. Up to 100% it works like the opacity of a Screen layer in Photoshop. Click a thumbnail to see only that layer.
- With a dual-band filter, hydrogen and oxygen are on separate layers.
- With a mono camera, each filter is its own layer.
- With [[+ Réteg hozzáadása]] you can bring in a layer from another project or an image file. It is aligned by the stars automatically.
This is how a galaxy gets red star-forming regions: photograph it through an LP filter as well and add its hydrogen. The program subtracts the galaxy’s ordinary light from it.

# vagas | Crop | frame aspect ratio edges
![vagas] Left: the full image. Right: cropped.
Drag the corners of the frame or move it by its center. You can choose an aspect ratio and guide lines. It is worth cutting off the noisy edges where only a few frames overlap.
The crop affects only the finished image. You can undo it at any time, nothing is lost.

# kivitel | Export: which file is for what? | download jpg png tiff psd share
- [[Kész kép, JPG]]: for sharing, a small file.
- [[Kész kép, PNG]]: lossless, also good for printing.
- [[Feliratos kép]]: with object names and capture data.
- [[Kidolgozási adatlap]]: every setting in one picture.
- [[Nagyított kép, PNG]]: twice the size, using a neural network.
- [[Kész kép, 16 bites TIFF]] and [[Photoshop, rétegekben]]: if you continue in another program.
- [[Mesterkép]]: the stacked but undeveloped image in FITS, for other astronomy software.

# halok | Neural networks | ai artificial intelligence gpu graphics card invented
[[Neurális zajszűrő]], [[Neurális élesítő]] and [[Neurális csillagleszedő]] are calculations trained on many images. They usually give a nicer result than the classic method, but **they can also draw detail that is not in the sky**. That is why they are optional and are listed in the processing report.
They were made for this program and run on your own computer, without the internet. A graphics card makes them much faster. You can choose what they run on under [[Beállítások]].
Do not use them for scientific measurements: that is what the [[Mesterkép]] is for.

# egbolt | Sky, planner, statistics | tonight moon horizon plan
- [[Égbolt]]: your projects on the sky, and when they are visible tonight.
- [[Tervező]]: which project is worth photographing at what time tonight, and which new targets are possible. It takes the Moon into account, but it does not know about clouds.
- [[Statisztika]]: how much light you have collected, with what and when.
All of these need your observing site: [[Beállítások]], [[Észlelési helyek]]. If you have a horizon file, you can load it, and trees and houses are taken into account too. Your location stays on your computer and never appears in a downloaded image.

# beallitasok | Settings | language theme red work folder site
- [[Megjelenés]]: dark, light, or red, which protects your night vision in the field.
- [[Nyelv]]: Hungarian, English, German, French or Spanish.
- [[Neurális hálók futtatása]]: processor or graphics card. Automatic picks the faster one.
- [[Munkakönyvtár]]: where your projects are kept. If you are short of space, move it to a larger drive.
- [[Észlelési helyek]]: used to work out what is visible and when.

# gond | If something is wrong | error slow green black burnt out trail help
## Many frames were left out
Look up the reason in the [[Képek egyenként]] table. If the check was simply too strict, you can restore frames one by one.
## The image looks green or oddly colored
Try [[Fehér kijelölése a képen]]. If the program knows what you photographed, it also gets the colors right more often by itself.
## Blotches or gradients in the background
Turn on [[Átmenetek kiegyenlítése]]. Round, dark dust spots can only be removed with flats.
## The center is burnt out
Turn up [[Fényes magok visszafogása (HDR)]] and turn down [[Részletek]].
## It is slow
Neural networks and large images take the time. The first calculation is the longest, later ones are quicker. While editing, the preview is enough, full size is only rendered when you save.
## You found a bug
[[Beállítások]], at the very bottom [[Hiba jelentése]]. The program never sends anything by itself: you save the report and you pass it on.

# szotar | Glossary | term meaning what is
- **Raw frame:** a single, unprocessed exposure.
- **Stack:** many frames added together. This is what reduces the noise.
- **Stretching:** making very dark parts visible. Without it a stacked image looks almost black.
- **Linear image:** the data before stretching, where the numbers are proportional to the light.
- **Signal-to-noise:** how much stronger the light is than the grain. Four times the exposure doubles it.
- **Drizzle:** stacking onto a finer grid, using the tiny shifts between frames.
- **Hα, OIII, SII:** the light of hydrogen, oxygen and sulfur. Nebulae shine mostly in these.
- **Dual-band filter:** lets through only the light of hydrogen and oxygen, and hardly any city light. On the Seestar this is the LP filter.
- **Magnitude:** the brightness of a star. The higher the number, the fainter it is.
