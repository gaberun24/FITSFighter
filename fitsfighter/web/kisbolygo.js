/* Kisbolygók: a mélyebb keresés indítása és eredménye. A munkát a feldolgozó végzi (kisbolygo.py), itt csak a felület van. */
window.kisbolygok=(()=>{
const FAJTA=[[/^Planet/,'nagybolygó'],[/^Dwarf/,'törpebolygó'],[/^Comet/,'üstökös'],[/^NEA/,'földközeli kisbolygó'],[/^Mars/,'a Mars pályáját keresztező kisbolygó'],[/^Hungaria/,'kisbolygó a Hungaria-csoportból'],[/^MB>Hilda/,'kisbolygó a Hilda-csoportból'],[/^MB/,'kisbolygó a kisbolygóövből'],[/^Trojan/,'trójai kisbolygó a Jupiter pályáján'],[/^Centaur/,'kentaur, az óriásbolygók között'],[/^KBO/,'égitest a Kuiper-övből']];
const fajta=f=>(FAJTA.find(q=>q[0].test(f))||[0,'kisbolygó'])[1];
const biztosak=x=>(x?.kisbolygok?.talalt||[]).filter(q=>q.biztos);
const utak=x=>biztosak(x).map(q=>({...q,felirat:q.cim||'Mozgó égitest'}));
/* a gyors keresés találatai közül csak az marad, amit a mélyebb nem talált meg */
const maradek=x=>(x.valtozas?.mozog||[]).filter(q=>!(x.kisbolygok?.talalt||[]).some(t=>t.nap===q.nap&&t.hely.some(h=>Math.hypot(h[0]-q.x*(project.p.drizzle||1),h[1]-q.y*(project.p.drizzle||1))<60)));
/* a videó felirata a felület nyelvén és a gép órája szerint készül, ezért ezek a címben mennek */
const cime=q=>q.cim?(/^(Planet|Dwarf|Comet|KBO|Centaur)/.test(q.ismert.fajta)?q.cim:t('{0} kisbolygó',q.cim)):t('Mozgó égitest');
const film=(q,n)=>`letoltes/${project.p.slug}/kisbolygo-${n}.mp4?${new URLSearchParams({felirat:cime(q),nyelv:Nyelv.lang,perc:-new Date(q.ido[1]*36e5).getTimezoneOffset(),v:q.film.kesz})}`;
const kartya=(q,n)=>{const i=q.ismert,tav=i?.tav?Math.round(i.tav*149.6/10)*10:0;
  const kis=`<img src="${q.kep}" alt="Balra a csillagokra igazítva, jobbra a mozgása mentén összeadva">`;
  return`<div class="chg${q.film?' kbv':''}">${q.film?`<video controls muted loop playsinline preload="none" poster="${q.film.boritek}" src="${esc(film(q,n))}"></video>`:kis}<div><b>${i?`<span translate="no">${esc(q.cim)}</span>`:q.biztos?'Ismeretlen mozgó pont':'Bizonytalan mozgó pont'}, <span>${kozos.day(q.nap)}</span></b>${i?`<span>${fajta(i.fajta)}</span>${tav?`<span class="sm mut">Akkor ${hu(tav,0)} millió km-re volt a Földtől.</span>`:''}`:''}<span class="sm mut">${q.mag!=null?`kb. ${hu(q.mag)} magnitúdó, `:''}óránként ${hu(q.sebesseg)} ívmásodpercet mozdult el, jel/zaj ${hu(q.jel)}.</span>${i?'':`<span class="sm mut">${q.nevtelen?'A nevét még nem kérdeztem le.':'Nem találtam ismert égitestet ezen a helyen. Lehet képhiba is, ezért nézd meg a nyers képeken.'}</span>`}${q.film?`<span class="sm"><a href="${esc(film(q,n))}" download>Videó letöltése</a> (MP4)</span>${kis}`:''}</div></div>`};
const LEIRAS='<p class="sm mut">A nevekhez internet kell: a párizsi IMCCE SkyBoT listájából kérdezem le őket. Ehhez csak az égi irány és az időpont megy el, az észlelési helyed nem.</p>';
let kulcs='';
const kuld=async(p,mod,q='')=>{try{await api(`api/projekt/${p.slug}/kisbolygok${q}`,mod);const k=project.x.kisbolygok;k.keres=k.filmez=false;if(mod==='POST')k[q==='?mit=film'?'filmez':'keres']=true;kulcs='';project.draw()}catch(e){say(e.message)}};
const videok=(k,fut,w)=>k.filmez?`<p>${fut?'Készítem a videókat.':'A videók sorra kerülnek, amint a feldolgozó ráér.'}</p>${fut?kozos.bar(w.kesz||0,'Videók készítése'):''}<button class="btn" id="kbx">Mégsem</button>`:k.filmhiba?`<div class="info fi">${esc(k.filmhiba)}.</div><button class="btn" id="kbf">Újra megpróbálom</button>`:k.talalt.some(q=>q.film)?(k.talalt.some(q=>q.film?.egyben>1)?'<p class="sm mut">Ami egy-egy képen túl halvány, annál a videóban több egymás utáni kép fénye adódik össze a mozgása mentén, hogy látszódjon.</p>':''):'<p class="sm">Videót is készítek róluk a nyers képekből, amin látszik, ahogy mozognak.</p><button class="btn" id="kbf">Videó készítése</button>';
function rajz(pr){
  const k=pr.x?.kisbolygok,p=pr.p,w=state().dolgozo,b=$('#kbb');if(!b)return;b.hidden=!k||!p.stackben;if(b.hidden)return;
  const fut=(k.keres||k.filmez)&&w.projekt===p.slug&&w.allapot==='dolgozik'&&w.fazis===(k.keres?'kisbolygók keresése':'kisbolygók videója'),uj=JSON.stringify([p.slug,k.keres,k.filmez,fut&&w.kesz,k.talalt?.map(q=>[q.cim,q.jel,q.hely,q.film?.kesz]),k.hiba,k.filmhiba,k.nevek,k.regi,k.lehet]);if(uj===kulcs&&$('#kb').firstChild)return;kulcs=uj;
  const T=k.talalt,nincs=k.nevek===false;let h='';
  if(k.keres)h=`<p>${fut?'Keresem, mi mozdult el a csillagok között.':'Sorra kerül, amint a feldolgozó ráér.'}</p>${fut?kozos.bar(w.kesz||0,'Kisbolygók keresése'):''}<p class="sm mut">Közben nyugodtan csinálhatsz mást. Több órányi képnél ez eltarthat néhány percig.</p><button class="btn" id="kbx">Mégsem</button>`;
  else if(k.hiba)h=`<div class="info fi">${esc(k.hiba)}.</div><button class="btn" id="kbi">Újra megpróbálom</button>`;
  else if(T){h=T.length?T.map((q,n)=>kartya({...q,nevtelen:nincs},n)).join('')+'<p class="sm mut">A képek bal fele a csillagokra van igazítva, a jobb fele az égitest mozgása mentén van összeadva.</p>'+videok(k,fut,w):'<p>Nem találtam olyat, ami elmozdult volna a csillagok között.</p>';
    h+=`<p class="sm mut"><span>${hu(k.ora)} órányi képet néztem át.</span>${k.hatar?` <span>Ami mozog, az itt kb. ${hu(k.hatar)} magnitúdóig látszik.</span>`:''}${k.resz<.8?` <span>A képnek csak ${Math.round(k.resz*100)}%-át tudtam végignézni, a többi részről ehhez kevés a felvétel.</span>`:''}${k.halvany?` <span>Még ${k.halvany} ismert égitest járt erre, de azok ehhez túl halványak.</span>`:''}</p>`;
    if(nincs)h+=`<div class="info fi">A neveket most nem sikerült lekérdezni.</div><button class="btn" id="kbn">Nevek lekérése újra</button>`;
    else if(k.regi)h+=`<p class="sm">Azóta változott az összeadott kép.</p><button class="btn" id="kbi">Keresés újra</button>`}
  else h=k.lehet?`<p>Végignézem a nyers képeket, mozdult-e el valami a csillagok között. Azt is megtalálhatom, ami a kész képen nem látszik.</p>${LEIRAS}<button class="btn" id="kbi">Kisbolygók keresése</button>`:'<p class="mut">Ehhez egy éjszakán legalább 40 percig tartó sorozat kell.</p>';
  $('#kb').innerHTML=h;const g=(i,f)=>{const q=$(i);if(q)q.onclick=()=>{q.disabled=true;f()}};
  g('#kbi',()=>kuld(p,'POST'));g('#kbn',()=>kuld(p,'POST','?mit=nevek'));g('#kbf',()=>kuld(p,'POST','?mit=film'));g('#kbx',()=>kuld(p,'DELETE'))}
return{rajz,utak,maradek}})();
