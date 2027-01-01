'use strict';
/* Súgó és bemutató. A szövegük nyelvenként egy fájl: sugo/xx.md. Benne @ a bemutató lépése, # egy súgótéma: azonosító | cím | keresőszavak.
   [[Gomb]]: a felület magyar felirata, mindig a beállított nyelven jelenik meg. ![kép] alatta a felirata: előtte–utána kép a sugo mappából. */
window.sugo=(()=>{
const {$,$$,esc}=window.kozos;
/* ---- a szöveg beolvasása ---- */
const sor=s=>esc(s).replace(/\[\[(.+?)\]\]/g,(_,k)=>`<b class="gn" translate="no">${esc(Nyelv.tr(k.replace(/&amp;/g,'&')))}</b>`).replace(/\*\*(.+?)\*\*/g,'<b>$1</b>').replace(/\[([^\]]+)\]\(#(\w+)\)/g,'<button class="lk" data-tema="$2">$1</button>');
const torzs=L=>{let o='',lista='';const zar=()=>{if(lista){o+=`</${lista}>`;lista=''}};
  for(const l of L){const k=l.match(/^!\[(\w+)\] ?(.*)$/),p=l.match(/^(?:(-)|\d+\.) (.*)$/);if(!p)zar();
    if(k)o+=`<figure><img src="sugo/${k[1]}.jpg" alt="" width="604" height="220" loading="lazy"><figcaption class="sm mut">${sor(k[2])}</figcaption></figure>`;
    else if(p){const t=p[1]?'ul':'ol';if(lista!==t){zar();lista=t;o+=`<${t}>`}o+=`<li>${sor(p[2])}</li>`}
    else if(l.startsWith('## '))o+=`<h3>${sor(l.slice(3))}</h3>`;else if(l.trim())o+=`<p>${sor(l)}</p>`}
  zar();return o};
const olvas=md=>{const B={},T=[];for(const r of md.replace(/\r/g,'').split(/\n(?=[@#] )|\n(?=@)/)){const[f,...L]=r.trim().split('\n'),m=f.match(/^([@#]) ?(\w+) \| ([^|]+?)(?: \| (.*))?$/);if(!m)continue;
    if(m[1]==='@')B[m[2]]={cim:m[3],sz:L.map(sor).join(' ')};else T.push({id:m[2],cim:m[3],szo:[m[3],m[4]||'',...L].join(' ').replace(/\[\[(.+?)\]\]/g,(_,k)=>Nyelv.tr(k)),html:torzs(L)})}
  return{B,T}};
let szoveg=null;
const hoz=()=>szoveg??=(async()=>{for(const l of[Nyelv.lang,'en','hu']){const r=await fetch(`sugo/${l}.md`).catch(()=>null);if(r?.ok)return olvas(await r.text())}szoveg=null;throw new Error(t('A súgó szövege nem töltődött be.'))})();

/* ---- a panel ---- */
const LEPTEMA={st:'stilus',ha:'hatter',za:'zaj',el:'eles',cs:'csillagok',fe:'fenyek',sz:'szinek',ke:'kevero',va:'vagas'},LAPTEMA={tervezo:'egbolt',egbolt:'egbolt',statisztika:'egbolt',feldolgozas:'feldolgozas'};
/* ahol a felhasználó épp van, ahhoz tartozó téma */
const itt=()=>{const a=location.hash.replace(/^#\/?/,'').split('/');if(!$('#beall').hidden)return'beallitasok';if(a[0]!=='p')return LAPTEMA[a[0]]||'';const m=window.project.most;return m==='kidolgozas'?LEPTEMA[window.project.ed?.l]||'stilus':m==='kivitel'?'kivitel':m==='feldolgozas'?'feldolgozas':'kepek'};
const P=document.createElement('aside');P.id='sugo';P.hidden=true;P.setAttribute('aria-label','Súgó');document.body.append(P);
let hol='',kovet=true,X=null,honnan=null;
const sima=s=>s.toLowerCase().normalize('NFD').replace(/[\u0300-\u036f]/g,'');
const lista=q=>{const sz=sima(q).split(/\s+/).filter(Boolean),T=X.T.map(t=>({t,n:sz.every(k=>sima(t.cim).includes(k))?2:sz.every(k=>sima(t.szo).includes(k))?1:0})).filter(r=>r.n||!sz.length);T.sort((a,b)=>sz.length?b.n-a.n:0);
  $('.sgl',P).innerHTML=(sz.length?'':'<button class="btn pri" data-bem>Bemutató indítása</button>')+(T.length?T.map(({t})=>`<button class="sgt" data-tema="${t.id}" translate="no">${esc(t.cim)}</button>`).join(''):'<p class="mut">Erre nincs találat. Próbáld más szóval.</p>')};
const tema=(id,kezi)=>{const t=X.T.find(q=>q.id===id);hol=t?id:'';if(kezi)kovet=false;$('.sgv',P).hidden=!t;$('.sgk',P).hidden=!!t;const d=$('.sgl',P);
  if(!t){lista($('.sgb',P).value);return}$('.sgb',P).value='';
  const i=X.T.indexOf(t),k=X.T[i+1];d.innerHTML=`<article translate="no"><h2>${esc(t.cim)}</h2>${t.html}</article>${k?`<button class="sgt kov" data-tema="${k.id}"><span class="sm mut">Következő</span> <span translate="no">${esc(k.cim)}</span></button>`:''}`;P.scrollTop=0};
const nyit=async id=>{try{X=await hoz()}catch(e){return say(e.message)}
  if(P.hidden)honnan=document.activeElement;P.hidden=false;document.body.classList.add('sugoval');$('#sg').setAttribute('aria-expanded','true');
  P.innerHTML=`<div class="sor2"><button class="lk sgv" hidden>‹ <span>Minden téma</span></button><h2 class="sgk">Súgó</h2><button class="btn ic" data-x aria-label="Bezárás">×</button></div><input type="text" role="searchbox" class="sgb" placeholder="Keresés a súgóban" aria-label="Keresés a súgóban" autocomplete="off"><div class="sgl"></div>`;
  $('[data-x]',P).onclick=zar;$('.sgv',P).onclick=()=>{kovet=false;tema('');$('.sgb',P).focus()};$('.sgb',P).oninput=()=>{kovet=false;tema('')};
  kovet=id===undefined;tema(id??itt());(hol?$('[data-x]',P):$('.sgb',P)).focus()};
const zar=()=>{if(P.hidden)return;P.hidden=true;document.body.classList.remove('sugoval');$('#sg').setAttribute('aria-expanded','false');if(honnan?.isConnected)honnan.focus()};
P.addEventListener('click',e=>{const b=e.target.closest('[data-tema]');if(b)tema(b.dataset.tema,true);if(e.target.closest('[data-bem]')){zar();bemutato()}});
/* amíg a felhasználó nem választ maga témát, a panel követi, hol jár */
const mozdul=()=>{if(!P.hidden&&kovet&&X){const i=itt();if(i!==hol)tema(i)}};
document.addEventListener('click',e=>{if(e.target.closest('#sg,[data-sugo]'))P.hidden?nyit():zar()});
document.addEventListener('keydown',e=>{if(e.key==='Escape'&&!e.defaultPrevented&&!document.querySelector('dialog[open]'))zar();if(e.key==='F1'){e.preventDefault();P.hidden?nyit():zar()}});
addEventListener('hashchange',()=>setTimeout(mozdul,0));

/* ---- bemutató: a valódi felületet emeli ki, lépésről lépésre ---- */
const p=()=>state()?.projektek.find(q=>q.minta),ed=()=>window.project.ed,keszul=()=>['sor','fut'].includes(p()?.allapot);
/* cel: amit kiemel; lap: a projekt melyik lapján; lep: a kidolgozás melyik lépésén; kesz: mikor lép tovább magától; var: addig nem is lehet továbblépni */
const LEP=[{id:'udv',kozep:1},{id:'kepek',lap:'kepek',cel:'#ses .ses',sotet:1},{id:'kalib',lap:'kepek',cel:'#ses .slots',sotet:1},
  {id:'indit',lap:'feldolgozas',cel:'#indit',sotet:1,kesz:()=>p()?.allapot!=='indithato'},{id:'fut',lap:'feldolgozas',cel:'#indit',kesz:()=>p()?.kep&&!keszul(),var:1},
  {id:'lepesek',lap:'kidolgozas',cel:'#lsor'},{id:'sablon',lap:'kidolgozas',lep:'st',cel:'#sabl',kesz:()=>!!ed()?.valtozott()},{id:'zaj',lap:'kidolgozas',lep:'za',cel:'#ed section[data-l=za]'},
  {id:'csillag',lap:'kidolgozas',lep:'cs',cel:'#ed section[data-l=cs]'},{id:'elotte',lap:'kidolgozas',cel:'#eold'},{id:'ment',lap:'kidolgozas',cel:'#esave',kesz:()=>!!p()?.szerkesztve&&!ed()?.valtozott()&&!ed()?.mentes},
  {id:'kivitel',lap:'kivitel',cel:'#dl'},{id:'vege',kozep:1}];
let n=-1,K=null,F=null,ora=0,volt=false;
const jegyez=v=>{try{localStorage.setItem('bemutato',v)}catch{}};
const le=v=>{clearInterval(ora);K?.remove();F?.remove();K=F=null;n=-1;jegyez(v)};
/* a kártya a kiemelt rész mellé kerül, oda, ahol elfér és nem takarja */
const hely=()=>{if(!K)return;const s=LEP[n];if(s.kozep)return;const e=$$(s.cel).find(q=>q.offsetParent!==null&&q.getBoundingClientRect().width),w=innerWidth,h=innerHeight,a=K.offsetWidth,b=K.offsetHeight,g=14;
  F.hidden=!e;if(!e){K.style.left=(w-a)/2+'px';K.style.top=(h-b)/2+'px';return}
  const r=e.getBoundingClientRect(),x0=Math.max(4,r.left-6),y0=Math.max(4,r.top-6),x1=Math.min(w-4,r.right+6),y1=Math.min(h-4,r.bottom+6);F.style.cssText=`left:${x0}px;top:${y0}px;width:${x1-x0}px;height:${y1-y0}px`;
  const kx=Math.min(w-a-g,Math.max(g,(x0+x1-a)/2)),ky=Math.min(h-b-g,Math.max(g,y0)),J=[[kx,y1+g],[kx,y0-b-g],[x0-a-g,ky],[x1+g,ky]].find(([x,y])=>x>=g&&y>=g&&x+a<=w-g&&y+b<=h-g)||[g,h-b-g];
  K.style.left=J[0]+'px';K.style.top=J[1]+'px'};
const figyel=()=>{if(!K)return;const s=LEP[n];hely();if(!s.kesz)return;const k=!!s.kesz();if(s.var)$('[data-tov]',K).disabled=!k;if(k&&!volt){volt=true;const i=n;setTimeout(()=>{if(n===i&&K)lepj(n+1)},s.var?900:1400)}};
const lepj=async i=>{const s=LEP[i],q=p();if(!s)return le('kesz');if(i>0&&!q)return le('nem');
  n=i;clearInterval(ora);const cel=s.lap&&`#/p/${q.slug}/${s.lap}`;if(cel&&location.hash!==cel)location.hash=cel;
  if(s.lap==='kidolgozas')for(let k=0;k<60&&!ed();k++){await new Promise(r=>setTimeout(r,100));if(n!==i)return}
  if(s.lep)$(`[data-lep=${s.lep}]`)?.click();await new Promise(r=>setTimeout(r,60));if(n!==i)return;
  const b=X.B[s.id],utolso=i===LEP.length-1;K?.remove();F?.remove();F=document.createElement('div');F.className='bemf'+(s.sotet||s.kozep?' sotet':'');F.hidden=!!s.kozep;K=document.createElement('section');K.className='bem'+(s.kozep?' kozep':'');K.setAttribute('role','dialog');K.setAttribute('aria-label',t('Bemutató'));
  K.innerHTML=`<div class="bemt" translate="no"><h2>${esc(b.cim)}</h2><p>${b.sz}</p></div>${i?'':`<label class="bemny sm mut"><span>Nyelv</span> <select translate="no">${Object.entries(Nyelv.NYELVEK).map(([k,v])=>`<option value="${k}"${Nyelv.lang===k?' selected':''}>${v}</option>`).join('')}</select></label>`}<div class="bemg">${i&&!utolso?`<span class="sm mut num">${i} / ${LEP.length-2}</span>`:'<span></span>'}${!i?'<button class="btn" data-ki3>Most nem</button><button class="btn pri" data-tov>Mutasd meg</button>':utolso?'<button class="btn" data-tor>Mintaprojekt törlése</button><button class="btn pri" data-tov>Megtartom</button>':`<button class="lk sm" data-ki3>Kilépés</button>${i>1?'<button class="btn" data-viss>Vissza</button>':''}<button class="btn pri" data-tov>Tovább</button>`}</div>`;
  if(s.kozep){const d=document.createElement('div');d.className='bemh';document.body.append(d);d.append(K);K.remove=()=>d.remove()}else document.body.append(F,K);
  const c=s.cel&&$(s.cel);c?.scrollIntoView({block:'nearest'});volt=!!s.kesz?.();if(s.var)volt=false;hely();ora=setInterval(figyel,160);
  $$('[data-ki3]',K).forEach(q=>q.onclick=()=>le(i?'felbe':'nem'));const v=$('[data-viss]',K);if(v)v.onclick=()=>lepj(i-1-(LEP[i-1].var?1:0));
  const ny=$('select',K);if(ny)ny.onchange=()=>Nyelv.valt(ny.value);
  const tor=$('[data-tor]',K);if(tor)tor.onclick=async()=>{tor.disabled=true;try{await api('api/projekt/'+p().slug,'DELETE');le('kesz');window.project.slug=null;location.hash='#/';await load()}catch(e){say(e.message);tor.disabled=false}};
  const tov=$('[data-tov]',K);tov.onclick=i?()=>{if(utolso)location.hash='#/';lepj(i+1)}:indul;tov.focus({preventScroll:true})};
/* a mintaprojekt elkészítése, aztán az első lépés */
const indul=async()=>{const b=$('[data-tov]',K);b.disabled=true;const k=$('.bemg span',K);k.textContent=t('Rajzolom a mintaképeket…');try{await api('api/minta','POST',{nev:t('Mintagalaxis')});await load();if(K)lepj(1)}catch(e){k.textContent='';b.disabled=false;say(e.message)}};
const bemutato=async()=>{if(K)return;if(ed()?.valtozott())return say('Előbb mentsd el a változtatásaidat.');try{X=await hoz()}catch(e){return say(e.message)}lepj(0)};
addEventListener('resize',hely);addEventListener('scroll',hely,true);
/* első indításkor, amíg nincs egy projekt sem, magától felajánlja */
const elso=()=>{let v;try{v=localStorage.getItem('bemutato')}catch{}if(!v&&!state()?.projektek.length)bemutato()};
return{nyit,zar,mozdul,bemutato,elso,olvas}})();
