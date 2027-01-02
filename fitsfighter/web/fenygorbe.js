'use strict';
/* Fénygörbék: a mérés indítása, a változó csillagok listája, és a képen kattintott csillag görbéje. A mérést a feldolgozó végzi (fenygorbe.py). */
window.fenygorbek=(()=>{
const{$,$$,esc,hu,day,bar}=window.kozos,T=(...a)=>Nyelv.t(...a),p2=n=>String(n).padStart(2,'0');
let kep={x:0,y:0,k:1},mod=false,cs=null,csk='',G=null,perc=-1,kulcs='',ker=0;
const allapot=()=>project.x?.fenygorbe,ut=()=>`api/projekt/${project.p.slug}/fenygorbe`;
const datum=t=>{const d=new Date(t*1000);return day(`${d.getFullYear()}-${p2(d.getMonth()+1)}-${p2(d.getDate())}`)};
const ora=t=>{const d=new Date(t*1000);return p2(d.getHours())+':'+p2(d.getMinutes())},szam=(m,n=2)=>m.toLocaleString(LOC,{minimumFractionDigits:n,maximumFractionDigits:n});
const eg=(ra,dec)=>{const s=Math.round(ra*240)%86400,a=Math.round(Math.abs(dec)*3600);return`${p2(Math.floor(s/3600))}h ${p2(Math.floor(s/60)%60)}m ${p2(s%60)}s, ${dec<0?'−':'+'}${p2(Math.floor(a/3600))}° ${p2(Math.floor(a/60)%60)}′ ${p2(a%60)}″`};

/* a görbe rajza; ugyanez megy a képernyőre és a mentett képre. Felül a csillag, alatta szürkén a szomszédai, azonos léptékkel */
function rajz(g,W,H,C,f=1){
  const P=g.pont,S=g.szomszed,L=54*f,R=10*f,fel=8*f,also=24*f,sz=S.length?Math.round(H*.24):0,hz=S.length?20*f:0,fo=H-fel-also-sz-hz,O=[P,...S].flat(),ej=[...new Set(O.map(q=>q[1]))].sort((a,b)=>a-b),fs=12.5*f;
  const ido=ej.map(n=>{const t=O.filter(q=>q[1]===n).map(q=>q[0]);return[Math.min(...t),Math.max(...t)]}),pad=Math.max(120,(g.perc||1)*30),hossz=ido.map(q=>q[1]-q[0]+2*pad),koz=ej.length>1?Math.min(14*f,(W-L-R)*.3/(ej.length-1)):0,kpx=(W-L-R-koz*(ej.length-1))/hossz.reduce((a,b)=>a+b,0);
  let x0=L;const bal=hossz.map(h=>{const q=x0;x0+=h*kpx+koz;return q}),X=(t,n)=>{const i=ej.indexOf(n);return i<0?null:bal[i]+(t-ido[i][0]+pad)*kpx};
  const ert=P.map(q=>q[2]).sort((a,b)=>a-b),hib=P.map(q=>q[3]).sort((a,b)=>a-b)[P.length>>1]||0;let a=ert[Math.floor(ert.length*.01)]-1.6*hib,b=ert[Math.ceil((ert.length-1)*.99)]+1.6*hib;const kozep=(a+b)/2,fel2=Math.max((b-a)/2*1.08,.02);a=kozep-fel2;b=kozep+fel2;
  const Y=m=>fel+(m-a)/(b-a)*fo,lep=[.005,.01,.02,.05,.1,.2,.5,1,2].find(s=>(b-a)/s<=5.5)||5,tiz=lep<.01?3:2,vag=(y,u,v)=>Math.max(u,Math.min(v,y)),t='font-family="inherit"';
  let o='';for(let m=Math.ceil(a/lep)*lep;m<=b+1e-9;m+=lep)o+=`<path d="M${L} ${Y(m).toFixed(1)}H${W-R}" stroke="${C.racs}"/><text x="${L-7*f}" y="${(Y(m)+4*f).toFixed(1)}" text-anchor="end" font-size="${fs}" fill="${C.hal}" ${t}>${szam(m,tiz)}</text>`;
  const nap=n=>Nyelv.lang==='hu'?g.napok[n].slice(5).replace('-','. ')+'.':new Date(g.napok[n]+'T12:00').toLocaleDateString(LOC,{month:'short',day:'numeric'}),talp=H-also,egy=ej.length===1,lt=[300,600,900,1800,3600,7200,14400].find(s=>s*kpx>62*f)||21600;
  ej.forEach((n,i)=>{const[u,v]=ido[i],w=hossz[i]*kpx;if(i)o+=`<path d="M${(bal[i]-koz/2).toFixed(1)} ${fel}V${talp}" stroke="${C.racs}" stroke-dasharray="${3*f} ${3*f}"/>`;
    if(egy||w>130*f){const el=new Date(u*1000).getTimezoneOffset()*60;for(let q=Math.ceil((u-pad-el)/lt)*lt+el;q<=v+pad;q+=lt){const x=X(q,n);if(x>bal[i]+14*f&&x<bal[i]+w-14*f)o+=`<path d="M${x.toFixed(1)} ${talp}v${4*f}" stroke="${C.hal}"/><text x="${x.toFixed(1)}" y="${H-7*f}" text-anchor="middle" font-size="${fs}" fill="${C.hal}" ${t}>${ora(q)}</text>`}}
    else if(w>34*f||i%Math.ceil(ej.length/Math.max(1,Math.floor((W-L)/(46*f))))===0)o+=`<text x="${Math.min(bal[i]+w/2,W-22*f).toFixed(1)}" y="${H-7*f}" text-anchor="middle" font-size="${fs}" fill="${C.hal}" ${t}>${nap(n)}</text>`;if(!egy&&w>130*f)o+=`<text x="${(bal[i]+4*f).toFixed(1)}" y="${fel+fs*.8}" font-size="${fs}" fill="${C.hal}" ${t}>${nap(n)}</text>`});
  o+=`<path d="M${L} ${talp}H${W-R}" stroke="${C.hal}" stroke-opacity=".5"/>`;
  if(S.length){const k0=fel+fo+hz+sz/2,kk=fo/(b-a);o+=`<text x="${L}" y="${fel+fo+hz-6*f}" font-size="${fs}" fill="${C.hal}" ${t}>${esc(T('Szomszédos csillagok, ugyanezzel a léptékkel'))}</text><path d="M${L} ${k0}H${W-R}" stroke="${C.racs}"/>`;
    for(const s of S)for(const q of s){const x=X(q[0],q[1]);if(x!=null)o+=`<circle cx="${x.toFixed(1)}" cy="${vag(k0+q[2]*kk,fel+fo+hz,talp-2*f).toFixed(1)}" r="${1.9*f}" fill="${C.hal}" fill-opacity=".62"/>`}}
  const r=(P.length>160?2.2:P.length>70?3:4)*f;for(const q of P){const x=X(q[0],q[1]),y=Y(q[2]),u=vag(Y(q[2]-q[3]),fel,fel+fo),v=vag(Y(q[2]+q[3]),fel,fel+fo);if(P.length<=160)o+=`<path d="M${x.toFixed(1)} ${u.toFixed(1)}V${v.toFixed(1)}" stroke="${C.jel}" stroke-opacity=".55" stroke-width="${1.4*f}"/>`;o+=`<circle cx="${x.toFixed(1)}" cy="${vag(y,fel+2,fel+fo-2).toFixed(1)}" r="${r}" fill="${C.jel}"/>`}
  return{o,hely:P.map(q=>[X(q[0],q[1]),vag(Y(q[2]),fel,fel+fo)])}}
const szinek=()=>{const s=getComputedStyle(document.documentElement),v=n=>s.getPropertyValue(n).trim();return{racs:v('--line'),hal:v('--mut'),jel:v('--sel')}};
const cim=g=>allapot()?.nulla?T('{0} magnitúdós csillag',hu(g.mag)):T('Csillag');

/* a kártya: cím, átlagolás, görbe, mentés. Bárhová betehető */
function kartya(box,g,zar){
  box.innerHTML=`<div class="fgh"><div><h3 translate="no">${esc(cim(g))}</h3><span class="sm mut num" translate="no">${eg(g.ra,g.dec)}</span></div><label class="sm"><span>Egy pont</span> <select aria-label="Átlagolás">${[[0,'egy kép'],[2,'2 perc'],[5,'5 perc'],[10,'10 perc'],[20,'20 perc'],[60,'60 perc']].map(([v,n])=>`<option value="${v}"${v===g.perc?' selected':''}>${n}</option>`).join('')}</select></label><button class="btn" data-kep>Kép mentése</button><button class="btn" data-csv>Táblázat mentése</button>${zar?'<button class="btn ic" data-x aria-label="Bezárás">×</button>':''}</div><div class="fgr" translate="no"></div><p class="sm mut num" data-t translate="no">${g.pont.length?'':esc(T('Erről a csillagról ezzel az átlagolással nincs elég mérés.'))}</p>${g.kozel?'<p class="sm">Nagyon közel van hozzá egy másik csillag, ezért a két fény keveredik. A változása nem megbízható.</p>':''}`;
  const d=box.querySelector('.fgr'),sor=box.querySelector('[data-t]');
  const fest=()=>{const W=Math.max(280,d.clientWidth),H=W<480?250:300,r=g.pont.length?rajz(g,W,H,szinek()):null;if(!r){d.innerHTML='';return}
    d.innerHTML=`<svg width="${W}" height="${H}" role="img" aria-label="${esc(T('Fénygörbe'))}">${r.o}<circle class="fgj" r="7" fill="none" stroke="currentColor" stroke-width="2" visibility="hidden"/></svg>`;const j=d.querySelector('.fgj');
    const alap=()=>{j.setAttribute('visibility','hidden');sor.textContent=g.valtozo?T('A fénye kb. {0} magnitúdót változott.',szam(g.valtozo.hullam)):T('Egy pont hibája kb. {0} magnitúdó.',szam(g.pont.map(q=>q[3]).sort((a,b)=>a-b)[g.pont.length>>1],3))};alap();
    d.onpointermove=e=>{const b=d.getBoundingClientRect(),x=e.clientX-b.left;let n=0;r.hely.forEach((q,i)=>{if(Math.abs(q[0]-x)<Math.abs(r.hely[n][0]-x))n=i});const q=g.pont[n];j.setAttribute('cx',r.hely[n][0]);j.setAttribute('cy',r.hely[n][1]);j.setAttribute('visibility','visible');sor.textContent=`${datum(q[0])} ${ora(q[0])}   ${szam(q[2],3)} ± ${szam(q[3],3)}   ${T('{0} kép',q[4])}`};d.onpointerleave=alap};
  fest();box.ujra=fest;
  box.querySelector('select').onchange=async e=>{perc=+e.target.value;const q=await leker(g.n);if(q)kartya(box,q,zar)};
  box.querySelector('[data-kep]').onclick=()=>kepment(g);box.querySelector('[data-csv]').onclick=()=>csv(g);if(zar)box.querySelector('[data-x]').onclick=zar}
const leker=async n=>{const k=++ker;try{const g=await api(`${ut()}/${n}?perc=${perc}`);if(k!==ker)return null;g.valtozo=allapot()?.valtozo?.find(q=>q.n===n);return g}catch(e){say(e.message);return null}};

const nev=(g,e)=>`${project.p.slug}-fenygorbe-${g.ra.toFixed(3)}${g.dec<0?'':'+'}${g.dec.toFixed(3)}.${e}`,ad=(b,n)=>{const a=document.createElement('a');a.href=URL.createObjectURL(b);a.download=n;a.click();setTimeout(()=>URL.revokeObjectURL(a.href),20000)};
function kepment(g){const W=1400,H=900,f=1.9,C={racs:'#2c3336',hal:'#a3aca9',jel:'#8fdccf'},r=rajz(g,W-80,H-190,C,f),P=g.pont,e0=P.length?datum(P[0][0]):'',e1=P.length?datum(P[P.length-1][0]):'',kelt=e0===e1?e0:`${e0} – ${e1}`,betu=getComputedStyle(document.body).fontFamily.replace(/"/g,"'");
  const s=`<svg xmlns="http://www.w3.org/2000/svg" width="${W}" height="${H}" font-family="${betu}"><rect width="${W}" height="${H}" fill="#111416"/><text x="40" y="74" font-size="42" font-weight="600" fill="#eef0ec">${esc(cim(g))}</text><text x="40" y="118" font-size="25" fill="#a3aca9">${esc(eg(g.ra,g.dec))}</text><text x="${W-40}" y="74" font-size="30" text-anchor="end" fill="#eef0ec">${esc(project.p.nev)}</text><text x="${W-40}" y="118" font-size="25" text-anchor="end" fill="#a3aca9">${esc(kelt)}</text><g transform="translate(40 150)">${r.o.replaceAll('font-family="inherit"','')}</g></svg>`;
  const m=new Image(),u=URL.createObjectURL(new Blob([s],{type:'image/svg+xml'}));m.onload=()=>{const c=document.createElement('canvas');c.width=W;c.height=H;c.getContext('2d').drawImage(m,0,0);URL.revokeObjectURL(u);c.toBlob(b=>ad(b,nev(g,'png')),'image/png')};m.onerror=()=>say('A kép mentése nem sikerült');m.src=u}
/* JD: Julián-dátum világidőben, a felvételek közepe; a hiba egy szórás */
function csv(g){const k=Nyelv.lang==='en'?',':';',v=(n,d)=>k===';'?n.toFixed(d).replace('.',','):n.toFixed(d),F=['JD (UTC)','UTC','Magnitúdó (TG)','Hiba','Képek'].map(q=>Nyelv.tr(q));ad(new Blob(['\ufeff'+[F,...g.pont.map(q=>[v(q[0]/86400+2440587.5,5),new Date(q[0]*1000).toISOString().slice(0,19).replace('T',' '),v(q[2],4),v(q[3],4),q[4]])].map(q=>q.join(k)).join('\n')],{type:'text/csv'}),nev(g,'csv'))}

/* ---- a képen ---- */
const lap=()=>{let b=$('#fgk');if(!b){b=document.createElement('section');b.id='fgk';b.setAttribute('aria-label','Fénygörbe');document.body.append(b)}return b};
const zar=()=>{G=null;ker++;$('#fgk')?.remove();project.over?.()};
const csillagok=async()=>{const k=project.p.slug+'|'+allapot()?.mikor;if(csk!==k){cs=(await api(ut())).csillag;csk=k}return cs};
async function valaszt(n){const g=await leker(n);if(!g||!mod)return;const[,x,y]=cs.find(q=>q[0]===n)||[];G={...g,x,y};kartya(lap(),G,zar);project.over();
  /* a kártya ne takarja el a kiválasztott csillagot */
  const r=$('#view').getBoundingClientRect(),c=$('#fgk'),b=c.getBoundingClientRect(),sx=r.left+kep.x+x*kep.k,sy=r.top+kep.y+y*kep.k;if(innerWidth>820&&sx>b.left-30&&sx<b.right+30&&sy>b.top-30&&sy<b.bottom+30)c.classList.toggle('fent')}
async function be(v){mod=v&&!!allapot()?.csillag;$('#lf')?.setAttribute('aria-pressed',mod);$('#view')?.classList.toggle('pick',mod);if(!mod)return zar();try{await csillagok();project.over();if(!G)say('Kattints egy csillagra a képen.')}catch(e){say(e.message);be(false)}}
/* kattintás: a legközelebbi megmért csillag; kicsinyített képen nagyobb körben keres */
function katt(x,y,k){if(!mod||!cs)return;let j=null,d=Math.max(14/k,6);for(const q of cs){const e=Math.hypot(q[1]-x,q[2]-y);if(e<d){d=e;j=q}}if(j&&j[3]==null)say('Ez a csillag túl fényes: a közepe beégett, ezért nem mérhető.');else if(j)valaszt(j[0]);else say('Itt nincs olyan csillag, amelyik elég fényes a méréshez.')}
function reteg(v,x,y,k){kep={x,y,k};v.querySelector(':scope>.fgs')?.remove();if(!mod)return;const kor=(q,r,c,sz)=>`<circle cx="${x+q.x*k}" cy="${y+q.y*k}" r="${r}" fill="none" stroke="#000" stroke-opacity=".6" stroke-width="${sz+2}"/><circle cx="${x+q.x*k}" cy="${y+q.y*k}" r="${r}" fill="none" stroke="${c}" stroke-width="${sz}"/>`;
  v.insertAdjacentHTML('beforeend',`<svg class="fgs" width="${v.clientWidth}" height="${v.clientHeight}" style="position:absolute;inset:0;pointer-events:none" aria-hidden="true">${(allapot()?.valtozo||[]).map(q=>kor(q,13,'#ffd36b',2)).join('')}${G?kor(G,17,'#8fdccf',2.5):''}</svg>`)}
const gomb=()=>{const b=$('#lf');if(!b)return;b.hidden=!allapot()?.csillag;if(b.hidden&&mod)be(false);b.onclick=()=>be(!mod)};

/* ---- a Feldolgozás lapon ---- */
const kuld=async(p,m)=>{try{await api(`api/projekt/${p.slug}/fenygorbe`,m);allapot().keres=m==='POST';kulcs='';project.draw()}catch(e){say(e.message)}};
function panel(pr){gomb();const k=allapot(),p=pr.p,w=state().dolgozo,b=$('#fgb');if(!b)return;b.hidden=!k||!p.stackben;if(b.hidden)return;
  const fut=k.keres&&w.projekt===p.slug&&w.allapot==='dolgozik'&&w.fazis==='csillagok fénye',uj=JSON.stringify([p.slug,k.keres,fut&&w.kesz,k.mikor,k.hiba,k.regi,k.lehet]);if(uj===kulcs&&$('#fg').firstChild)return;kulcs=uj;let h='';
  if(k.keres)h=`<p>${fut?'Mérem a csillagok fényét.':'Sorra kerül, amint a feldolgozó ráér.'}</p>${fut?bar(w.kesz||0,'Csillagok fényének mérése'):''}<button class="btn" id="fgx">Mégsem</button>`;
  else if(k.hiba)h=`<div class="info fi">${esc(k.hiba)}.</div><button class="btn" id="fgi">Újra megpróbálom</button>`;
  else if(k.csillag){h=`<p>${k.valtozo.length?'Ezeknek a csillagoknak változott a fénye, miközben a szomszédaiké nem.':'Nem találtam olyan csillagot, amelyik biztosan változott.'}</p>${k.valtozo.map(q=>`<div class="fgv" data-n="${q.n}"><p class="mut">Betöltés…</p></div>`).join('')}<p class="sm mut"><span>${hu(k.csillag,0)} csillag fényét mértem meg ${hu(k.kep,0)} képen, ${hu(k.ora)} óra alatt.</span>${k.szoras?` <span>A fényesebb csillagoknál 10 perc átlaga kb. ${szam(k.szoras,3)} magnitúdóra pontos.</span>`:''}</p><button class="btn" id="fgc">Csillag kiválasztása a képen</button>`;
    if(k.regi)h+=`<p class="sm" style="margin-top:12px">Azóta változott az összeadott kép.</p><button class="btn" id="fgi">Mérés újra</button>`}
  else h=k.lehet?'<p>Megmérem minden csillag fényét minden nyers képen. Utána bármelyikre rákattinthatsz a képen, és látod, hogyan változott az éjszaka alatt. Azt is megmondom, melyik lehet változócsillag.</p><button class="btn" id="fgi">Csillagok fényének mérése</button>':'<p class="mut">Ehhez legalább 20 nyers kép kell ugyanazzal a távcsővel.</p>';
  $('#fg').innerHTML=h;const g=(i,f)=>{const q=$(i);if(q)q.onclick=()=>{q.disabled=true;f()}};g('#fgi',()=>kuld(p,'POST'));g('#fgx',()=>kuld(p,'DELETE'));
  const c=$('#fgc');if(c)c.onclick=()=>{location.hash=`#/p/${p.slug}/kidolgozas`;setTimeout(()=>be(true),60)};
  $$('.fgv').forEach(async e=>{const n=+e.dataset.n,q=await api(`${ut()}/${n}?perc=-1`).catch(()=>null);if(!e.isConnected)return;if(!q){e.innerHTML='';return}q.valtozo=k.valtozo.find(z=>z.n===n);kartya(e,q)})}
let atmeret=0;addEventListener('resize',()=>{clearTimeout(atmeret);atmeret=setTimeout(()=>{$('#fgk')?.ujra?.();$$('.fgv').forEach(e=>e.ujra?.())},150)});
addEventListener('keydown',e=>{if(e.key==='Escape'&&$('#fgk'))zar()});addEventListener('hashchange',()=>{if(mod&&!location.hash.includes('/kidolgozas')&&location.hash.split('/').length>3)be(false)});
return{panel,reteg,katt,gomb,uj:()=>{mod=false;G=null;cs=null;csk='';kulcs='';$('#fgk')?.remove()},get be(){return mod}}})();
