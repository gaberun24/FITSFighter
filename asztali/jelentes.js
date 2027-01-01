/* Hibajelentés arra az esetre, ha a motor el sem indul: ilyenkor a felület saját hibajelentője még nem érhető el. */
const os = require('os');

// az indítás előtti üzenetek; a többi szöveg a felületen, a nyelvi fájlokban van
const TEXTS = {hu: ['A FITSFighter nem tudott elindulni.', 'Bezárás', 'Hibajelentés mentése…', 'Mentsd el a jelentést, és add oda annak, akitől a programot kaptad. A mappáid és a felhasználóneved nincs benne.', 'A munkakönyvtárat nem sikerült átvinni. A projektjeid a régi helyen érintetlenek.', 'A munkakönyvtár nem érhető el. Ha külső meghajtón van, csatlakoztasd.', 'Újra', 'Indítás az alap mappával'],
  en: ['FITSFighter could not start.', 'Close', 'Save problem report…', 'Save the report and give it to the person you got the program from. Your folders and user name are not included.', 'The work folder could not be moved. Your projects are untouched in the old place.', 'The work folder is not available. If it is on an external drive, connect it.', 'Try again', 'Start with the default folder'],
  de: ['FITSFighter konnte nicht starten.', 'Schließen', 'Fehlerbericht speichern…', 'Speichere den Bericht und gib ihn der Person, von der du das Programm hast. Deine Ordner und dein Benutzername sind nicht enthalten.', 'Der Arbeitsordner konnte nicht verschoben werden. Deine Projekte liegen unverändert am alten Ort.', 'Der Arbeitsordner ist nicht erreichbar. Falls er auf einem externen Laufwerk liegt, schließe es an.', 'Erneut versuchen', 'Mit dem Standardordner starten'],
  fr: ['FITSFighter n’a pas pu démarrer.', 'Fermer', 'Enregistrer un rapport…', 'Enregistre le rapport et donne-le à la personne qui t’a fourni le programme. Tes dossiers et ton nom d’utilisateur n’y figurent pas.', 'Le dossier de travail n’a pas pu être déplacé. Tes projets sont intacts à l’ancien emplacement.', 'Le dossier de travail est inaccessible. S’il est sur un disque externe, branche-le.', 'Réessayer', 'Démarrer avec le dossier par défaut'],
  es: ['FITSFighter no pudo iniciarse.', 'Cerrar', 'Guardar informe…', 'Guarda el informe y dáselo a quien te dio el programa. No incluye tus carpetas ni tu nombre de usuario.', 'No se pudo mover la carpeta de trabajo. Tus proyectos siguen intactos en el lugar anterior.', 'La carpeta de trabajo no está disponible. Si está en un disco externo, conéctalo.', 'Reintentar', 'Iniciar con la carpeta predeterminada']};
// a felhasználóra utaló részek nélkül: teljes útvonalból csak a program saját fájljai maradnak
const clean = s => {
  const user = os.userInfo().username, keep = p => { const q = p.replace(/\\/g, '/'), i = Math.max(q.lastIndexOf('/site-packages/'), q.lastIndexOf('/python3.'), q.lastIndexOf('/fitsfighter/')); return i >= 0 && /\.(py|pyd|so|dll|dylib)$/.test(q) ? '…' + q.slice(i) : '<mappa>/<fájl>'; };
  s = s.replace(/(['"])((?:[A-Za-z]:)?[\\/]{1,2}[^'"\n]+)\1/g, (m, a, p) => a + keep(p) + a).split(os.homedir()).join('<mappa>').replace(/(?<![\w.:/\\<…])(?:[A-Za-z]:[\\/]|\/)(?:[^\s\\/:'"<>|,;()]+[\\/])+[^\s\\/:'"<>|,;()]*/g, keep);
  return user.length > 2 && user !== 'root' ? s.split(user).join('<felhasználó>').split(os.hostname()).join('<gép>') : s;
};

const startReport = (version, text, tail) => clean([`FITSFighter ${version}, ${new Date().toISOString()}`, `${os.type()} ${os.release()} ${process.arch}, ${os.cpus().length} mag, ${(os.totalmem() / 1e9).toFixed(1)} GB`, text,
  ...['web.log', 'feldolgozo.log'].map(f => `== ${f}\n${tail(f, 6000)}`)].join('\n\n'));

module.exports = {TEXTS, clean, startReport};
