// node tests/munkamappa.js: a munkakönyvtár átvitele; a pytest is ezt futtatja
const assert = require('assert'), fs = require('fs'), os = require('os'), path = require('path');
const m = require('../asztali/munkamappa.js');
(async () => {
  const base = fs.mkdtempSync(path.join(os.tmpdir(), 'ff-munka-')), home = path.join(base, 'regi'), put = (p, t) => { fs.mkdirSync(path.dirname(p), {recursive: true}); fs.writeFileSync(p, t); };
  put(path.join(home, m.DB), 'adatbázis'); put(path.join(home, 'stack', 'm-51', 'mester.fit'), 'x'.repeat(5000)); put(path.join(home, 'elonezet', 'm-51', 'kep.jpg'), 'kép');
  fs.utimesSync(path.join(home, 'stack', 'm-51', 'mester.fit'), 1e9, 1e9);
  // idegen fájlok közé almappát kér, üres vagy saját mappába egyenesen megy
  const other = path.join(base, 'Képek'); put(path.join(other, 'nyaralas.jpg'), 'n');
  assert.strictEqual(m.target(other), path.join(other, 'FITSFighter'));
  assert.strictEqual(m.target(path.join(base, 'nincs')), path.join(base, 'nincs'));
  assert.strictEqual(m.target(home), home);
  assert.strictEqual(m.plan(home, home).hiba, 'ugyanaz');
  fs.mkdirSync(path.join(home, 'stack', 'belso'), {recursive: true});
  assert.strictEqual(m.plan(home, path.join(home, 'stack', 'belso')).hiba, 'egymasban');
  // átvitel
  const p = m.plan(home, other); let last = 0;
  assert(!p.hiba && !p.van && p.fer && p.meret > 5000);
  const files = await m.move(home, p.cel, q => { last = q; });
  assert(last === 1 && files.size === 3 && fs.existsSync(path.join(home, m.DB)));  // a régi még megvan
  assert.strictEqual(fs.readFileSync(path.join(p.cel, m.DB), 'utf8'), 'adatbázis');
  assert.strictEqual(fs.statSync(path.join(p.cel, 'stack', 'm-51', 'mester.fit')).mtimeMs, 1e12);
  put(path.join(home, 'sajat.txt'), 'nem a programé');
  await m.clear(home, files);
  assert.deepStrictEqual(fs.readdirSync(home), ['sajat.txt']);
  assert(m.plan(home, other).van);  // másodszor már a meglévő gyűjteményt ajánlja
  // ha a célban már van ilyen fájl, nem írja felül, és a régihez sem nyúl
  const full = path.join(base, 'foglalt'), h2 = path.join(base, 'regi2'); put(path.join(h2, 'a.txt'), 'új'); put(path.join(full, 'a.txt'), 'régi');
  await assert.rejects(m.move(h2, full)); assert.strictEqual(fs.readFileSync(path.join(full, 'a.txt'), 'utf8'), 'régi'); assert(fs.existsSync(path.join(h2, 'a.txt')));
  const f = path.join(base, 'hely.json'); assert.strictEqual(m.read(f), null); m.write(f, full); assert.strictEqual(m.read(f), full);
  fs.rmSync(base, {recursive: true}); console.log('rendben');
})().catch(e => { console.error(e); process.exit(1); });
