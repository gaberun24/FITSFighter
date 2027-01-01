/* A kilépés próbája: a valódi main.js fut külön adatmappával, innen zárogatjuk az ablakot.
   ESET=ures|munka|fut npx electron proba-kilepes.js   Előtte: python motor.py mac */
const {app,BrowserWindow}=require('electron'),fs=require('fs'),path=require('path'),os=require('os');
const U=path.join(os.tmpdir(),'fitsfighter-kilepes-'+process.env.ESET);fs.rmSync(U,{recursive:true,force:true});fs.mkdirSync(U,{recursive:true});app.setPath('userData',U);
const E=process.env.ESET,ki=[],wait=ms=>new Promise(r=>setTimeout(r,ms)),ir=()=>console.log(ki.at(-1));
app.on('quit',()=>{ki.push('kilépett');ir()});
app.whenReady().then(async()=>{let w;for(;;){w=BrowserWindow.getAllWindows()[0];if(w&&/^http/.test(w.webContents.getURL())&&!w.webContents.isLoading())break;await wait(200)}
  setTimeout(()=>{ki.push('IDŐTÚLLÉPÉS');ir();app.exit(1)},60000);/* a betöltéstől számít, mert az első indulás terhelt gépen lassú */
  await wait(1500);const js=c=>w.webContents.executeJavaScript(c),van=()=>js('document.querySelector(".kild")?.innerText.replace(/\\s+/g," ")||""');
  await js('localStorage.setItem("bemutato","nem");localStorage.setItem("nyelv","hu");document.querySelector(".bem [data-ki3]")?.click();1');
  if(E==='ures'){w.close();return}
  if(E==='munka'){await js('window.mentve=0;project.ed={valtozott:()=>!window.mentve,ment:async()=>{await new Promise(r=>setTimeout(r,500));window.mentve=1}};1')}
  if(E==='fut'){await js('state().dolgozo.allapot="dolgozik";1')}
  w.close();await wait(900);ki.push('kérdés: '+await van());w.close();await wait(300);ki.push('második bezárás után ablakok: '+BrowserWindow.getAllWindows().length+', párbeszéd: '+await js('document.querySelectorAll(".kild").length'));
  await js('document.querySelector(".kild [data-m]").click();1');await wait(500);ki.push('mégsem után él: '+!w.isDestroyed()+', kérdés: "'+await van()+'"');ir();
  if(E==='fut')await js('state().dolgozo.allapot="dolgozik";1');
  if(E==='fut')app.quit();else w.close();await wait(900);ki.push('újra kérdez: '+!!await van());ir();
  js(E==='munka'?'document.querySelector(".kild [data-s]").click();1':'document.querySelector(".kild [data-k]").click();1').catch(()=>{})});
require('./main.js');
