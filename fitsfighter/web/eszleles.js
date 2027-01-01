'use strict';
/* A projekt első lapja: észlelések éjszakánként, a képeik, a felszerelés és a hely */
(()=>{
const {$,$$,esc,hu,dur,day,local}=window.kozos;
const SL=[['light','Nyers képek','kell'],['dark','Sötétképek','nem kötelező'],['flat','Világosképek','nem kötelező'],['bias','Bias','nem kötelező']];
const NEV={stack:'kész stack',light:'nyers kép',dark:'sötétkép',flat:'világoskép',bias:'bias',darkflat:'sötétkép a világosképekhez'};
let helyek={alap:null,helyek:[]};

project.eszl=async function(){
  const s=this.slug;let L;try{[L,helyek]=await Promise.all([api(`api/projekt/${s}/eszlelesek`),api('api/helyek')])}catch(e){return say(e.message)}
  if(this.slug!==s||!$('#ses'))return;this.ses=L;if(this.si==null||this.si>=L.length)this.si=L.length-1;this.rajz()};

project.rajz=function(){
  const L=this.ses,box=$('#ses'),p=this.p;if(!L||!box)return;const c=L[this.si],on=L.filter(q=>q.be),sum=(a,k='mp')=>a.reduce((s,q)=>s+q[k],0),tot=sum(on),kezdo=on[0];
  const slot=(q,k,n,m)=>{const v=k==='light'?q&&{db:q.db}:q?.kalib[k];return`<button class="slot ${v?'full':''}" data-sl="${k}"><b>${n}</b> <span class="chip">${m}</span><br>${v?`<span class="num"><span>${v.db}</span> <span>kép</span></span>${k==='light'?`<br><span class="sm mut num">${q.exp.map(e=>`${e[1]} × ${hu(e[0])} s`).join(', ')}</span>`:`<br><span class="sm ok2">${v.nap?`<span>ugyanazok, mint</span> <span class="num">${day(v.nap)}</span>`:'illenek a nyers képekhez'}</span>`}`:'<span class="mut sm">húzd ide, vagy kattints</span>'}</button>`};
  const slots=q=>`<div class="slots ${q?'':'uj'}">${SL.map(s=>slot(q,...s)).join('')}</div>`;
  box.innerHTML=L.length?`<div class="ses">${L.map((q,i)=>`<article class="se ${i===this.si?'cur':''} ${q.be?'':'off'}"><header><button data-si="${i}" aria-expanded="${i===this.si}"><b class="num">${day(q.nap)}</b><span class="num">${dur(q.mp)}</span><span class="mut sm">${esc(q.felszereles.kamera||'')}</span></button>${q.uj?`<span class="chip ke">${q.uj===q.db?'új':'részben új'}</span>`:'<span class="chip me">összeadva</span>'}<input type="checkbox" class="sw" data-so="${i}" ${q.be?'checked':''} ${q.be&&on.length<2?'disabled title="Legalább egy észlelésnek bekapcsolva kell maradnia."':''} aria-label="Benne legyen a képben"></header>${i===this.si?slots(q)+(q.kizart?`<p class="sm mut" style="padding:0 14px 12px">Kihagyva: ${q.miert.map(m=>`<span>${m[1]} kép</span> (<span>${esc(m[0]||'ismeretlen ok')}</span>)`).join(', ')}.</p>`:''):''}</article>`).join('')}</div>
<div class="osz"><div class="sor2"><h3 style="margin:0">Összes fény</h3><b class="num" style="font-size:1.4em">${dur(tot)}</b></div><div class="sbar" aria-hidden="true">${L.map(q=>`<i class="${q.be?'':'no'}" style="flex:${Math.max(q.mp,sum(L)/80)}" title="${day(q.nap)}"></i>`).join('')}</div>${on.length>1?new Set(on.map(q=>q.eszkoz)).size>1?'<p class="sm mut">Különböző felszerelések: külön illesztem és súlyozom őket, aztán egyesítem.</p>':`<p class="sm mut"><span>Az első észleléshez képest a zaj várhatóan ennyivel kisebb:</span> <b class="num">${Math.round(100*(1-Math.sqrt(kezdo.mp/tot)))}%</b></p>`:''}</div>`:slots(null);
  $('#sesuj').hidden=!L.length;$('#drop').hidden=!!L.length;
  $('#lablec').innerHTML=!L.length?'<span class="mut">Előbb kellenek a nyers képek.</span>':`<span class="mut">${L.some(q=>q.be&&q.uj)?p.allapot==='indithato'?'Új képek várnak a feldolgozásra.':'A feldolgozás már dolgozik az új képeken.':'Minden kép fel van dolgozva.'}</span><a class="btn pri nagy" href="#/p/${p.slug}/feldolgozas">Tovább</a>`;
  this.felsz(c);this.celp();
  $$('[data-si]').forEach(b=>b.onclick=()=>{this.si=+b.dataset.si;this.rajz()});
  $$('[data-so]').forEach(b=>b.onchange=async()=>{const q=L[+b.dataset.so];try{await api(`api/projekt/${p.slug}/eszleles`,'PATCH',{nap:q.nap,eszkoz:q.eszkoz,be:b.checked});q.be=b.checked?1:0;this.rajz();say(b.checked?'Visszatettem. A kép a kész éjszakákból újra összeáll.':'Kihagyva. A kép a többi éjszakából újra összeáll.');load()}catch(e){b.checked=!b.checked;say(e.message)}});
  $$('[data-sl]').forEach(b=>huzhato(b,b.dataset.sl))};

/* ha a képekben nincs célpont (fényképezőgépnél soha), itt lehet megadni */
project.celp=function(){
  const d=$('#celp'),p=this.p;if(!d)return;d.hidden=!this.ses?.length||p.ra!=null||p.minta;if(d.hidden){d.innerHTML='';return}
  d.innerHTML=`<form><label><b>Mit fotóztál?</b> <span>A képekben nincs benne.</span><br><input type="text" name="c" list="celpnev" placeholder="M 42" maxlength="80" autocomplete="off" translate="no"></label><datalist id="celpnev"></datalist><button class="btn pri">Rendben</button></form><p class="sm mut">Katalógusnév vagy koordináta. Ebből tudja a program, hol keresse a képet az égen.</p>`;
  const f=$('form',d);f.c.onfocus=async()=>{f.c.onfocus=null;try{$('#celpnev').innerHTML=(await api('api/celpontok')).map(q=>`<option value="${esc(q.nev)}">${esc(q.alias)}</option>`).join('')}catch{}};
  f.onsubmit=async e=>{e.preventDefault();if(!f.c.value.trim())return f.c.focus();try{const r=await api(`api/projekt/${this.slug}/celpont`,'PATCH',{szoveg:f.c.value});await load();if(r.slug!==this.slug){history.replaceState(null,'',`#/p/${r.slug}/kepek`);await project.open(r.slug,'kepek')}else{await project.open(r.slug,'kepek')}say('Megjegyeztem.')}catch(x){say(x.message)}}};

project.felsz=function(c){
  const g=$('#gear');if(!g)return;if(!c){g.innerHTML='<h2>Felszerelés</h2><p class="mut">Ha bekerültek a képek, kiolvasom belőlük, amit lehet. A hiányzókat itt adhatod meg.</p>';return}
  const f=c.felszereles,ch=(k,t)=>`<span class="chip ${k}">${t}</span>`,szam=(k,n,v,e)=>row(n,`<span class="szam"><input type="text" inputmode="decimal" data-fe="${k}" value="${v?hu(v,k==='pixel'?2:0):''}" aria-label="${n}"> ${e}</span>`,src(k)),src=k=>f.kezi.includes(k)?ch('ke','kézzel'):f[k]?ch('','fájlból'):ch('hi','hiányzik'),row=(n,v,k)=>`<div><span class="mut">${n}</span>${v}${k}</div>`,
  semmi=k=>k==='szuro'&&f[k]==='szűrő nélkül',inp=(k,n)=>row(n,`<input type="text" data-fe="${k}" value="${semmi(k)?'':esc(f[k]||'')}" ${semmi(k)?`placeholder="${t('szűrő nélkül')}"`:''} aria-label="${n}" translate="no">`,semmi(k)?'':src(k)),far=f.fokusz&&f.fokusz_mert&&Math.abs(f.fokusz/f.fokusz_mert-1)>.03,hn=helyek.helyek,alap=hn.find(h=>h.id===helyek.alap),fh=c.fejlec_hely,messze=fh&&!hn.some(h=>Math.abs(h.lat-fh[0])<.15&&Math.abs(h.lon-fh[1])<.2);
  g.innerHTML=`<h2><span>Felszerelés</span> <span class="mut num" style="font-weight:400">${day(c.nap)}</span></h2><div class="adat">${inp('kamera','Kamera')}${inp('tavcso','Távcső')}
${f.fokusz_mert?row('Fókusztávolság',`<b class="num">${hu(f.fokusz_mert,0)} mm</b>`,ch('me','mérve')):f.fokusz&&!f.kezi.includes('fokusz')?row('Fókusztávolság',`<b class="num">${hu(f.fokusz,0)} mm</b>`,ch('','fájlból')):szam('fokusz','Fókusztávolság',f.fokusz,'mm')}${f.pixel&&!f.kezi.includes('pixel')?row('Pixelméret',`<b class="num">${hu(f.pixel,2)} µm</b>`,ch('','fájlból')):szam('pixel','Pixelméret',f.pixel,'µm')}
${row('Látószög',`<b class="num">${f.latoszog?f.latoszog.map(v=>hu(v,2)+'°').join(' × '):'–'}</b>`,f.latoszog?f.latoszog_mert?ch('me','mérve'):ch('','fájlból'):'')}${row('Színminta',f.bayer==='MONO'?'<b>Fekete-fehér</b>':`<b translate="no">${esc(f.bayer||'–')}</b>`,ch('','fájlból'))}${f.szurok?.length?row('Szűrők',`<b class="num" translate="no">${f.szurok.map(q=>`${esc(q[0])} ${dur(q[2])}`).join(' · ')}</b>`,ch('','fájlból')):inp('szuro','Szűrő')}
${row('Észlelési hely',`<select data-he aria-label="Észlelési hely"><option value="">${alap?esc(alap.nev):'Nincs megadva'}</option>${hn.filter(h=>h.id!==helyek.alap).map(h=>`<option value="${h.id}" ${c.hely===h.id?'selected':''}>${esc(h.nev)}</option>`).join('')}<option value="+">Új hely…</option></select>`,c.hely?ch('ke','kézzel'):alap?ch('','alapbeállítás'):ch('hi','hiányzik'))}</div>
${f.fokusz||f.fokusz_mert?'':'<div class="info"><span>A fájlban nincs fókusztávolság. Ha beírod, a program megkeresi a kép helyét az égen, és a színeket a valódi csillagokhoz igazítja.</span></div>'}
${far?`<div class="info fi"><b><span>A fájl szerint ${hu(f.fokusz,0)} mm, a csillagok szerint ${hu(f.fokusz_mert,0)} mm a fókusztávolság.</span></b> <span>A mért értékkel számolok. Reduktor vagy nyújtó lehetett a távcsövön.</span></div>`:''}
${messze?`<div class="info"><span>A képek fejlécében ez a hely van:</span> <b class="num">${hu(fh[0],2)}°, ${hu(fh[1],2)}°</b>. <button class="lk" data-fh>Mentés észlelési helyként</button></div>`:''}<p class="sm mut">Amit kézzel írsz be, azt ennél az eszköznél legközelebb is használom.</p>`;
  $$('[data-fe]',g).forEach(i=>i.onchange=async()=>{const d={eszkoz:c.eszkoz};for(const k of['kamera','tavcso','szuro','fokusz','pixel'])if(f.kezi.includes(k))d[k]=f[k];const k=i.dataset.fe,n=['fokusz','pixel'].includes(k);d[k]=n?parseFloat(i.value.replace(',','.'))||null:i.value;try{await api('api/felszereles','PUT',d);await this.eszl();say('Megjegyeztem.')}catch(e){say(e.message)}});
  $('[data-he]',g).onchange=async e=>{if(e.target.value==='+'){this.felsz(c);return window.beallitasok.nyit('hely')}try{await api(`api/projekt/${this.slug}/eszleles`,'PATCH',{nap:c.nap,eszkoz:c.eszkoz,hely:+e.target.value||null});await this.eszl()}catch(x){say(x.message)}};
  const fb=$('[data-fh]',g);if(fb)fb.onclick=async()=>{try{const r=await api('api/helyek','POST',{nev:hn.length?`${hu(fh[0],2)}°, ${hu(fh[1],2)}°`:t('Otthon'),lat:fh[0],lon:fh[1]});await api(`api/projekt/${this.slug}/eszleles`,'PATCH',{nap:c.nap,eszkoz:c.eszkoz,hely:r.id});await this.eszl();say('A hely mentve, a Beállításokban átnevezheted.')}catch(e){say(e.message)}}};

/* ---- képek hozzáadása ---- */
async function hozza(utak,fajta){
  if(!utak?.length)return;const s=project.slug,note=$('#behoz');note.hidden=false;note.innerHTML='<span>Képek beolvasása…</span> <span class="num" data-n></span>';
  const iv=setInterval(async()=>{const q=await api(`api/projekt/${s}/lepes`).catch(()=>null),n=note.querySelector('[data-n]');if(n&&q?.resz)n.textContent=`${q.resz[0]} / ${q.resz[1]}`},400);
  try{const r=await api(`api/projekt/${s}/kepek`,'POST',{utak,fajta});clearInterval(iv);const uj=Object.entries(r.uj);
    note.innerHTML=(uj.length?`<b>Hozzáadva:</b> ${uj.map(([k,n])=>`<span class="num">${n}</span> <span>${NEV[k]}</span>`).join(', ')}.`:'<b>Nem került be új kép.</b>')+(r.kihagyva.length?`<br><span class="sm">Kihagyva: ${r.kihagyva.map(([k,n])=>`<span class="num">${n}</span> (<span>${esc(k)}</span>)`).join(', ')}.</span>`:'');note.className='info'+(uj.length?'':' fi');
    await load();if(r.uj.stack){location.hash=`#/p/${r.slug}`;return}if(r.slug!==s){project.si=null;history.replaceState(null,'',`#/p/${r.slug}/kepek`);await project.open(r.slug,'kepek');const n2=$('#behoz');n2.hidden=false;n2.className=note.className;n2.innerHTML=note.innerHTML}else{project.si=null;await project.eszl()}
  }catch(e){clearInterval(iv);note.className='info fi';note.textContent=e.message}}
async function valaszt(fajta){
  if(window.asztali){const u=await asztali.valaszt(fajta==='auto');return hozza(u,fajta)}
  const d=document.createElement('dialog');let ut='';document.body.append(d);d.onclose=()=>d.remove();
  const show=async u=>{let r;try{r=await api('api/mappak?ut='+encodeURIComponent(u))}catch(e){return say(e.message)}ut=r.ut;d.innerHTML=`<div class="sor2"><h2>Melyik mappa képei?</h2><button class="btn ic" data-x aria-label="Bezárás">×</button></div><p class="sm mut">A szerver nyers mappájából választhatsz. A képek a helyükön maradnak.</p><p class="num" translate="no">${esc(ut||'/')}</p><div class="mapl">${ut?'<button data-m="..">‹ Vissza</button>':''}${r.mappak.map(m=>`<button data-m="${esc(m.nev)}"><span translate="no">${esc(m.nev)}</span>${m.db?`<span class="mut num">${m.db} ${t('kép')}</span>`:''}</button>`).join('')||'<p class="mut" style="padding:10px 12px">Nincs benne több mappa.</p>'}</div><button class="btn pri nagy" data-ok ${ut?'':'disabled'} style="justify-content:center">Ennek a mappának a képei</button>`;
    $('[data-x]',d).onclick=()=>d.close();$('[data-ok]',d).onclick=()=>{d.close();hozza([ut],fajta)};$$('[data-m]',d).forEach(b=>b.onclick=()=>show(b.dataset.m==='..'?ut.split(/[\\/]/).slice(0,-1).join('/'):(ut?ut+'/':'')+b.dataset.m))};
  await show('');d.showModal()}
/* kattintásra választ, az asztali programban húzni is lehet rá */
function huzhato(b,fajta){b.onclick=()=>valaszt(fajta);if(!window.asztali)return;b.ondragover=e=>{e.preventDefault();b.classList.add('ra');b.parentElement.classList.add('ra')};b.ondragleave=()=>{b.classList.remove('ra');b.parentElement.classList.remove('ra')};b.ondrop=e=>{e.preventDefault();b.ondragleave();hozza([...e.dataTransfer.files].map(f=>asztali.ut(f)).filter(Boolean),fajta)}}
project.kepekLap=function(){huzhato($('#drop'),'auto');$('#sesuj').onclick=()=>valaszt('auto');this.eszl()};
if(window.asztali)for(const n of['dragover','drop'])addEventListener(n,e=>e.preventDefault());
})();
