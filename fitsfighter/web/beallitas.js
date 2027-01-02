'use strict';
/* Beállítások: megjelenés, nyelv, észlelési helyek */
window.beallitasok=(()=>{
const {$,$$,esc,hu}=window.kozos,box=()=>$('#beall');
const SZIN=[['ej','Éjszakai','alap, sötét'],['na','Nappali','világos szobába'],['pi','Piros','terepre, sötéthez szokott szemnek']];
let H={alap:null,helyek:[]};
const nyit=async hova=>{H=await api('api/helyek').catch(()=>H);box().hidden=false;$('#bg').setAttribute('aria-expanded','true');rajz();gepBe();if(hova==='hely')$('#hk').focus();else $('[data-x]',box()).focus()};
const zar=()=>{if(box().hidden)return;box().hidden=true;$('#bg').setAttribute('aria-expanded','false');$('#bg').focus()};
const fok=s=>{const m=s.match(/^\s*(-?\d{1,2}(?:[.,]\d+)?)°?\s*[,; ]\s*(-?\d{1,3}(?:[.,]\d+)?)°?\s*$/);if(!m)return null;const a=+m[1].replace(',','.'),o=+m[2].replace(',','.');return Math.abs(a)<=90&&Math.abs(o)<=180?{lat:a,lon:o}:null};
const ment=async(h,ok)=>{try{await api('api/helyek','POST',h);H=await api('api/helyek');rajz();if(ok)say(ok);if(window.project?.ses&&$('#gear'))project.eszl();load()}catch(e){say(e.message)}};
/* a horizont körbe, északtól északig; a lap teteje 45° */
const profil=T=>{const f=Egbolt.horizon(T),y=a=>(40-Math.min(45,Math.max(0,a))/45*36).toFixed(1);let d='';for(let a=0;a<=360;a+=3)d+=`L${a} ${y(f(a))}`;
  return`<svg viewBox="0 0 360 40" preserveAspectRatio="none" aria-hidden="true"><path d="M0 40${d}L360 40Z" fill="#8d7a55"/><path d="M0 ${y(30)}H360" stroke="currentColor" stroke-opacity=".3" vector-effect="non-scaling-stroke"/></svg><div class="ir sm mut" aria-hidden="true"><span>É</span><span>K</span><span>D</span><span>Ny</span><span>É</span></div>`};
/* min fussanak a hálók: a gép mér, és a gyorsabbat ajánlja */
/* asztali program: hol legyenek a projektek és a stackek */
const gb=x=>hu(x/1e9,x<1e10?1:0);
async function munkaRajz(){const E=$('#munk');if(!E)return;const M=await asztali.munkamappa();if(!M)return;
  E.innerHTML=`<p class="sm mut">Itt vannak a projektjeid, a stackek és a kész képek.</p><p class="sm"><span translate="no" class="ut">${esc(M.mappa)}</span></p><p class="sm mut">${esc(t('{0} GB szabad hely.',gb(M.szabad)))}</p><button class="btn sm" id="mvalt">Másik mappa…</button>`;
  $('#mvalt').onclick=async()=>{const P=await asztali.munkamappaValaszt();if(!P)return;
    const H={ugyanaz:'Most is ez a munkakönyvtár.',egymasban:'A munkakönyvtár nem lehet önmagán belül. Válassz másik mappát.',nem_irhato:'Ebbe a mappába nem tudok írni. Válassz másikat.'}[P.hiba];if(H)return say(H);
    let vigye=false;
    if(P.van){if(!confirm(t('Ebben a mappában már van egy FITSFighter-gyűjtemény. Megnyitom ezt? A mostani projektjeid a régi helyen maradnak. {0}',P.cel)))return}
    else if(!P.fer)return say(t('Nincs elég hely: {0} GB kell, {1} GB szabad.',gb(P.meret),gb(P.szabad)));
    else{if(!confirm(t('Átviszem a projektjeidet ide: {0} ({1} GB)? A program közben leáll, és utána magától újraindul.',P.cel,gb(P.meret))))return;vigye=true}
    const r=await asztali.munkamappaAt(vigye).catch(()=>null);if(r?.hiba)say('A munkakönyvtárat most nem tudtam átállítani.')}}
let G=null;
function gepRajz(mer){const E=$('#gep');if(!E)return;
  if(!G){E.innerHTML='<p class="sm mut">Betöltés…</p>';return}
  const nev=G.nevek.join(', ')||G.fajta||'',mp=x=>hu(x,x<1?3:1);
  E.innerHTML=`<div class="temak gepv">${[['auto','Automatikus','a gyorsabbat választja'],['cpu','Processzor','minden gépen megy'],['gpu','Videokártya','gyors, ha van saját kártyád']].map(([k,n,l])=>`<button data-gm="${k}" aria-pressed="${G.mod===k}" ${k==='gpu'&&!G.van?'disabled':''}><b>${n}</b><span class="sm mut">${l}</span></button>`).join('')}</div>
<p class="sm mut">${mer?'Mérem, melyik a gyorsabb…':G.aktiv==='gpu'?esc(t('Most a videokártya számol: {0}.',nev)):'Most a processzor számol.'} ${!G.van?'Ezen a gépen nincs használható videokártya.':G.gpu&&!mer?esc(t('Ugyanaz a képrészlet: processzor {0} mp, videokártya {1} mp.',mp(G.cpu),mp(G.gpu))):''}</p>${G.hiba&&!mer?`<p class="sm figy">${esc(t('A videokártya nem használható, ezért a processzor számol: {0}',G.hiba))}</p>`:''}${G.van?`<button class="btn sm" id="gmer" ${mer?'disabled':''}>Újramérés</button>`:''}`;
  $$('[data-gm]',E).forEach(b=>b.onclick=async()=>{try{G=await api('api/gep','PUT',{mod:b.dataset.gm});gepRajz()}catch(e){say(e.message)}});
  const m=$('#gmer');if(m)m.onclick=gepMer}
async function gepMer(){gepRajz(true);try{G=await api('api/gep/meres','POST',{})}catch(e){say(e.message)}gepRajz()}
async function gepBe(){try{G=await api('api/gep')}catch(e){return}gepRajz();if(G.van&&!G.mert)gepMer()}
/* a licenc és a felhasznált könyvtárak listája, ahogy a telepítőben is ott van */
async function szoveg(cim,L){const d=document.createElement('dialog');d.className='licd';document.body.append(d);d.onclose=()=>d.remove();
  d.innerHTML=`<div class="sor2"><h2>${esc(cim)}</h2><button class="btn ic" data-x aria-label="Bezárás">×</button></div><pre translate="no" tabindex="0"></pre>`;$('[data-x]',d).onclick=()=>d.close();d.showModal();
  try{$('pre',d).textContent=(await Promise.all(L.map(n=>fetch(`licenc/${n}.txt`).then(r=>{if(!r.ok)throw 0;return r.text()})))).join('\n\n')}catch{d.close();say('A licenc szövege nem töltődött be.')}}
function rajz(){
  box().innerHTML=`<div class="sor2"><h2>Beállítások</h2><button class="btn ic" data-x aria-label="Bezárás">×</button></div><h3>Megjelenés</h3><div class="temak">${SZIN.map(s=>`<button data-sz="${s[0]}" aria-pressed="${Nyelv.tema===s[0]}"><i class="${s[0]}" aria-hidden="true"></i><b>${s[1]}</b><span class="mut sm">${s[2]}</span></button>`).join('')}</div>
<h3>Nyelv</h3><select id="ny" aria-label="Nyelv" translate="no">${Object.entries(Nyelv.NYELVEK).map(([k,n])=>`<option value="${k}" ${Nyelv.lang===k?'selected':''}>${n}</option>`).join('')}</select>
<h3>Neurális hálók futtatása</h3><div id="gep"></div>
${window.asztali?.munkamappa?'<h3>Munkakönyvtár</h3><div id="munk"></div>':''}
<h3>Észlelési helyek</h3><p class="sm mut">Ebből számolom, mi mikor látszik. A bejelölt az alap, projektenként átállíthatod.</p><div>${H.helyek.map(h=>`<div class="hely"><input type="radio" name="alaph" data-ha="${h.id}" ${H.alap===h.id?'checked':''} aria-label="Alapértelmezett hely"><input type="text" data-hn="${h.id}" value="${esc(h.nev)}" aria-label="A hely neve" translate="no"><button class="btn ic" data-hd="${h.id}" aria-label="Törlés">×</button><span></span><span class="sm mut num">${h.leiras?`<span translate="no">${esc(h.leiras)}</span> · `:''}${hu(h.lat,2)}°, ${hu(h.lon,2)}°</span><span></span><span></span>${h.horizont?`<div class="hor">${profil(h.horizont)}<span class="sm"><span class="mut">${`Horizont: ${h.horizont.length} pont`}</span> <button class="lk" data-hh="${h.id}">Csere</button> <button class="lk" data-ht="${h.id}">Horizont törlése</button></span></div>`:`<button class="lk sm" data-hh="${h.id}">Horizont betöltése</button>`}</div>`).join('')||'<p class="sm mut">Még nincs megadva hely.</p>'}</div>
<div class="ker"><input type="text" id="hk" placeholder="Település vagy koordináta" autocomplete="off" aria-label="Település vagy koordináta"><div hidden></div></div><input type="file" id="hf" accept=".txt,.hrz,.hor,.csv" hidden>
<h3>A programról</h3><p class="sm mut"><span translate="no">FITSFighter ${esc(state()?.verzio||'')}</span></p><p class="sm mut">Felhasznált adatok: <span translate="no">GeoNames (CC BY 4.0), NSNS – Stefan Ziegenbalg (CC BY-NC-SA 4.0), SDSS, IPHAS, Tycho-2 – E. Høg et al. 2000 (ESA), OpenNGC – Mattia Verga (CC BY-SA 4.0), SkyBoT – IMCCE, Paris</span></p><p class="sm mut">Internetet két dologra használ. A háttér kiegyenlítéséhez letölti az égboltkép egy részletét a strasbourgi CDS-től, ehhez csak azt küldi el, hova néz a képed az égen. Ha kisbolygót kerestetsz, a neveket a párizsi IMCCE-től kérdezi le, ehhez a felvétel időpontját is elküldi. A képeid és az észlelési helyed a gépen maradnak.</p><details class="grp" id="jogi"><summary>Jogi nyilatkozat</summary><p class="sm mut"><span>A programot készítette:</span> <b translate="no">Hájas Gábor</b></p><p class="sm mut">Szabad, nyílt forráskódú program. A licence a GNU GPL 3-as vagy későbbi változata.</p><p class="sm mut">Ingyen használhatod, másolhatod, továbbadhatod és átalakíthatod. Ha továbbadod, a forráskódját is add oda, ugyanezzel a licenccel. Az átalakított változatot ne FITSFighter néven és ne a logójával add ki.</p><p class="sm mut">A saját képeid a tieid maradnak.</p><p class="sm mut">Ingyenes szoftver. Abban az állapotban kapod, ahogy van, semmilyen garancia nem jár hozzá.</p><p class="sm mut">Mindenki a saját felelősségére használja. A készítő nem felel semmilyen kárért, ami a program használatából vagy hibájából ered, így az elveszett vagy sérült képekért, adatokért és eszközökért sem. Ahol ezt a törvény nem engedi kizárni, ott a felelősség a megengedett legkisebb.</p><p class="sm mut">Az eredeti képeidről mindig legyen biztonsági mentésed.</p><p class="sm mut">A felhasznált adatok szabadon használhatók a forrásuk megjelölésével; az NSNS égboltfelmérés csak nem kereskedelmi célra. Ha el akarod adni a képedet, a háttérnél a „Sima felülettel” beállítást válaszd.</p><p class="jgg"><button class="btn sm" data-lic="jogok,licenc">A teljes licenc</button> <button class="btn sm" data-lic="masok">Mások munkája a programban</button></p></details><button class="btn" id="hibg">Hiba jelentése</button>`;
  $('[data-x]',box()).onclick=zar;$$('[data-lic]').forEach(b=>b.onclick=()=>szoveg(b.textContent,b.dataset.lic.split(',')));$('#hibg').onclick=()=>{const s=location.hash.match(/^#\/p\/([^/]+)/)?.[1];zar();hibajelento.nyit(s)};$$('[data-sz]').forEach(b=>b.onclick=()=>{Nyelv.szin(b.dataset.sz);rajz()});$('#ny').onchange=e=>Nyelv.valt(e.target.value);
  gepRajz();munkaRajz();
  const find=id=>H.helyek.find(h=>h.id===+id);
  $$('[data-ha]').forEach(b=>b.onchange=()=>ment({...find(b.dataset.ha),alap:true},'Mostantól ez az alapértelmezett hely.'));
  $$('[data-hn]').forEach(b=>b.onchange=()=>{const v=b.value.trim();if(v)ment({...find(b.dataset.hn),nev:v});else rajz()});
  $$('[data-hd]').forEach(b=>b.onclick=async()=>{const h=find(b.dataset.hd);if(!confirm(t('Törlöd ezt a helyet: {0}?',h.nev)))return;try{await api('api/helyek/'+h.id,'DELETE');H=await api('api/helyek');rajz();load()}catch(e){say(e.message)}});
  $$('[data-hh]').forEach(b=>b.onclick=()=>{const h=find(b.dataset.hh),f=$('#hf');f.value='';f.onchange=async()=>{const P=Egbolt.readHorizon(await f.files[0].text());if(!P)return say('Ebben a fájlban nem találtam horizontot. Soronként egy irány és egy magasság kell, fokban.');ment({...h,horizont:P.slice(0,720)},'A horizont betöltve.')};f.click()});
  $$('[data-ht]').forEach(b=>b.onclick=()=>ment({...find(b.dataset.ht),horizont:null},'A horizontot töröltem.'));
  /* helykereső: településnév vagy koordináta */
  const k=$('#hk'),L=k.nextElementSibling;let sor=0;
  const talal=(T,ures)=>{L.hidden=!k.value.trim();L.innerHTML=T.length?T.map((q,i)=>`<button data-i="${i}"><b translate="no">${esc(q.nev)}</b> <span class="mut sm"><span translate="no">${esc([q.megye!==q.nev&&q.megye,q.orszag].filter(Boolean).join(', '))}</span> <span class="num">${hu(q.lat,2)}°, ${hu(q.lon,2)}°</span></span></button>`).join(''):`<p class="mut sm">${ures}</p>`;
    $$('button',L).forEach(b=>b.onclick=()=>{const q=T[b.dataset.i];ment({nev:q.nev,leiras:q.orszag?[q.nev,q.megye!==q.nev&&q.megye,q.orszag].filter(Boolean).join(', '):null,lat:q.lat,lon:q.lon},'A hely mentve.')})};
  k.oninput=()=>{const v=k.value.trim(),q=fok(v),n=++sor;if(q)return talal([{nev:H.helyek.length?t('Új hely'):t('Otthon'),...q}]);if(v.length<2)return talal([],'Írj be legalább két betűt, vagy egy koordinátát.');
    setTimeout(async()=>{if(n!==sor)return;const r=await api('api/telepulesek?q='+encodeURIComponent(v)).catch(()=>[]);if(n===sor)talal(r,'Nincs ilyen település a listában. Kisebb falunál írj be koordinátát, például: 47,25 17,73')},160)};
  k.onkeydown=e=>{if(e.key==='Enter')$('button',L)?.click();if(e.key==='ArrowDown'){e.preventDefault();$('button',L)?.focus()}};
  L.onkeydown=e=>{const d={ArrowDown:'nextElementSibling',ArrowUp:'previousElementSibling'}[e.key];if(d){e.preventDefault();(document.activeElement[d]||k).focus()}}}
$('#bg').onclick=()=>box().hidden?nyit():zar();
document.addEventListener('keydown',e=>{if(e.key==='Escape'&&!e.defaultPrevented)zar()});
document.addEventListener('pointerdown',e=>{if(!box().hidden&&!box().contains(e.target)&&!e.target.closest('#bg,dialog,#toast'))zar()});
return{nyit,zar}})();
