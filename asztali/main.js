/* A FITSFighter asztali ablaka: elindítja a becsomagolt Python-motort ezen a gépen, és megnyitja a felületét.
   A motor csak a 127.0.0.1 címen figyel, kívülről nem érhető el. Próba ablak nélkül: FITSFighter --onproba eredmeny.json */
const {app, BrowserWindow, shell, dialog, session, ipcMain} = require('electron');
const {spawn} = require('child_process');
const path = require('path'), fs = require('fs'), http = require('http');
const {TEXTS, startReport} = require('./jelentes.js');
const freePort = require('./kapu.js');
const munka = require('./munkamappa.js');

const WIN = process.platform === 'win32';
const probe = process.argv.indexOf('--onproba'), PROBE = probe > 0 ? path.resolve(process.argv[probe + 1] || 'onproba.json') : null;
// --onproba-kepek mappa: egy teljes kör is lefut, új projekttől a kész képig
const pics = process.argv.indexOf('--onproba-kepek'), PICS = pics > 0 ? path.resolve(process.argv[pics + 1]) : null;
// --onproba-fokusz 530: a fényképezőgép képeihez a távcső fókusza, hogy az égi hely keresése is lefusson
const focal = process.argv.indexOf('--onproba-fokusz'), FOCAL = focal > 0 ? +process.argv[focal + 1] : 0;
if (PROBE) {
  app.setPath('userData', path.join(app.getPath('temp'), 'fitsfighter-onproba-' + process.pid));
  app.disableHardwareAcceleration();
}
const started = Date.now(), kids = [];
let win = null, origin = '', leaving = false;

const motor = () => app.isPackaged ? path.join(process.resourcesPath, 'motor')
  : path.join(__dirname, 'motor', `${{darwin: 'mac', win32: 'win', linux: 'linux'}[process.platform]}-${process.arch}`);

function start(what, env, log) {
  const dir = motor(), exe = path.join(dir, 'python', ...(WIN ? ['python.exe'] : ['bin', 'python3']));
  const kid = spawn(exe, ['-m', 'fitsfighter.asztali', what], {cwd: dir, env, windowsHide: true, stdio: ['pipe', 'pipe', 'pipe']});
  const out = fs.createWriteStream(path.join(log, what + '.log'));
  kid.stdout.pipe(out, {end: false});
  kid.stderr.pipe(out, {end: false});
  kid.stdin.on('error', () => {});
  kid.on('error', e => out.write(String(e)));
  kid.ended = new Promise(r => { kid.once('exit', r); kid.once('error', r); });
  kid.on('exit', code => { if (!leaving && what === 'web') failed(`A motor leállt (${code}).`, log); });
  kids.push(kid);
}

const ask = url => new Promise(r => http.get(url, m => { let t = ''; m.on('data', d => t += d); m.on('end', () => r(m.statusCode === 200 ? t : null)); }).on('error', () => r(null)));
const wait = ms => new Promise(r => setTimeout(r, ms));

async function stop() {
  leaving = true;
  kids.forEach(k => k.stdin.end());  // ebből tudja, hogy le kell állnia
  await Promise.race([Promise.all(kids.map(k => k.ended)), wait(12000)]);
  kids.forEach(k => { if (k.exitCode === null && k.signalCode === null) k.kill(); });
}

async function failed(text, log) {
  if (PROBE) return finish({hiba: text});
  leaving = true;
  const tail = (f, n) => { try { return fs.readFileSync(path.join(log, f), 'utf8').slice(-n); } catch { return ''; } };
  const [title, close, save, hint] = TEXTS[app.getLocale().slice(0, 2)] || TEXTS.en;
  const r = await dialog.showMessageBox({type: 'error', message: title, detail: `${text}\n\n${tail('web.log', 900)}\n\n${hint}`, buttons: [save, close], defaultId: 0, cancelId: 1});
  if (r.response === 0) {
    const to = await dialog.showSaveDialog({defaultPath: path.join(app.getPath('desktop'), 'FITSFighter-hibajelentes.txt')});
    if (!to.canceled) fs.writeFileSync(to.filePath, startReport(app.getVersion(), text, tail));
  }
  app.quit();
}

async function finish(result) {
  await stop();
  if (process.env.FITSFIGHTER_PROBA_AT && home) {  // önpróba: leállás után minden fájl szabad-e, és átkerül-e a munkakönyvtár
    const a = Date.now(), p = munka.plan(home, process.env.FITSFIGHTER_PROBA_AT);
    try {
      const files = p.hiba ? null : await munka.move(home, p.cel);
      if (files) await munka.clear(home, files);
      result.munkamappa = {...p, atment: files && files.size, itt_maradt: [...(function* walk(d) { for (const e of fs.readdirSync(d, {withFileTypes: true})) { const q = path.join(d, e.name); if (e.isDirectory()) yield* walk(q); else yield q; } })(home)], mp: (Date.now() - a) / 1000};
    } catch (e) { result.munkamappa = {...p, hiba: String(e)}; }
  }
  fs.writeFileSync(PROBE, JSON.stringify({...result, rendszer: `${process.platform} ${process.arch}`, electron: process.versions.electron, osszes_mp: (Date.now() - started) / 1000}, null, 1));
  try { fs.rmSync(app.getPath('userData'), {recursive: true, force: true}); } catch { /* a böngésző még foghatja */ }
  app.exit(result.hiba ? 1 : 0);
}

// Kilépés az ablak bezárásával vagy Cmd+Q-val: az oldal előbb rákérdez, ha van el nem mentett munka vagy fut a feldolgozás.
// Az Electron magától csak némán megtagadná a bezárást. Ha az oldal nem felel, a kilépés akkor is működik.
let sure = false, asking = false;
async function leave() {
  if (asking || sure || !win) return;
  asking = true;
  const run = code => win.webContents.executeJavaScript(code).catch(() => null);
  const there = await Promise.race([run('typeof window.kilepeskor'), wait(2000)]) === 'function';
  const gone = new Promise(r => win.webContents.once('render-process-gone', () => r(true)));
  sure = !there || await Promise.race([run('window.kilepeskor()'), gone]) !== false;
  asking = false;
  if (sure) win.destroy();
}

// mappa vagy fájlok választása; csak a saját oldalunk kérheti
ipcMain.handle('valaszt', async (e, mappa) => {
  if (!origin || new URL(e.senderFrame.url).origin !== origin) return [];
  const mac = process.platform === 'darwin';  // a Mac egyszerre enged mappát és fájlt, a többi rendszer nem
  const r = await dialog.showOpenDialog(win, {properties: ['multiSelections', ...(mac ? ['openFile', 'openDirectory'] : [mappa ? 'openDirectory' : 'openFile'])],
    ...(mappa ? {} : {filters: [{name: 'FITS, NEF, CR2, CR3, ARW, DNG, TIFF', extensions: ['fit', 'fits', 'fts', 'nef', 'nrw', 'cr2', 'cr3', 'arw', 'dng', 'raf', 'rw2', 'orf', 'pef', 'tif', 'tiff']}]})});
  return r.canceled ? [] : r.filePaths;
});

// a munkakönyvtár: alapból a program adatmappájában, a Beállításokban máshová tehető
const placeFile = () => path.join(app.getPath('userData'), 'munkamappa.json'), ownHome = () => path.join(app.getPath('userData'), 'adat');
let home = null, picked = null, moving = false;
const ours = e => origin && new URL(e.senderFrame.url).origin === origin;
ipcMain.handle('munkamappa', e => ours(e) ? {mappa: home, alap: home === ownHome(), szabad: munka.free(home)} : null);
ipcMain.handle('munkamappa-valaszt', async e => {
  if (!ours(e) || moving) return null;
  const r = await dialog.showOpenDialog(win, {defaultPath: path.dirname(home), properties: ['openDirectory', 'createDirectory', 'promptToCreate']});
  picked = r.canceled ? null : munka.plan(home, r.filePaths[0]);
  return picked;
});
ipcMain.handle('munkamappa-at', async (e, vigye) => {  // csak a most kiválasztott mappába
  if (!ours(e) || moving || !picked || picked.hiba) return {hiba: 'nincs'};
  const old = home, to = picked.cel;
  if (vigye && !picked.van && !picked.fer) return {hiba: 'nem_fer'};
  moving = true;
  await win.loadFile(path.join(__dirname, 'varakozas.html'));
  await stop();
  let wrong = null;
  try {
    const files = vigye && !picked.van ? await munka.move(old, to, q => win.setProgressBar(q)) : null;
    munka.write(placeFile(), to);
    if (files) await munka.clear(old, files).catch(() => {});  // ha egy régi fájl épp foglalt, az csak helyet foglal
  } catch (err) { wrong = String(err && err.message || err); }
  win.setProgressBar(-1);
  if (wrong) await dialog.showMessageBox({type: 'error', message: (TEXTS[app.getLocale().slice(0, 2)] || TEXTS.en)[4], detail: wrong});
  app.relaunch();
  app.exit(0);
});

async function findHome() {
  const own = ownHome(), other = PROBE ? process.env.FITSFIGHTER_PROBA_MUNKA : munka.read(placeFile());
  if (!other) return own;
  while (!fs.existsSync(path.join(other, munka.DB)) && !fs.existsSync(other)) {  // leválasztott külső meghajtó: ne induljon üresen, mintha minden elveszett volna
    const t = TEXTS[app.getLocale().slice(0, 2)] || TEXTS.en;
    const r = PROBE ? {response: 1} : await dialog.showMessageBox({type: 'warning', message: t[5], detail: other, buttons: [t[6], t[7], t[1]], defaultId: 0, cancelId: 2});
    if (r.response === 1) return own;
    if (r.response === 2) return null;
  }
  return other;
}

async function main() {
  home = await findHome();
  if (!home) return app.exit(0);
  const log = path.join(app.getPath('userData'), 'naplo'), raw = path.join(home, 'nyers');
  [home, log, raw].forEach(d => fs.mkdirSync(d, {recursive: true}));
  session.defaultSession.setPermissionRequestHandler((_, __, answer) => answer(false));
  win = new BrowserWindow({width: 1400, height: 900, minWidth: 900, minHeight: 600, show: !PROBE, backgroundColor: '#0f1214', title: 'FITSFighter', autoHideMenuBar: true,
    webPreferences: {contextIsolation: true, sandbox: true, nodeIntegration: false, preload: path.join(__dirname, 'hid.js')}});
  if (!PROBE) win.on('close', e => { if (!sure && !leaving) { e.preventDefault(); leave(); } });
  await win.loadFile(path.join(__dirname, 'varakozas.html'));
  const port = await freePort();
  origin = `http://127.0.0.1:${port}`;
  // csak a saját oldalunk nyílhat meg az ablakban, minden más a böngészőben
  win.webContents.setWindowOpenHandler(({url}) => { if (/^https?:/.test(url)) shell.openExternal(url); return {action: 'deny'}; });
  win.webContents.on('will-navigate', (e, url) => { if (new URL(url).origin !== origin) { e.preventDefault(); if (/^https?:/.test(url)) shell.openExternal(url); } });
  const env = {...process.env, PYTHONPATH: motor(), PYTHONNOUSERSITE: '1', PYTHONDONTWRITEBYTECODE: '1', PYTHONUTF8: '1', PYTHONUNBUFFERED: '1',
    FF_HOME: home, FF_RAW: raw, FF_PORT: String(port), FF_HOST: '127.0.0.1', FF_WINDOW: '', FF_ASZTALI: '1', FF_NAPLO: log, FF_SETTLE: '10', FF_READ_MBS: '0'};
  delete env.PYTHONHOME;
  start('web', env, log);
  start('feldolgozo', env, log);
  let state = null;
  for (const end = Date.now() + 90000; !state && Date.now() < end && !leaving;) { state = await ask(origin + '/api/allapot'); if (!state) await wait(150); }
  if (leaving) return;
  if (!state) return failed('A motor 90 másodperc alatt sem válaszolt.', log);
  const ready = (Date.now() - started) / 1000;
  await win.loadURL(origin);
  if (!PROBE) return;
  await wait(1500);
  const round = PICS && await win.webContents.executeJavaScript(`(async () => {
    const varj = ms => new Promise(r => setTimeout(r, ms)), a = Date.now(), p = await api('api/projektek', 'POST');
    const k = await api('api/projekt/' + p.slug + '/kepek', 'POST', {utak: [${JSON.stringify(PICS)}], fajta: 'auto'});
    if (${FOCAL}) await api('api/felszereles', 'PUT', {eszkoz: (await api('api/projekt/' + k.slug + '/eszlelesek'))[0].eszkoz, fokusz: ${FOCAL}});
    await api('api/projekt/' + k.slug + '/indit', 'POST');
    let q;
    for (let i = 0; i < 240; i++) { q = (await api('api/allapot')).projektek[0]; if (q.kep && q.allapot === 'kesz') break; await varj(500); }
    location.hash = '#/p/' + k.slug + '/kepek'; await load(); await varj(2500);
    const eg = (await api('api/projekt/' + k.slug)).eg, gep = (await api('api/projekt/' + k.slug + '/eszlelesek'))[0].felszereles;
    window.probaSlug = k.slug;
    return {eg: eg && {crval: eg.crval, ivmp: eg.ivmp}, fokusz_mert: gep.fokusz_mert, uj: k.uj, kihagyva: k.kihagyva, nev: q.nev, allapot: q.allapot, miert: q.miert, stackben: q.stackben, meret: q.meret, mp: (Date.now() - a) / 1000};
  })()`).catch(e => ({hiba: String(e)}));
  const bridge = await win.webContents.executeJavaScript('typeof window.asztali?.valaszt + " " + document.documentElement.lang');
  const reported = await win.webContents.executeJavaScript(`api('api/hibajelentes').then(r => r.map(q => q[0]))`).catch(e => String(e));
  const text = await win.webContents.executeJavaScript('document.title + " | " + document.body.innerText.slice(0, 300)');
  const removed = round && !round.hiba ? await removeTest() : null;
  const shot = await win.webContents.capturePage().catch(() => null);
  if (shot && !shot.isEmpty()) fs.writeFileSync(PROBE.replace(/\.json$/, '') + '.png', shot.toPNG());
  const logs = Object.fromEntries(['web.log', 'feldolgozo.log'].map(f => [f, fs.readFileSync(path.join(log, f), 'utf8').slice(-1500)]));
  await finish({motor_kesz_mp: ready, hid: bridge, kor: round, torles: removed, jelentes: reported, oldal: text, allapot: JSON.parse(state), feldolgozo_fut: kids[1].exitCode === null, naplo: logs});
}

// önpróba: a projekt törlése után a saját fájljai tényleg eltűnnek-e, akkor is, ha az ablak épp a képét mutatja
async function removeTest() {
  const slug = await win.webContents.executeJavaScript('window.probaSlug'), dirs = ['stack', 'elonezet'].map(d => path.join(home, d, slug)), a = Date.now();
  const before = dirs.every(d => fs.existsSync(d));
  await win.webContents.executeJavaScript(`api('api/projekt/${slug}', 'DELETE').then(() => 1)`);
  while (dirs.some(d => fs.existsSync(d)) && Date.now() - a < 30000) await wait(200);
  return {elotte: before, utana: dirs.filter(d => fs.existsSync(d)).length, mp: (Date.now() - a) / 1000};
}

if (!PROBE && !app.requestSingleInstanceLock()) app.quit();
else {
  app.on('second-instance', () => { if (win) { if (win.isMinimized()) win.restore(); win.focus(); } });
  app.on('window-all-closed', () => app.quit());
  app.on('before-quit', e => {
    if (!PROBE && !sure && !leaving && win && !win.isDestroyed()) { e.preventDefault(); return leave(); }
    if (!leaving && kids.length) { e.preventDefault(); stop().then(() => app.quit()); }
  });
  app.whenReady().then(main).catch(e => failed(String(e && e.stack || e), app.getPath('userData')));
}
