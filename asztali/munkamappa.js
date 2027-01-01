/* A munkakönyvtár: itt vannak a projektek, a stackek és az adatbázis. Alapból a program saját adatmappájában, de máshová is tehető,
   például egy nagyobb meghajtóra. Átvitelkor előbb másol, aztán ellenőriz, és csak a végén törli a régit, így félbeszakadva sem vész el semmi. */
const fs = require('fs'), path = require('path');

const DB = 'fitsfighter.db';
const read = file => { try { return JSON.parse(fs.readFileSync(file, 'utf8')).mappa || null; } catch { return null; } };
const write = (file, mappa) => { fs.writeFileSync(file + '.tmp', JSON.stringify({mappa})); fs.renameSync(file + '.tmp', file); };
const inside = (a, b) => { const r = path.relative(b, a); return !r || (!r.startsWith('..') && !path.isAbsolute(r)); };
const names = dir => { try { return fs.readdirSync(dir).filter(n => !['.DS_Store', 'desktop.ini', 'Thumbs.db'].includes(n)); } catch { return []; } };

// a kiválasztott mappából a tényleges munkakönyvtár: idegen fájlok közé nem szórja szét a sajátjait
function target(chosen) {
  const has = names(chosen);
  return !has.length || has.includes(DB) ? chosen : path.join(chosen, 'FITSFighter');
}

// minden fájl mérete, a mappához képesti útvonallal
function list(dir, base = dir, out = new Map()) {
  for (const e of fs.readdirSync(dir, {withFileTypes: true})) {
    const p = path.join(dir, e.name);
    if (e.isDirectory()) list(p, base, out);
    else if (e.isFile()) out.set(path.relative(base, p), fs.statSync(p).size);
  }
  return out;
}

const sum = files => [...files.values()].reduce((a, b) => a + b, 0);
const free = dir => { while (!fs.existsSync(dir) && path.dirname(dir) !== dir) dir = path.dirname(dir); try { const s = fs.statfsSync(dir); return s.bavail * s.bsize; } catch { return null; } };

// mi lenne, ha ezt a mappát használnánk
function plan(home, chosen) {
  const to = target(chosen), files = fs.existsSync(home) ? list(home) : new Map(), size = sum(files), room = free(to);
  let hiba = null;
  if (inside(to, home) || inside(home, to)) hiba = path.resolve(to) === path.resolve(home) ? 'ugyanaz' : 'egymasban';
  const van = fs.existsSync(path.join(to, DB));
  try { fs.mkdirSync(to, {recursive: true}); fs.accessSync(to, fs.constants.W_OK); } catch { hiba = hiba || 'nem_irhato'; }
  return {cel: to, van, meret: size, szabad: room, fer: room === null || room > size * 1.05 + 5e8, hiba};
}

async function move(home, to, tell = () => {}) {
  const files = list(home), all = sum(files) || 1, made = new Map();
  let done = 0;
  try {
    for (const [rel, size] of files) {
      const a = path.join(home, rel), b = path.join(to, rel);
      await fs.promises.mkdir(path.dirname(b), {recursive: true});
      await fs.promises.copyFile(a, b, fs.constants.COPYFILE_EXCL);  // idegen fájlt nem ír felül
      made.set(rel, size);
      const s = await fs.promises.stat(a);
      await fs.promises.utimes(b, s.atime, s.mtime);
      tell((done += size) / all);
    }
    const got = list(to);
    for (const [rel, size] of files) if (got.get(rel) !== size) throw new Error(`hiányos másolat: ${rel}`);
  } catch (e) {  // betelt vagy leválasztott meghajtó: a félkész másolat eltűnik, a régi hely érintetlen
    await clear(to, made).catch(() => {});
    throw e;
  }
  return files;
}

// a régi helyről csak azt törli, amit átmásolt
async function clear(home, files) {
  for (const rel of files.keys()) await fs.promises.rm(path.join(home, rel), {force: true});
  const dirs = [];
  (function walk(d) { for (const e of fs.readdirSync(d, {withFileTypes: true})) if (e.isDirectory()) { walk(path.join(d, e.name)); dirs.push(path.join(d, e.name)); } })(home);
  for (const d of dirs) await fs.promises.rmdir(d).catch(() => {});  // ami nem üres, marad
}

module.exports = {DB, read, write, target, plan, move, clear, free, inside};
