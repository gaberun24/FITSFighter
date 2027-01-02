'use strict';
{
const $=(s,r=document)=>r.querySelector(s), $$=(s,r=document)=>[...r.querySelectorAll(s)];
const esc=s=>String(s??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const hu=(n,d=1)=>Number(n||0).toLocaleString(LOC,{maximumFractionDigits:d,minimumFractionDigits:0});
const h=s=>(s||0)/3600, dur=s=>s<3600?hu(s/60,0)+' perc':hu(h(s))+' óra';
const left=s=>{const m=Math.max(1,Math.round(s/60));return m<10?`${m} perc`:m<90?`${Math.round(m/5)*5} perc`:(()=>{const q=Math.round(m/10)*10,o=Math.floor(q/60),r=q%60;return o+' óra'+(r?` ${r} perc`:'')})()};
const when=t=>{const d=new Date(t*1000),n=new Date(),k=Math.round((new Date(d.getFullYear(),d.getMonth(),d.getDate())-new Date(n.getFullYear(),n.getMonth(),n.getDate()))/864e5);return(k===0?'ma ':k===1?'holnap ':d.toLocaleDateString(LOC,{month:'long',day:'numeric'})+' ')+clock(t)};
const eta=p=>!p||!['fut','sor'].includes(p.allapot)?'':p.hatra==null?'A hátralévő idő az első adag után látszik.':`Még kb. ${left(p.hatra)}${p.kesz_ekkor?`, kész kb. ${when(p.kesz_ekkor)}`:''}`;
const p2=n=>String(n).padStart(2,'0');
const clock=t=>{const d=new Date(t*1000);return p2(d.getHours())+':'+p2(d.getMinutes())};
const utc=s=>new Date(s.slice(0,19)+'Z'), local=s=>{const d=utc(s);return p2(d.getHours())+':'+p2(d.getMinutes())}, helyinap=s=>{const d=utc(s);return`${d.getFullYear()}-${p2(d.getMonth()+1)}-${p2(d.getDate())}`};
const day=s=>Nyelv.lang==='hu'?s.replaceAll('-','. ')+'.':s;
const rad=Math.PI/180;
let D=null, minutes=22*60, sort='sor', sel=null, down=false;

/* a lap saját hibái, hogy a hibajelentésbe bekerülhessenek */
const lapHibak=window.lapHibak=[],lapHiba=t=>{const d=new Date();lapHibak.push(`[${p2(d.getHours())}:${p2(d.getMinutes())}] ${String(t).replaceAll(location.origin,'').slice(0,600)}`);if(lapHibak.length>8)lapHibak.shift()};
addEventListener('error',e=>lapHiba(e.message?`${e.message} (${e.filename}:${e.lineno}:${e.colno})`:'betöltési hiba'));addEventListener('unhandledrejection',e=>lapHiba(e.reason?.stack||e.reason));
async function api(path,method='GET',body){
  const r=await fetch(path,{method,headers:method==='GET'?{}:{'X-FF':'1','Content-Type':'application/json'},body:body?JSON.stringify(body):undefined});
  if(!r.ok){if(r.status>=500)lapHiba(`${method} ${path} ${r.status}`);let t='A program hibát jelzett';try{const j=await r.json();if(typeof j.detail==='string')t=j.detail}catch{}throw new Error(t)}
  return r.json()}
const say=t=>{const e=$('#toast');e.textContent=t;e.classList.add('on');clearTimeout(say.t);say.t=setTimeout(()=>e.classList.remove('on'),4000)};
const act=async(f,ok)=>{try{await f();if(ok)say(ok);await load()}catch(e){say(e.message)}};

/* ---- csillagok: RA óra, Dec fok, fényesség ---- */
const S={dub:[11.062,61.75,1.8],mer:[11.031,56.38,2.4],phe:[11.897,53.69,2.4],meg:[12.257,57.03,3.3],ali:[12.9,55.96,1.8],miz:[13.399,54.93,2.2],alk:[13.792,49.31,1.9],pol:[2.53,89.26,2],koc:[14.845,74.16,2.1],phk:[15.345,71.83,3],umz:[15.734,77.79,4.3],ume:[16.766,82.04,4.2],umd:[17.537,86.59,4.4],caf:[.153,59.15,2.3],sch:[.675,56.54,2.2],nav:[.945,60.72,2.4],ruc:[1.43,60.24,2.7],seg:[1.907,63.67,3.4],ald:[21.31,62.59,2.5],alf:[21.478,70.56,3.2],err:[23.656,77.63,3.2],cei:[22.828,66.2,3.5],cez:[22.181,58.2,3.4],mir:[3.405,49.86,1.8],alg:[3.136,40.96,2.1],pee:[3.964,40.01,2.9],pez:[3.902,31.88,2.9],peg:[3.08,53.51,2.9],ped:[3.715,47.79,3],alp:[.14,29.09,2.1],mrc:[1.162,35.62,2.1],alm:[2.065,42.33,2.1],and:[.655,30.86,3.3],mkb:[23.079,15.21,2.5],sct:[23.063,28.08,2.4],agb:[.221,15.18,2.8],eni:[21.736,9.88,2.4],ham:[2.12,23.46,2],she:[1.911,20.81,2.6],ade:[4.599,16.51,.9],eln:[5.438,28.61,1.7],alc:[3.791,24.11,2.9],taz:[5.627,21.14,3],tag:[4.33,15.63,3.7],tae:[4.477,19.18,3.5],cap:[5.278,46,.1],men:[5.992,44.95,1.9],aut:[5.995,37.21,2.6],aui:[4.95,33.17,2.7],bet:[5.919,7.41,.5],bel:[5.419,6.35,1.6],ank:[5.679,-1.94,1.8],anl:[5.604,-1.2,1.7],mnt:[5.533,-.3,2.2],sai:[5.796,-9.67,2.1],rig:[5.242,-8.2,.1],cas:[7.577,31.89,1.6],plx:[7.755,28.03,1.1],alh:[6.629,16.4,1.9],meb:[6.732,25.13,3],tej:[6.383,22.51,2.9],was:[7.335,21.98,3.5],pro:[7.655,5.22,.4],gom:[7.453,8.29,2.9],sir:[6.752,-16.72,-1.5],mrz:[6.378,-17.96,2],wez:[7.14,-26.39,1.8],adh:[6.977,-28.97,1.5],alu:[7.402,-29.3,2.4],reg:[10.14,11.97,1.4],den:[11.818,14.57,2.1],agi:[10.333,19.84,2],zos:[11.235,20.52,2.6],che:[11.237,15.43,3.3],lee:[9.764,23.77,3],leh:[10.122,16.76,3.5],lez:[10.278,23.42,3.4],lem:[9.879,26.01,3.9],aph:[9.46,-8.66,2],spi:[13.42,-11.16,1],por:[12.694,-1.45,2.7],vin:[13.036,10.96,2.8],vid:[12.927,3.4,3.4],crg:[12.263,-17.54,2.6],crb:[12.573,-23.4,2.6],crd:[12.498,-16.52,2.9],cre:[12.169,-22.62,3],arc:[14.261,19.18,0],iza:[14.75,27.07,2.4],nek:[15.032,40.39,3.5],sgn:[14.535,38.31,3],bod:[15.258,33.31,3.5],muf:[13.911,18.4,2.7],bor:[14.531,30.37,3.6],cor:[12.934,38.32,2.9],apc:[15.578,26.71,2.2],cbb:[15.464,29.11,3.7],cbg:[15.713,26.3,3.8],kor:[16.504,21.49,2.8],hez:[16.688,31.6,2.8],het:[16.715,38.92,3.5],hep:[17.251,36.81,3.2],hee:[17.005,30.93,3.9],hed:[17.251,24.84,3.1],veg:[18.616,38.78,0],shl:[18.835,33.36,3.5],sul:[18.982,32.69,3.2],dnb:[20.69,45.28,1.3],sad:[20.37,40.26,2.2],alb:[19.512,27.96,3.1],cyd:[19.75,45.13,2.9],cye:[20.77,33.97,2.5],alt:[19.846,8.87,.8],tar:[19.771,10.61,2.7],als:[19.922,6.41,3.7],aqz:[19.09,13.86,3],aqd:[19.425,3.11,3.4],aql:[19.104,-4.88,3.4],aqt:[20.188,-.82,3.2],ras:[17.582,12.56,2.1],ope:[17.173,-15.72,2.4],opz:[16.619,-10.57,2.6],opd:[16.239,-3.69,2.7],opb:[17.725,4.57,2.8],opk:[16.961,9.38,3.2],ant:[16.49,-26.43,1],gra:[16.091,-19.81,2.6],dsc:[16.006,-22.62,2.3],scp:[15.981,-26.11,2.9],sce:[16.836,-34.29,2.3],sha:[17.56,-37.1,1.6],nun:[18.921,-26.3,2],kau:[18.403,-34.38,1.8],kme:[18.35,-29.83,2.7],kbo:[18.466,-25.42,2.8],asc:[19.044,-29.88,2.6],sgp:[18.761,-26.99,3.2],sgt:[19.116,-27.67,3.3],sgg:[18.097,-30.42,3],fom:[22.961,-29.62,1.2],dip:[.726,-17.99,2],mkr:[3.038,4.09,2.5],elt:[17.943,51.49,2.2],rst:[17.507,52.3,2.8],drh:[16.4,61.51,2.7],drz:[17.146,65.71,3.2],dri:[15.416,58.97,3.3],thu:[14.073,64.38,3.7],drk:[12.558,69.79,3.9],drl:[11.523,69.33,3.8],drd:[19.209,67.66,3.1],drc:[18.351,72.73,3.6],dal:[21.784,-16.13,2.9],dab:[20.35,-14.78,3.1],ssu:[21.526,-5.57,2.9],sme:[22.096,-.32,2.9],cur:[5.131,-5.09,2.8],arn:[5.546,-17.82,2.6],nih:[5.471,-20.76,2.8]};
const L=['dub mer phe meg dub','meg ali miz alk','pol umd ume umz koc phk umz','caf sch nav ruc seg','ald alf err cei cez ald','alf cei','peg mir ped pee pez','mir alg','alp and mrc alm','mkb sct alp agb mkb eni','ham she','eln tae tag ade taz','cap men aut eln aui cap','bet bel mnt anl ank bet','ank sai rig mnt','cas meb tej','plx was alh','was meb','pro gom','mrz sir wez adh','wez alu','reg leh agi lez lem lee','agi zos den che reg','zos che','spi por vid vin','crg crd crb cre crg','muf arc iza bod nek sgn bor arc','cbb apc cbg','kor hez het hep hee hez','hee hed','veg shl sul','dnb sad alb','cyd sad cye','tar alt als','aqz alt aqt','alt aqd aql','ras opb ope opz opd opk ras','gra dsc scp','dsc ant sce sha','sgg kme kau asc sgt nun sgp kbo kme','asc sgp kme','elt rst drh dri thu drk drl','drh drz drc drd elt','dal dab','ssu sme','arn nih'];

/* ---- égbolt ---- */
let LAT=47*rad, LON=17;
const base=()=>{const d=new Date();if(d.getHours()<12)d.setDate(d.getDate()-1);d.setHours(0,0,0,0);return d};
const at=m=>new Date(base().getTime()+m*6e4), jd=d=>d.getTime()/864e5+2440587.5;
const lst=d=>(((280.46061837+360.98564736629*(jd(d)-2451545)+LON)%360)+360)%360;
const szabad=(p,d)=>Egbolt.free(p,d,D.hely.lat,D.hely.lon,Egbolt.horizon(D.hely.horizont));
const altOf=(ra,dec,d)=>Math.asin(Math.sin(LAT)*Math.sin(dec*rad)+Math.cos(LAT)*Math.cos(dec*rad)*Math.cos((lst(d)-ra)*rad))/rad;
const sun=d=>{const n=jd(d)-2451545,g=(357.528+.9856003*n)*rad,l=(280.46+.9856474*n+1.915*Math.sin(g)+.02*Math.sin(2*g))*rad,e=23.439*rad;return altOf(Math.atan2(Math.cos(e)*Math.sin(l),Math.cos(l))/rad,Math.asin(Math.sin(e)*Math.sin(l))/rad,d)};
const hm=m=>p2(Math.floor(m/60)%24)+':'+p2(m%60);
const seen={};
function visible(p){
  if(p.ra==null)return{h:0,t:''};
  const key=base().getTime()+p.slug+JSON.stringify(D.hely);if(seen[key])return seen[key];
  const runs=[];for(let m=16*60;m<=32*60;m+=15){const d=at(m);if(sun(d)<-12&&szabad(p,d)){const r=runs[runs.length-1];if(r&&m-r[1]===15)r[1]=m;else runs.push([m,m])}}
  return seen[key]={h:runs.reduce((s,r)=>s+r[1]-r[0],0)/60,t:runs.filter(r=>r[1]>r[0]).map(r=>hm(r[0])+'–'+hm(r[1])).join(', ')}}
const C=360,R=338,rr=dec=>(90-dec)/135*R;
const xy=(ra,dec,T)=>{const q=(ra-T)*rad,r=rr(dec);return[C-r*Math.sin(q),C+r*Math.cos(q)]};
const altaz=(az,al)=>{const A=az*rad,a=al*rad,sd=Math.sin(LAT)*Math.sin(a)+Math.cos(LAT)*Math.cos(a)*Math.cos(A),H=Math.atan2(-Math.sin(A)*Math.cos(a),(Math.sin(a)-Math.sin(LAT)*sd)/Math.cos(LAT))/rad;return xy(-H,Math.asin(sd)/rad,0)};
const ring=al=>{let s='';for(let a=0;a<360;a+=3)s+=(a?'L':'M')+altaz(a,typeof al==='number'?al:Math.max(0,al(a))).map(v=>v.toFixed(1)).join(' ');return s+'Z'};
function sky(){
  const T=lst(at(minutes)),hz=Egbolt.horizon(D.hely.horizont);let o=`<circle cx="${C}" cy="${C}" r="${R}" fill="#0f242c"/><path d="${ring(0)}" fill="${hz?'#4a4433':'#1a4350'}"/>${hz?`<path d="${ring(hz)}" fill="#1a4350"/>`:''}<path d="${ring(30)}" fill="#22596a"/>`;
  for(const q of[60,30,0,-30])o+=`<circle cx="${C}" cy="${C}" r="${rr(q)}" fill="none" stroke="#fff" stroke-opacity=".09"/>`;
  for(const l of L)o+=`<polyline fill="none" stroke="#bfe3ea" stroke-opacity=".32" points="${l.split(' ').map(k=>xy(S[k][0]*15,S[k][1],T).map(v=>v.toFixed(1)).join(',')).join(' ')}"/>`;
  for(const k in S){const[x,y]=xy(S[k][0]*15,S[k][1],T);o+=`<circle cx="${x.toFixed(1)}" cy="${y.toFixed(1)}" r="${Math.max(1,3.9-.75*S[k][2]).toFixed(1)}" fill="#f4f6ee"/>`}
  for(const[a,t]of[[0,'É'],[90,'K'],[180,'D'],[270,'Ny']]){const[x,y]=altaz(a,0);o+=`<text x="${x+(a===90?16:a===270?-20:0)}" y="${y+(a===180?-10:a===0?22:5)}" text-anchor="middle" font-size="16" font-weight="700" fill="#fff">${t}</text>`}
  const[tx,ty]=altaz(262,30);o+=`<text x="${tx-6}" y="${ty+5}" text-anchor="end" font-size="14" fill="#d7e9ec">30°</text>`;
  const items=D.projektek.filter(p=>p.ra!=null&&p.dec>-45).map(p=>({p,q:xy(p.ra,p.dec,T)})).sort((a,b)=>a.q[1]-b.q[1]);
  const box=items.map(({q:[x,y]})=>[x-11,y-11,x+11,y+11]);
  for(const a of[0,90,180,270]){const[x,y]=altaz(a,0);box.push(a===0?[x-9,y+7,x+9,y+25]:a===180?[x-9,y-25,x+9,y-5]:a===90?[x+5,y-10,x+27,y+8]:[x-32,y-10,x-8,y+8])}
  const over=b=>box.reduce((s,c)=>s+Math.max(0,Math.min(b[2],c[2])-Math.max(b[0],c[0]))*Math.max(0,Math.min(b[3],c[3])-Math.max(b[1],c[1])),0);
  for(const{p,q:[x,y]}of items){const w=p.nev.length*8.6;let best;
    for(const[dx,dy,an]of[[15,5,'start'],[-15,5,'end'],[0,-16,'middle'],[0,27,'middle'],[12,-11,'start'],[-12,-11,'end'],[12,22,'start'],[-12,22,'end']]){const l=x+dx-(an==='end'?w:an==='middle'?w/2:0),b=[l,y+dy-14,l+w,y+dy+3],v=over(b)+(l<4||l+w>716?900:0);if(!best||v<best.v)best={v,b,dx,dy,an};if(!v)break}
    box.push(best.b);
    o+=`<a class="tgt${sel===p.slug?' on':''}" href="#/p/${p.slug}" data-id="${p.slug}" aria-label="${esc(p.nev)}, ${esc(p.szuro)}"><circle cx="${x}" cy="${y}" r="16" fill="transparent"/><circle class="r" cx="${x}" cy="${y}" r="9" fill="${p.allapot==='csak_stack'?'#0f242c':'#b9543a'}" stroke="#fff" stroke-width="2"/><text x="${x+best.dx}" y="${y+best.dy}" text-anchor="${best.an}">${esc(p.nev)}</text></a>`}
  return o}

/* ---- közös darabok ---- */
const IC={kesz:['Naprakész','var(--good)','<path d="M3 8.500l3.200 3.200L13 5" fill="none" stroke="currentColor" stroke-width="2.400"/>'],fut:['Stackelés fut','#6fd8c8','<path d="M4 2.500l9 5.500-9 5.500z" fill="currentColor"/>'],sor:['Sorban áll','var(--mut)','<circle cx="8" cy="8" r="5.500" fill="none" stroke="currentColor" stroke-width="2"/><path d="M8 5v3.300l2 1.300" fill="none" stroke="currentColor" stroke-width="1.800"/>'],figyelem:['Figyelmet kér','var(--warn)','<path d="M8 1.500l7 12.500H1z" fill="currentColor"/><path d="M8 6v4M8 11.200v1.500" stroke="#15191b" stroke-width="1.700"/>'],hiba:['Hiba','var(--warn)','<path d="M8 1.500l7 12.500H1z" fill="currentColor"/><path d="M8 6v4M8 11.200v1.500" stroke="#15191b" stroke-width="1.700"/>'],indithato:['Indításra vár','var(--warn)','<path d="M4 2.500l9 5.500-9 5.500z" fill="none" stroke="currentColor" stroke-width="1.800"/>'],ures:['Üres','var(--mut)','<rect x="2.500" y="2.500" width="11" height="11" rx="2" fill="none" stroke="currentColor" stroke-width="2" stroke-dasharray="3 2"/>'],csak_stack:['Csak kész stack','var(--mut)','<rect x="2.500" y="2.500" width="11" height="11" rx="2" fill="none" stroke="currentColor" stroke-width="2"/>']};
const st=p=>{const[t,c,i]=IC[p.allapot];return`<span class="st"><svg width="16" height="16" viewBox="0 0 16 16" style="color:${c}" aria-hidden="true">${i}</svg>${p.ujraszamol&&p.allapot!=='kesz'?'Újraszámolás':t}</span>`};
const pct=(a,b)=>b>0?Math.max(0,Math.min(100,a/b*100)):0;
const bar=(v,l,cls='',v2=0)=>`<span class="bar ${cls}" role="progressbar" aria-label="${l}" aria-valuemin="0" aria-valuemax="100" aria-valuenow="${Math.round(v)}"><i style="width:${v}%"></i>${v2>0.3?`<i style="width:${Math.min(v2,100-v)}%"></i>`:''}</span>`;
const light=p=>bar(pct(p.jo_mp,p.cel*3600),'Stackben lévő fény a célhoz képest','l',pct(p.mp-p.jo_mp,p.cel*3600));
const pic=(p,n)=>`kep/${p.slug}/${n}.jpg?v=${p.kep}`;
const row=p=>`<a class="row" href="#/p/${p.slug}" data-id="${p.slug}">${p.kep?`<img src="${pic(p,'kicsi')}" alt="">`:'<img alt="" src="data:image/gif;base64,R0lGODlhAQABAAAAACH5BAEKAAEALAAAAAABAAEAAAICTAEAOw==">'}<div><div class="rt"><span><b>${esc(p.nev)}</b> <span class="mut sm">${esc([p.alias,p.szuro].filter(Boolean).join(', '))}</span></span>${st(p)}</div>${p.allapot!=='csak_stack'?`
<div class="m"><span class="mut">Fény</span>${light(p)}<span class="num">${hu(h(p.jo_mp))} / ${hu(p.cel)} óra</span></div>
<div class="m"><span class="mut">Feldolgozva</span>${bar(pct(p.kesz,p.db),'Feldolgozott képek')}<span class="num">${p.kesz} / ${p.db} kép</span></div>
${p.miert?`<div class="sm" style="margin-top:6px">${esc(p.miert)}</div>`:p.hatra!=null&&eta(p)?`<div class="sm mut num" style="margin-top:6px">${eta(p)}</div>`:''}`:`<div class="sm mut">${p.mp?hu(h(p.mp))+' óra fény, ':''}${p.db} kép. A nyers képek nincsenek meg, ezért nem bővíthető.</div>`}</div></a>`;
const working=()=>D.dolgozo.allapot==='dolgozik'&&D.dolgozo.projekt;
const nowline=()=>{const w=D.dolgozo;if(down)return'A program nem válaszol.';if(w.allapot==='nem fut')return'A feldolgozó nem fut.';if(w.allapot==='új képek felvétele')return`Új képek felvétele: ${w.kesz} / ${w.ossz}.`;if(working()&&!w.adagok&&w.fazis)return`${w.nev}: ${w.fazis}${w.ossz?` (${w.kesz} / ${w.ossz})`:''}.`;if(working())return`${w.nev}: ${w.adag}. adag a ${w.adagok} adagból, ${w.fazis||'indul'}${w.ossz?` (${w.kesz} / ${w.ossz})`:''}.`;
  if(D.szunet)return'A feldolgozás szünetel.';if(w.varakozo)return`${w.varakozo} új fájl érkezik, a másolás végét várja.`;if(!D.munkaidoben&&D.projektek.some(p=>p.allapot==='sor'))return`Munkaidőn kívül van, ${D.munkaido.slice(0,5)}-kor folytatja.`;return'Minden kép fel van dolgozva.'};

/* ---- áttekintés ---- */
const sorts={sor:()=>0,light:(a,b)=>b.jo_mp-a.jo_mp,miss:(a,b)=>a.jo_mp/a.cel-b.jo_mp/b.cel,vis:(a,b)=>visible(b).h-visible(a).h,nev:(a,b)=>a.nev.localeCompare(b.nev,LOC,{numeric:true})};
const home={
  open(){
    $('#app').innerHTML=`<div class="lead"><h1 id="sum"></h1><p class="mut" id="nowline"></p><p id="ma"></p></div><div class="over"><div class="map">
<p class="sm mut" id="nh" hidden><span>Nincs megadva észlelési hely, ezért közép-európai éggel számolok.</span> <button class="lk" id="nhb">Hely megadása</button></p><svg id="sky" viewBox="0 0 720 720" role="group" aria-label="Égtérkép a projektekkel"></svg>
<div class="time"><b class="num" id="tl"></b><input id="tm" type="range" min="${16*60}" max="${31*60}" step="15" value="${minutes}" aria-label="Időpont ma éjjel"></div>
<p class="sm mut" id="up"></p></div>
<div><div class="lh"><h2>Projektek</h2><select id="sort" aria-label="Rendezés"><option value="sor">Feldolgozási sorrend</option><option value="light">Legtöbb fény elöl</option><option value="miss">Céltól legtávolabb elöl</option><option value="vis">Ma éjjel legtovább látszik</option><option value="nev">Név szerint</option></select></div>
<div id="list"></div><div id="only"></div></div></div>`;
    $('#sort').value=sort;$('#sort').onchange=e=>{sort=e.target.value;this.sig='';this.draw()};
    $('#tm').oninput=e=>{minutes=+e.target.value;this.map()};this.sig='';this.draw()},
  map(){$('#sky').innerHTML=sky();$('#nh').hidden=!!D.hely.nev;$('#nhb').onclick=()=>beallitasok.nyit('hely');$('#tl').textContent=hm(minutes);const hz=!!D.hely.horizont,u=D.projektek.filter(p=>p.ra!=null&&szabad(p,at(minutes))).map(p=>p.nev);$('#up').textContent=hz?(u.length?'Kilátszik a fák és házak fölött: '+u.join(', ')+'.':'Ekkor egyik projekt sem látszik ki.'):u.length?'30° felett van: '+u.join(', ')+'.':'Ekkor egyik projekt sincs 30° felett.'},
  draw(){
    const live=D.projektek.filter(p=>p.allapot!=='csak_stack'),only=D.projektek.filter(p=>p.allapot==='csak_stack');
    $('#sum').textContent=live.length?`${hu(h(live.reduce((a,p)=>a+p.mp,0)))} óra fény, ${hu(live.reduce((a,p)=>a+p.db,0),0)} nyers kép`:'Még nincsenek képek';
    $('#nowline').textContent=(live.length?`${live.length} projekt. `:D.asztali?'Hozz létre egy projektet, és húzd bele a képeidet. ':'Másold a Seestar mappáját a nyers képek közé. ')+nowline();
    const ma=live.length?tonightLine(D):'';if($('#ma').dataset.t!==ma){$('#ma').dataset.t=ma;$('#ma').innerHTML=ma}
    const sig=JSON.stringify([sort,D.projektek]);if(sig===this.sig)return;this.sig=sig;
    $('#list').innerHTML=[...live].sort(sorts[sort]).map(row).join('');
    $('#only').innerHTML=only.length?'<h2 class="sub">Kész stackek nyers képek nélkül</h2>'+only.map(row).join(''):'';
    const key=JSON.stringify([D.hely,D.projektek.map(p=>[p.slug,p.allapot==='csak_stack'])]);if(key!==this.key||!$('#sky').firstChild){this.key=key;this.map()}
    const mark=id=>{sel=id;$$('.tgt').forEach(t=>t.classList.toggle('on',t.dataset.id===id))};
    $$('.row').forEach(r=>{r.onmouseenter=()=>mark(r.dataset.id);r.onmouseleave=()=>mark(null)})}};

/* ---- zajgörbe: jel/zaj arány az összegyűlt fény szerint ---- */
const curve=(G,el)=>{const W=520,H=210,L=44,B=30,T=12,R=14,end=G[G.length-1].mp,X=t=>L+(W-L-R)*t/end,Y=v=>H-B-(H-B-T)*Math.min(1.1,v)/1.1,pts=G.map(g=>[g.mp,1/g.zaj]),path=P=>P.map((p,i)=>(i?'L':'M')+X(p[0]).toFixed(1)+' '+Y(p[1]).toFixed(1)).join(''),th=[...Array(41)].map((_,i)=>[end*i/40,Math.sqrt(i/40)]),hrs=end/3600,st=[.1,.25,.5,1,2,5,10,20].find(q=>hrs/q<=6)||50;
  let g='';for(const v of[0,.5,1])g+=`<path d="M${L} ${Y(v)}H${W-R}" stroke="#2c3336"/><text x="${L-8}" y="${Y(v)+5}" text-anchor="end">${v*100}%</text>`;for(let q=0;q<=hrs+.001;q+=st)g+=`<text x="${X(q*3600)}" y="${H-8}" text-anchor="middle">${hu(q,2)}</text>`;
  el.innerHTML=`<figure class="fig"><svg viewBox="0 0 ${W} ${H}" role="img" aria-label="Jel/zaj arány az összegyűlt órák szerint">${g}<path d="${path(th)}" fill="none" stroke="#a3aca9" stroke-width="2" stroke-dasharray="5 5"/><path d="${path([[0,0],...pts])}" fill="none" stroke="#2ba896" stroke-width="2"/>${pts.map((p,i)=>`<g tabindex="0" data-i="${i}"><circle cx="${X(p[0])}" cy="${Y(p[1])}" r="14" fill="transparent"/><circle cx="${X(p[0])}" cy="${Y(p[1])}" r="4.500" fill="#2ba896" stroke="#111416" stroke-width="2"/></g>`).join('')}</svg>
<figcaption class="sm"><span><i style="background:#2ba896"></i>mért jel/zaj</span><span><i class="ds"></i>várható az idő alapján</span><span class="mut">vízszintesen: óra</span></figcaption><p class="sm num tip" aria-live="polite"></p></figure>`;
  const tip=el.querySelector('.tip'),tell=i=>{const q=G[i];tip.textContent=`${dur(q.mp)}: a mostani jel/zaj ${Math.round(100/q.zaj)}%-a${q.hatar?`, csillagok ${hu(q.hatar)} magnitúdóig`:''}.`};tell(G.length-1);
  el.querySelectorAll('[data-i]').forEach(q=>{q.onmouseenter=q.onfocus=q.onclick=()=>tell(+q.dataset.i)})};

/* ---- letöltés menü ---- */
/* q: a szerkesztő el nem mentett beállításai; nélküle a mentett kép töltődik le */
const downloads=(p,x,q)=>{const L=(f,t,d)=>`<a href="letoltes/${p.slug}${f}" download><b>${t}</b><span class="sm mut">${d}</span></a>`,s=q?'?'+q:'',raw=p.allapot!=='csak_stack';
  return`<details class="menu"><summary class="btn${q?'':' pri'}">Letöltés</summary><div>${x?.szerkesztheto?pictures()+L('/kesz.tif'+s,'Kész kép, 16 bites TIFF','További szerkesztéshez')+L('/retegek.psd'+s,'Photoshop, rétegekben','PSD: az objektum, a csillagok és a keverő rétegei')+L('/csillagtalan.tif'+s,'Csak az objektum','TIFF, csillagok nélkül')+L('/csillagok.tif'+s,'Csak a csillagok','TIFF fekete alapon, maszknak is jó'):''}${L('.fit','Mesterkép','FITS, nyers stack nyújtás nélkül')+(p.ustokos&&raw?L('/ustokos.fit','Üstökös','FITS, a magra igazítva'):'')+(x?.ketsavos&&raw?L('/ha.fit','Hα sáv','FITS, fekete-fehér')+L('/oiii.fit','OIII sáv','FITS, fekete-fehér'):'')}</div></details>`};
document.addEventListener('click',e=>$$('details.menu[open]').forEach(m=>{if(!m.contains(e.target)||e.target.closest('.menu a,.menu [data-ki]'))m.open=false}));
document.addEventListener('keydown',e=>{if(e.key==='Escape')$$('details.menu[open]').forEach(m=>{m.open=false;m.firstElementChild.focus()})});

/* ---- projekt ---- */
const project={
  /* a lapok: Képek és felszerelés, Feldolgozás, Kidolgozás, Kivitel */
  lapok(p){return p.allapot==='csak_stack'?[['kidolgozas','Kidolgozás'],['kivitel','Kivitel']]:[['kepek','Képek és felszerelés'],['feldolgozas','Feldolgozás'],['kidolgozas','Kidolgozás'],['kivitel','Kivitel']]},
  lap(name){const p=this.p,L=this.lapok(p),n=L.some(l=>l[0]===name)?name:p.kep||L.length<3?'kidolgozas':'kepek',i=L.findIndex(l=>l[0]===n);this.most=n;
    $$('[data-lap]').forEach(e=>e.classList.toggle('mas',e.dataset.lap!==n));$('#lapok').innerHTML=L.map((l,k)=>`<a href="#/p/${p.slug}/${l[0]}" ${k===i?'aria-current="step"':''} class="${k<i?'ok':''}"><i aria-hidden="true">${k<i?'✓':k+1}</i><span>${l[1]}</span></a>`).join('');
    document.body.classList.toggle('szerk',n==='kidolgozas'&&!!this.ed);if(n==='kidolgozas'){if(this.x?.szerkesztheto&&!this.ed)this.edit();this.refit?.()}if(n==='kivitel')this.kivitel();if(n==='kepek')this.kepekLap();if(n==='feldolgozas')this.inditas()},
  async open(slug,lap){
    if(this.slug===slug&&$('#lapok')&&this.p)return this.lap(lap);
    this.si=null;this.ses=null;this.slug=slug;this.from=0;this.only='mind';this.x=null;const p=this.p=D.projektek.find(q=>q.slug===slug);if(!p){location.hash='#/';return}
    const raw=p.allapot!=='csak_stack',v=visible(p);
    $('#app').innerHTML=`<div class="pfej"><a class="btn" href="#/">‹ Munkáim</a><h1 translate="no">${esc(p.nev)}</h1><span class="mut">${esc([p.alias,p.szuro].filter(Boolean).join(', '))}</span><span id="st"></span><nav class="lapok" id="lapok" aria-label="A projekt lépései"></nav><div class="eb" id="eb"></div></div>
<div class="proj" data-lap="kidolgozas"><div class="vw"><div class="view" id="view"></div>
<div class="tools"><button class="btn" id="s1" aria-pressed="true">Auto-stretch</button><button class="btn" id="s0" aria-pressed="false">Nyújtás nélkül</button><button class="btn" id="zi" aria-label="Nagyítás">+</button><button class="btn" id="zo" aria-label="Kicsinyítés">−</button><button class="btn" id="zf">Egész kép</button><button class="btn" id="lb" aria-pressed="false" hidden>Feliratok</button><button class="btn" id="lr" aria-pressed="false" hidden>Csillagbölcsők</button><button class="btn" id="lm" aria-pressed="true" hidden>Kisbolygók</button><button class="btn" id="lf" aria-pressed="false" hidden>Fénygörbe</button></div><p class="sm num" id="pos" style="margin-top:10px" hidden></p><p class="sm nn" id="nn" hidden></p><p class="sm mut" style="margin-top:10px" id="src"></p></div>
<div class="ed" id="ed" hidden></div><nav class="lsor" id="lsor" aria-label="A kidolgozás lépései" hidden></nav><div id="side"><dl class="kv"><div><dt>${raw?'Fény a stackben':'Fény'}</dt><dd id="kl"></dd></div><div><dt>${raw?'Nyers képek':'Képek'}</dt><dd id="kn"></dd></div><div><dt>${D.hely.horizont?'Ma éjjel kilátszik':'Ma éjjel 30° felett'}</dt><dd>${v.h?hu(v.h)+' óra':'nem látszik'}<small>${v.t||'sötétben nem emelkedik elég magasra'}</small></dd></div><div><dt>Kép mérete</dt><dd id="kd"></dd></div></dl>
${raw?'':'<p>Ebből csak a kész stack van meg. Megnézhető és letölthető, de új képet csak a nyers képekkel együtt lehet hozzáadni.</p>'}
<div class="tools" style="margin-top:22px"><a class="btn" href="#/p/${p.slug}/kivitel">Kivitel ›</a></div></div></div>
<div data-lap="kivitel"><h2>Mit szeretnél letölteni?</h2><p class="sm mut" style="margin:4px 0 14px" id="kszov">A mentett kidolgozás töltődik le, teljes méretben.</p><div class="info fi" id="kment" style="margin:8px 0 14px" hidden><span>A szerkesztőben el nem mentett változtatásaid vannak. A letöltés ezekkel készül.</span> <button class="btn" id="kmb">Mentés most</button></div><div class="kiv" id="dl"></div></div>
${raw?`<div data-lap="kepek"><div class="ketto"><section><div class="sor2"><h2>Észlelések</h2><button class="btn" id="sesuj" hidden>+ Új észlelés</button></div><p class="sm mut">Minden éjszaka külön észlelés. Bármikor hozzátehetsz újat, akár évek múlva is.</p><div class="info" id="behoz" role="status" hidden></div><div class="info" id="celp" hidden></div><div class="osz" id="ses"></div><button class="drop" id="drop"><b>Egész mappa hozzáadása</b><span class="mut sm">Több éjszaka is lehet benne, dátum és fajta szerint szétválogatom.</span></button>
<div class="osz"><div class="sor2"><h3 style="margin:0">Fény a célhoz</h3><label class="sm">Cél: <input type="number" id="goal" min="1" max="1000" value="${p.cel}" style="width:92px"> óra</label></div><span id="gb"></span><p class="sm mut" id="gt"></p></div></section><section id="gear"></section></div>
<section class="b"><div class="lh"><h2>Képek egyenként</h2><select id="only" aria-label="Szűrés"><option value="mind">Minden kép</option><option value="kizart">Csak a kizártak</option></select></div><p class="sm mut" style="margin-bottom:8px" id="why"></p><div class="scroll"><table><thead><tr><th>Időpont</th><th>Expozíció</th><th>Csillagméret</th><th>Csillagok</th><th>Átlátszóság</th><th>Állapot</th><th></th></tr></thead><tbody id="fr"></tbody></table></div><div class="pager"><button class="btn" id="pp">Előző</button><span class="num" id="pt"></span><button class="btn" id="pn">Következő</button></div></section>
<p style="margin-top:26px"><button class="lk" id="ptorol">Projekt törlése…</button></p><div class="lab" id="lablec"></div></div>
<div data-lap="feldolgozas"><div id="indit"></div><div class="cols"><section class="b"><h2>Hol tart?</h2><div class="hb" id="steps"></div><p class="sm mut" style="margin-top:10px" id="bt"></p></section>
<section class="b"><h2>Mennyit ér minden óra?</h2><div id="depth"></div><div class="hb" id="snr"></div><p class="sm mut" style="margin-top:10px">Jel/zaj arány a mostanihoz képest, azonos égbolttal számolva.</p></section></div>
<section class="b" id="filmb" hidden><h2>Így bukkant elő a zajból</h2><div class="film"><video id="film" controls muted loop playsinline preload="metadata"></video><p class="sm mut">Minden lépés eggyel több adagból áll, azonos nyújtással. <a id="filml" download>Videó letöltése</a> (WebM)</p></div></section>
<section class="b" id="chb" hidden><h2>Változások az égen</h2><div id="ch"></div></section>
<section class="b" id="kbb" hidden><h2>Kisbolygók</h2><div id="kb"></div></section>
<section class="b" id="fgb" hidden><h2>Fénygörbék</h2><div id="fg"></div></section>
<section class="b"><h2>Beállítások</h2><div class="cols"><div><div class="set"><label for="dz">Drizzle 2×<br><span class="sm mut">Finomabb rácsra stackel a képek apró elmozdulásai alapján.</span></label><input type="checkbox" class="sw" id="dz"></div><div class="set"><label for="uk">Üstökös mód<br><span class="sm mut">Külön stack a mozgó üstökösre és a csillagokra. Más célpontnál hagyd kikapcsolva.</span></label><input type="checkbox" class="sw" id="uk"></div><div class="set"><label for="mz">Érzékelő foltjainak levonása<br><span class="sm mut">Sok kép közös mintázatát méri ki, és levonja. Legalább 200 azonos záridejű kép kell hozzá.</span></label><input type="checkbox" class="sw" id="mz"></div><div class="set"><label for="sp">Színes pontok közvetlen stackelése<br><span class="sm mut">Kb. 5%-kal kisebb csillagok, kissé erősebb zaj. Drizzle-nél mindig így működik.</span></label><input type="checkbox" class="sw" id="sp"></div><div class="set"><label for="ap">Alapos pixelszűrés<br><span class="sm mut">Két körben szűr. Akkor kell, ha csík vagy folt marad a képen. Kb. 2,5-szer lassabb.</span></label><input type="checkbox" class="sw" id="ap"></div><p class="sm" id="dzw" style="padding:10px 0" hidden>Drizzle-hez legalább 100 kép ajánlott. Kevesebbnél zajosabb és lyukas lehet a kép.</p></div>
<div><div class="set"><label for="rj">Kiugró pixelek szűrése</label><select id="rj"><option value="3">Normál (3 szigma)</option><option value="2.5">Szigorú (2,5 szigma)</option><option value="4">Enyhe (4 szigma)</option></select></div><div class="set"><label for="wt">Képek súlyozása</label><select id="wt"><option value="zaj_elesseg">Zaj és élesség</option><option value="zaj">Csak zaj</option><option value="egyforma">Egyforma súly</option></select></div><div class="set"><label for="lj">Legjobb képek aránya<br><span class="sm mut">Zaj, átlátszóság és élesség szerint válogat. Akkor segít, ha vegyes az ég vagy az élesség. Egyenletes képeknél csak a zajt növeli, mert a gyengébbek eleve kisebb súlyt kapnak.</span></label><select id="lj"><option value="100">Mind</option><option value="90">Legjobb 90%</option><option value="80">Legjobb 80%</option><option value="70">Legjobb 70%</option><option value="60">Legjobb 60%</option><option value="50">Legjobb 50%</option></select></div><div class="set"><span class="sm mut">A változtatás az egész projektet újraszámolja. A mostani mesterkép addig megmarad.</span><button class="btn" id="re" disabled>Újraszámolás</button></div></div></div></section></div>`:''}`;
    fenygorbek.uj();this.shown=null;this.mk=null;this.dl=null;this.hov=false;this.ed=null;this.viewer();
    if(raw){
      $('#goal').onchange=e=>{const v=+e.target.value;if(v>0)act(()=>api('api/projekt/'+slug,'PATCH',{cel:v}),'A cél mentve.')};
      const set=()=>({drizzle:$('#dz').checked?2:1,szigma:+$('#rj').value,sulyozas:$('#wt').value,ustokos:$('#uk').checked?1:0,mintazat:$('#mz').checked?1:0,szinpont:$('#sp').checked?1:0,alapos:$('#ap').checked?1:0,legjobb:+$('#lj').value}),reset=()=>{$('#dz').checked=this.p.drizzle===2;$('#rj').value=String(this.p.szigma);$('#wt').value=this.p.sulyozas;$('#uk').checked=!!this.p.ustokos;$('#mz').checked=!!this.p.mintazat;$('#sp').checked=!!this.p.szinpont;$('#ap').checked=!!this.p.alapos;$('#lj').value=String(this.p.legjobb)};reset();
      const dirty=()=>{const s=set(),q=this.p;$('#re').disabled=s.drizzle===q.drizzle&&s.szigma===q.szigma&&s.sulyozas===q.sulyozas&&s.ustokos===q.ustokos&&s.mintazat===q.mintazat&&s.szinpont===q.szinpont&&s.alapos===q.alapos&&s.legjobb===q.legjobb;const no=s.drizzle===2&&q.drizzle!==2&&!q.drizzle_fer;if(no)$('#re').disabled=true;$('#dzw').hidden=!(no||s.drizzle===2&&q.db<100);$('#dzw').textContent=no?'Ekkora képhez a drizzle nem fér el a gép memóriájában. Kapcsold ki, és a többi beállítással újraszámolható.':'Drizzle-hez legalább 100 kép ajánlott. Kevesebbnél zajosabb és lyukas lehet a kép.'};
      for(const i of['#dz','#rj','#wt','#uk','#mz','#sp','#ap','#lj'])$(i).onchange=dirty;
      $('#re').onclick=()=>{$('#re').disabled=true;act(()=>api('api/projekt/'+slug,'PATCH',set()),'Az újraszámolás sorba került.')};
      $('#ptorol').onclick=()=>torolProjekt(this.p);
      $('#only').onchange=e=>{this.only=e.target.value;this.from=0;this.frames()};
      $('#pp').onclick=()=>{this.from=Math.max(0,this.from-25);this.frames()};$('#pn').onclick=()=>{this.from+=25;this.frames()}}
    this.lap(lap);this.draw();await this.more();if(raw)this.frames()},
  async more(){try{const s=this.slug,x=await api('api/projekt/'+s);if(this.slug!==s)return;this.x=x;this.draw();if(x.szerkesztheto&&!this.ed&&this.most==='kidolgozas')this.edit();else if(x.szerkesztheto&&!this.ed)x.stil=await api(`api/projekt/${s}/stilusok?paletta=0&halo=${x.szerk?.halo||0}`)}catch{}},
  draw(){
    const p=this.p=D.projektek.find(q=>q.slug===this.slug);if(!p||!$('#st'))return;const raw=p.allapot!=='csak_stack',w=D.dolgozo;
    $('#st').innerHTML=st(p);
    $('#kl').innerHTML=`${raw?dur(p.jo_mp):p.mp?dur(p.mp):'nem ismert'}<small>${raw?`összegyűlt: ${dur(p.mp)}`:''}</small>`;
    $('#kn').innerHTML=`${p.db}<small>${p.exp.filter(e=>e[0]).map(e=>`${e[1]} × ${hu(e[0])} s`).join(', ')}</small>`;
    $('#kd').innerHTML=p.meret?`${p.meret[0]} × ${p.meret[1]}<small>${p.drizzle===2&&raw&&!p.ujraszamol?'drizzle 2×':'pixel'}</small>`:'–';
    $('#src').textContent=raw?(p.kep?`A mesterkép ${p.stackben} képből áll, frissítve ${new Date(p.kep*1000).toLocaleString(LOC,{dateStyle:'medium',timeStyle:'short'})}.`:'Az első adag után jelenik meg a kép.'):this.x?.forras?`Forrás: ${this.x.forras}`:'';const zq=this.x?.szerk;const zt=zq?(window.jelzesek?.(zq)||[]).join('. '):'';$('#nn').hidden=!zt;$('#nn').textContent=zt;
    if(this.shown!==p.kep){this.shown=p.kep;if(!this.ed)this.pic();else if(!this.ed.mentes)this.ed.ujra();if(this.x)this.more()}
    for(const i of['#s1','#s0'])$(i).hidden=!!this.ed;
    const e=this.x?.eg;$('#lb').hidden=$('#pos').hidden=!e;if(e&&!this.hov)$('#pos').textContent=`Kép közepe: ${this.radec(p.meret[0]/2,p.meret[1]/2)}. Bemérve ${e.csillag} csillagból, ${hu(e.hiba)}″ hibával.`;this.over?.();
    const dl=p.kep?downloads(p,this.x,this.ed?.valtozott()?this.ed.kerdes():'').replace(/^<details[\s\S]*?<\/summary><div>/,'').replace(/<\/div><\/details>$/,''):'<p class="mut">Előbb el kell készülnie az összeadott képnek.</p>';if(this.dl!==dl||!$('#dl').firstChild){this.dl=dl;$('#dl').innerHTML=dl}
    if(!raw)return;
    $('#gb').innerHTML=light(p);const m=p.cel-h(p.jo_mp);$('#gt').textContent=m>0?`${hu(pct(p.jo_mp,p.cel*3600),0)}% megvan, még ${hu(m)} óra kell.`:'A cél megvan.';
    $('#steps').innerHTML=[['Beérkezett',p.db],['Megmérve',p.kesz],['Használható',p.jo],['Mesterképben',p.stackben]].map(([n,v])=>`<span>${n}</span>${bar(pct(v,p.db),n)}<span class="num">${v}</span>`).join('');
    if(p.allapot==='hiba'&&!$('#hbg')){$('#bt').insertAdjacentHTML('afterend','<button class="lk" id="hbg">Hiba jelentése</button>');$('#hbg').onclick=()=>hibajelento.nyit(p.slug)}else if(p.allapot!=='hiba')$('#hbg')?.remove();
    $('#bt').textContent=(p.miert?p.miert+'. ':'')+(eta(p)&&!(working()&&!w.adagok)?eta(p).replace(/\.?$/,'. '):'')+(w.projekt===p.slug&&w.allapot==='dolgozik'?nowline():p.adagok?`${p.adagok-p.adag_var} / ${p.adagok} adag kész.`:'Még nem kezdte el.');
    const now=h(p.jo_mp);if(now>0){const T=[now,...[20,40,60].filter(t=>t>now*1.05)],mx=Math.sqrt(T[T.length-1]/now);$('#snr').innerHTML=T.map((t,i)=>`<span>${i?t+' óra':'Most, '+hu(t)+' óra'}</span>${bar(Math.sqrt(t/now)/mx*100,'Jel/zaj arány','l')}<span class="num">${hu(Math.sqrt(t/now))}×</span>`).join('')}
    if(this.most==='feldolgozas')this.inditas();const db=p.db+'|'+p.allapot;if(this.dbk!==undefined&&this.dbk!==db&&this.most==='kepek')this.eszl();this.dbk=db;
    kisbolygok.rajz(this);fenygorbek.panel(this);
    if(this.x){
      const ms=this.x.meres,vk=JSON.stringify([ms?.gorbe,this.x.valtozas,this.x.kisbolygok?.talalt?.length,p.kep]);if(this.mk!==vk){this.mk=vk;
        if(ms?.gorbe?.length>1){curve(ms.gorbe,$('#depth'));if(ms.hatar)$('#depth').insertAdjacentHTML('afterbegin',`<p class="big"><b>${hu(ms.hatar)} magnitúdó</b><span class="sm mut">Eddig látszanak csillagok a képen. Ez kb. ${hu(Number((2.512**(ms.hatar-6)).toPrecision(2)),0)}-szer halványabb annál, amit szabad szemmel sötét égen látni lehet.</span></p>`)}else $('#depth').innerHTML='';
        $('#filmb').hidden=!ms?.film;if(ms?.film){const u=`kep/${p.slug}/epul.webm?v=${p.kep}`;$('#film').src=u;$('#filml').href=u;$('#filml').download=p.slug+'-epul.webm'}
        const vl=this.x.valtozas&&{...this.x.valtozas,mozog:kisbolygok.maradek(this.x)};$('#chb').hidden=!vl||(!vl.osszevetheto&&!vl.mozog.length);if(vl)$('#ch').innerHTML=(vl.uj.length||vl.mozog.length?'':`<p class="mut">${vl.ejszakak} éjszakát hasonlítottam össze, eltérés nincs.</p>`)+
          vl.uj.map(q=>`<div class="chg"><img src="${q.kep}" alt="Az éjszaka, a többi éjszaka és a különbségük"><div><b>${q.csillag?'Fényesebb lett egy ismert csillag':'Új fényforrás'}, ${day(q.nap)}</b><span class="num">${q.ra!=null?this.radec(q.x,q.y):''}</span><span class="sm mut">${q.mag?`kb. ${hu(q.mag)} magnitúdó, `:''}jel/zaj ${hu(q.jel)}. Balról: ezen az éjszakán, a többin, és a különbség.</span></div></div>`).join('')+
          vl.mozog.map(q=>`<div class="chg mv"><img src="${q.kep}" alt="Ugyanaz a hely egymás utáni adagokon"><div><b>Mozgó égitest lehet, ${day(q.nap)}</b><span class="num">${q.ra!=null?this.radec(q.x,q.y):''}</span><span class="sm mut">${q.mag?`kb. ${hu(q.mag)} magnitúdó, `:''}${q.db} adagon látszik, percenként ${hu(q.sebesseg,2)} ívmásodpercet mozdult el.</span></div></div>`).join('')+(vl.uj.length||vl.mozog.length?'<p class="sm mut">Ezek jelöltek. Bejelentés előtt nézd meg a nyers képeken is, és vesd össze az ismert kisbolygókkal, változócsillagokkal.</p>':'')}
      $('#why').textContent=this.x.kizarva.length?'Kizárva: '+this.x.kizarva.map(k=>`${k[1]} kép (${k[0]})`).join(', ')+'.':'Egy kép sincs kizárva.'}},
  /* a kivitel azt adja, ami a szerkesztőben látszik; ha az nincs elmentve, szól róla */
  kivitel(){this.draw();const v=!!this.ed?.valtozott();$('#kment').hidden=!v;$('#kszov').hidden=v;$('#kmb').onclick=async()=>{$('#kmb').disabled=true;await this.ed.ment();$('#kmb').disabled=false;this.kivitel()}},
  /* a feldolgozás indítása: új képeknél a felhasználó gombjára vár */
  inditas(){const p=this.p,w=D.dolgozo,uj=p.db-p.kesz,run=p.allapot==='fut',k=JSON.stringify([p.allapot,uj,p.jo_mp,run&&[w.fazis,w.kesz,w.adag],p.kep]);if(k===this.ik&&$('#indit').firstChild)return;this.ik=k;
    $('#indit').innerHTML=p.allapot==='indithato'?`<div class="now" style="grid-template-columns:minmax(0,1fr)"><div class="sor2"><div><h2>${p.stackben?'Új fény vár':'Indulhat a feldolgozás'}</h2><p><span>${uj} új kép</span>${p.stackben?`. <span>A korábbi éjszakákat nem számolom újra.</span>`:''}</p></div><button class="btn pri nagy" id="ind">${p.stackben?'Új fény hozzáadása':'Feldolgozás indítása'}</button></div></div>`:run||p.allapot==='sor'?`<div class="now" style="grid-template-columns:minmax(0,1fr)"><div><h2>${run?'Dolgozom rajta':'Sorban áll'}</h2>${run?`<p>${esc(nowline())}</p>`:''}${bar(pct(p.adagok-p.adag_var+(run?w.resz||0:0),p.adagok),'Kész adagok')}<p class="num">${esc(eta(p))}</p><p class="sm">${D.asztali?'Innentől magától megy. Ha közben kilépsz, a következő indításkor folytatja.':'Innentől magától megy, az ablakot be is zárhatod.'}</p></div></div>`:p.kep?`<div class="info"><span>Kész, minden kép fel van dolgozva.</span> <a href="#/p/${p.slug}/kidolgozas">Tovább a kidolgozáshoz</a></div>`:p.miert?`<div class="info fi">${esc(p.miert)}</div>`:'<div class="info fi">Előbb kellenek a nyers képek.</div>';
    const b=$('#ind');if(b)b.onclick=()=>{b.disabled=true;act(()=>api(`api/projekt/${p.slug}/indit`,'POST'),'Elindítottam.')}},
  async frames(){
    const r=await api(`api/projekt/${this.slug}/kepek?tol=${this.from}&csak=${this.only}`).catch(()=>null);if(!r||!$('#fr'))return;
    if(this.from>=r.ossz&&this.from>0){this.from=0;return this.frames()}
    $('#fr').innerHTML=r.kepek.map(f=>{const out=f.allapot==='kizart'||f.allapot==='hibas'||f.kezi<0,can=f.allapot!=='hibas'&&(f.kezi<0||!out||f.illesztve);return`<tr><td class="num">${day(helyinap(f.ido))} ${local(f.ido)}:${f.ido.slice(17,19)}</td><td class="num">${hu(f.exp)} s</td><td class="num">${f.fwhm?hu(f.fwhm)+' px':'–'}</td><td class="num">${f.csillag??'–'}</td><td class="num">${f.atlatszo!=null?hu(f.atlatszo*100,0)+'%':'–'}</td><td>${f.kezi<0?'Kizárva kézzel':f.allapot==='uj'?'Még nincs feldolgozva':out?'Kizárva: '+esc(f.ok||''):'Stackben'+(f.kezi>0?' (visszavéve)':'')}</td><td>${can?`<button class="btn" data-f="${f.id}" data-k="${f.kezi<0?0:out?1:f.kezi>0?0:-1}">${out?'Visszavétel':'Kizárás'}</button>`:''}</td></tr>`}).join('')||'<tr><td colspan="7" class="mut">Nincs ilyen kép.</td></tr>';
    $('#pt').textContent=r.ossz?`${this.from+1}–${Math.min(this.from+25,r.ossz)} / ${r.ossz}`:'0';$('#pp').disabled=this.from===0;$('#pn').disabled=this.from+25>=r.ossz;
    $$('[data-f]').forEach(b=>b.onclick=()=>act(async()=>{await api('api/kep/'+b.dataset.f,'POST',{kezi:+b.dataset.k});await this.frames();this.more()},'Mentve, a kép adagja újraszámolódik.'))},
  radec(x,y){const e=this.x.eg,dx=x-e.crpix[0],dy=y-e.crpix[1],r=Math.PI/180,X=(e.cd[0][0]*dx+e.cd[0][1]*dy)*r,Y=(e.cd[1][0]*dx+e.cd[1][1]*dy)*r,d0=e.crval[1]*r,den=Math.cos(d0)-Y*Math.sin(d0);
    let ra=(e.crval[0]+Math.atan2(X,den)/r+360)%360,s=Math.round(ra*240)%86400;const dec=Math.atan2(Math.sin(d0)+Y*Math.cos(d0),Math.hypot(X,den))/r,a=Math.round(Math.abs(dec)*3600);
    return`${p2(Math.floor(s/3600))}h ${p2(Math.floor(s/60)%60)}m ${p2(s%60)}s, ${dec<0?'−':'+'}${p2(Math.floor(a/3600))}° ${p2(Math.floor(a/60)%60)}′ ${p2(a%60)}″`},
  pic(){this.show?.(this.on??true)},
  viewer(){
    const v=$('#view');let im=null,s=1,x=0,y=0,w=0,hh=0;const self=this;this.on=true;
    const put=()=>{if(!im)return;const W=v.clientWidth,H=v.clientHeight,a=w*s,b=hh*s;x=a<=W?(W-a)/2:Math.min(0,Math.max(W-a,x));y=b<=H?(H-b)/2:Math.min(0,Math.max(H-b,y));im.style.transform=`translate(${x}px,${y}px) scale(${s})`;this.over()};
    this.labels=false;this.over=()=>{if(im)this.frame?.(x,y,w*s,hh*s);v.querySelector(':scope>svg:not(.fgs)')?.remove();if(im&&this.p.meret)fenygorbek.reteg(v,x,y,w*s/this.p.meret[0]);let q=v.querySelector('.cut');if(this.cut==null)q?.remove();else{if(!q){q=document.createElement('div');q.className='cut';q.innerHTML='<span>előtte</span><b></b><span>utána</span>';q.setAttribute('role','slider');q.setAttribute('aria-label','Előtte–utána határ');q.tabIndex=0;
        q.onpointerdown=a=>{a.stopPropagation();q.setPointerCapture(a.pointerId);q.g=1};q.onpointermove=a=>{if(q.g){a.stopPropagation();this.setcut((a.clientX-v.getBoundingClientRect().left-x)/(w*s))}};q.onpointerup=q.onpointercancel=()=>{q.g=0};q.onkeydown=a=>{const m={ArrowLeft:-.02,ArrowRight:.02}[a.key];if(m){a.preventDefault();this.setcut(this.cut+m)}};v.append(q)}
        q.style.left=x+this.cut*w*s+'px';q.setAttribute('aria-valuenow',Math.round(this.cut*100))}const e=this.x?.eg,p=this.p;if(!this.labels||!e||!im||!p.meret)return;
      const k=w*s/p.meret[0],W=v.clientWidth,H=v.clientHeight,t='font-size="15" font-weight="600" fill="#fff" stroke="#000" stroke-width="3.500" paint-order="stroke" stroke-linejoin="round"';let o='';
      for(const[n,a,b,r]of e.objektumok){const X=x+a*k,Y=y+b*k,R=Math.max(9,r*k);o+=`<circle cx="${X}" cy="${Y}" r="${R}" fill="none" stroke="#8fdccf" stroke-width="1.500"/><text x="${X}" y="${Y-R-7<16?Math.min(H-8,Y+R+18):Y-R-7}" text-anchor="middle" ${t}>${esc(n)}</text>`}
      if(this.regio)for(const[n,a,b,r]of e.regiok||[]){const X=x+a*k,Y=y+b*k,R=Math.max(7,r*k),left=X+R+90>W;o+=`<circle cx="${X}" cy="${Y}" r="${R}" fill="none" stroke="#ff9ecb" stroke-width="1.500"/><text x="${left?X-R-5:X+R+5}" y="${Y+4}" text-anchor="${left?'end':'start'}" ${t.replace('"15"','"13"').replace('#fff','#ffd3e6')}>${esc(n)}</text>`}
      if(this.mozgo)for(const q of kisbolygok.utak(this.x)){const[A,B]=[q.hely[0],q.hely[2]].map(z=>[x+z[0]*k,y+z[1]*k]),e=A[0]>B[0]?A:B,left=e[0]+150>W;o+=`<path d="M${A}L${B}" stroke="#9cc8ff" stroke-width="2.500" stroke-linecap="round"/><text x="${left?Math.min(A[0],B[0])-7:e[0]+7}" y="${(left?(A[0]>B[0]?B:A):e)[1]+5}" text-anchor="${left?'end':'start'}" ${t.replace('#fff','#d5e7ff')}>${esc(q.felirat)}</text>`}
      /* a szerkesztőben a kép alatti gombok és a figyelmeztetés fölé kerüljön */
      const foot=q=>{const b=$(q)?.getBoundingClientRect();return b?.height&&document.body.classList.contains('szerk')?Math.max(0,v.getBoundingClientRect().bottom-b.top):0},lo=foot('.vw .tools'),ro=Math.max(foot('.vw .nw'),0);
      const px=60/e.ivmp*k,step=[1,2,5,10,20,30,60].find(q=>q*px>70)||60,det=e.cd[0][0]*e.cd[1][1]-e.cd[0][1]*e.cd[1][0],inv=(a,b)=>{const X=(e.cd[1][1]*a-e.cd[0][1]*b)/det,Y=(-e.cd[1][0]*a+e.cd[0][0]*b)/det,q=Math.hypot(X,Y);return[X/q,Y/q]};
      o+=`<path d="M18 ${H-22-lo}h${step*px}" stroke="#fff" stroke-width="3"/><text x="18" y="${H-32-lo}" ${t}>${step} ívperc</text>`;
      for(const[n,a,b]of[['É',0,1],['K',1,0]]){const[q,z]=inv(a,b),cx=W-52,cy=H-52-ro;o+=`<path d="M${cx} ${cy}l${q*28} ${z*28}" stroke="#fff" stroke-width="2.500"/><text x="${cx+q*40}" y="${cy+z*40+5}" text-anchor="middle" ${t}>${n}</text>`}
      v.insertAdjacentHTML('beforeend',`<svg width="${W}" height="${H}" style="position:absolute;inset:0;pointer-events:none" aria-hidden="true">${o}</svg>`)};
    /* a csillagbölcsők neve külön kapcsolható; a választás megmarad, és a feliratos letöltésre is érvényes */
    try{this.regio=localStorage.getItem('regiok')==='1'}catch{this.regio=false}
    try{this.mozgo=localStorage.getItem('kisbolygok')!=='0'}catch{this.mozgo=true}
    const tags=this.tags=()=>{$('#lb').setAttribute('aria-pressed',this.labels);$('#lr').hidden=!(this.labels&&this.x?.eg?.regiok?.length);$('#lr').setAttribute('aria-pressed',this.regio);$$('.regio').forEach(q=>q.checked=this.regio);$('#lm').hidden=!(this.labels&&kisbolygok.utak(this.x).length);$('#lm').setAttribute('aria-pressed',this.mozgo);$$('.mozgo').forEach(q=>q.checked=this.mozgo);this.over()};
    this.setMozgo=v=>{this.mozgo=v;try{localStorage.setItem('kisbolygok',v?'1':'0')}catch{}tags()};$('#lm').onclick=()=>this.setMozgo(!this.mozgo);
    this.setRegio=v=>{this.regio=v;try{localStorage.setItem('regiok',v?'1':'0')}catch{}tags()};
    $('#lb').onclick=()=>{this.labels=!this.labels;tags()};$('#lr').onclick=()=>this.setRegio(!this.regio);
    v.addEventListener('pointermove',e=>{const q=this.p;if(!this.x?.eg||!w||!q.meret)return;const r=v.getBoundingClientRect(),k=w*s/q.meret[0],X=(e.clientX-r.left-x)/k,Y=(e.clientY-r.top-y)/k;this.hov=X>=0&&Y>=0&&X<q.meret[0]&&Y<q.meret[1];if(this.hov)$('#pos').textContent='Mutató: '+this.radec(X,Y)});
    v.addEventListener('pointerleave',()=>{this.hov=false;this.draw()});
    const fit=()=>Math.min(v.clientWidth/w,v.clientHeight/hh);
    const zoom=(k,cx=v.clientWidth/2,cy=v.clientHeight/2)=>{if(!w)return;const n=Math.min(8,Math.max(fit(),s*k));x=cx-(cx-x)*n/s;y=cy-(cy-y)*n/s;s=n;put()};
    this.show=on=>{self.on=on;$('#s1').setAttribute('aria-pressed',on);$('#s0').setAttribute('aria-pressed',!on);const p=self.p;if(!p.kep){v.innerHTML='<div class="noimg mut" style="display:grid;place-items:center;height:100%">Még nincs kép</div>';return}
      const n=new Image();n.alt=`${p.nev} ${on?'auto-stretch':'nyújtás nélkül'}`;n.draggable=false;n.onload=()=>{const W=n.naturalWidth,H=n.naturalHeight,first=!w,k=first?1:w/W;const cw=first?W:w,ch=first?H:H*k;n.style.width=cw+'px';n.style.height=ch+'px';v.replaceChildren(n);im=n;w=cw;hh=ch;if(first){s=Math.max(v.clientWidth/w,v.clientHeight/hh);x=(v.clientWidth-w*s)/2;y=(v.clientHeight-hh*s)/2}put()};n.src=pic(p,on?'kep':'nyers')};
    this.canvas=c=>{const k=w?w/c.width:1;w=w||c.width;hh=c.height*k;c.style.cssText=`position:absolute;left:0;top:0;transform-origin:0 0;width:${w}px;height:${hh}px`;v.replaceChildren(c);im=c;put()};
    $('#s1').onclick=()=>this.show(true);$('#s0').onclick=()=>this.show(false);$('#zi').onclick=()=>zoom(1.4);$('#zo').onclick=()=>zoom(1/1.4);$('#zf').onclick=()=>{if(w){s=fit();put()}};
    this.refit=()=>{if(w){s=fit();put()}};
    v.onwheel=e=>{e.preventDefault();const r=v.getBoundingClientRect();zoom(Math.exp(-e.deltaY*.002),e.clientX-r.left,e.clientY-r.top)};
    const pts=new Map();let last=null;const mid=()=>{const q=[...pts.values()],n=q.length;return{x:q.reduce((a,b)=>a+b[0],0)/n,y:q.reduce((a,b)=>a+b[1],0)/n,d:n>1?Math.hypot(q[0][0]-q[1][0],q[0][1]-q[1][1]):0}};
    let le=null;/* kattintás, nem húzás: a fénygörbéhez */
    v.onpointerdown=e=>{pts.set(e.pointerId,[e.clientX,e.clientY]);v.setPointerCapture(e.pointerId);last=mid();le=pts.size===1&&!e.button?[e.clientX,e.clientY]:null};
    v.onpointermove=e=>{if(!pts.has(e.pointerId))return;pts.set(e.pointerId,[e.clientX,e.clientY]);const m=mid(),r=v.getBoundingClientRect();x+=m.x-last.x;y+=m.y-last.y;if(m.d&&last.d)zoom(m.d/last.d,m.x-r.left,m.y-r.top);else put();last=m};
    v.onpointerup=v.onpointercancel=e=>{pts.delete(e.pointerId);last=pts.size?mid():null;if(le&&w&&this.p.meret&&e.type==='pointerup'&&Math.hypot(e.clientX-le[0],e.clientY-le[1])<5){const r=v.getBoundingClientRect(),k=w*s/this.p.meret[0];fenygorbek.katt((e.clientX-r.left-x)/k,(e.clientY-r.top-y)/k,k)}le=null}}};

/* ---- feldolgozás ---- */
const work={
  open(){$('#app').innerHTML=`<div class="lead"><h1>Feldolgozás</h1></div><div class="now" id="now"></div>
<div class="cols"><section class="b"><h2>Sorban áll</h2><p class="sm mut num" id="all"></p><div id="q"></div></section><section class="b"><h2>${D.asztali?'Számítógép':'Szerver'}</h2><div class="hb" id="sv"></div><p class="sm mut" id="bk" style="margin-top:10px"></p></section></div>
<section class="b"><h2>Mikor dolgozhat?</h2><div id="win"></div></section><section class="b"><h2>Napló</h2><pre class="log" id="lg"></pre></section>`;this.draw()},
  draw(){
    const w=D.dolgozo,p=D.projektek.find(q=>q.slug===w.projekt),on=working()&&p,s=D.szerver;
    $('#now').innerHTML=`${on&&p.kep?`<img src="${pic(p,'kicsi')}" alt="">`:''}<div${on&&p.kep?'':' style="grid-column:1/-1"'}><div class="ph" style="margin:0"><div><h2>${on?esc(p.nev)+' stackelése':D.szunet?'Szünetel':'Most nincs futó munka'}</h2><p>${esc(nowline())}</p></div><button class="btn" id="pz">${D.szunet?'Folytatás':'Szünet'}</button></div>${on?`${bar(pct(p.adagok-p.adag_var+(w.resz||0),p.adagok),'Kész adagok')}<p class="num">${p.adagok-p.adag_var} / ${p.adagok} adag kész, ${p.kesz} / ${p.db} kép megmérve</p><p><b>${eta(p)}</b></p>`:''}</div>`;
    $('#pz').onclick=()=>act(()=>api('api/szunet','POST',{be:!D.szunet}),D.szunet?'Folytatódik a munka.':'Szünet. A félbehagyott adagot később elölről kezdi.');
    const q=D.projektek.filter(p=>p.allapot==='sor'||p.allapot==='hiba');
    $('#q').innerHTML=q.length?q.map((p,i)=>`<div class="set"><span><b>${esc(p.nev)}</b> <span class="mut sm">${p.db} kép, ${dur(p.mp)}</span>${p.allapot==='sor'&&p.hatra!=null?`<br><span class="mut sm num">${eta(p)}</span>`:''}</span><button class="btn" data-u="${p.slug}" ${i?'':'disabled'} aria-label="${esc(p.nev)} előre">Előre</button></div>`).join(''):'<p class="mut">Nincs várakozó munka.</p>';
    const last=Math.max(0,...D.projektek.map(p=>p.kesz_ekkor||0)),sum=D.projektek.reduce((a,p)=>a+(p.allapot==='hiba'?0:p.hatra||0),0);$('#all').textContent=sum?`Összesen még kb. ${left(sum)} munka${last?`, minden kész kb. ${when(last)}`:''}.`:'';
    $$('[data-u]').forEach(b=>b.onclick=()=>act(()=>api('api/sor/'+b.dataset.u+'/elore','POST'),'A sor elejére került.'));
    $('#sv').innerHTML=(s.cpu!=null?`<span>Processzor</span>${bar(s.cpu,'Processzor')}<span class="num">${s.cpu}%</span>`:'')+(s.ram_ossz?`<span>Memória</span>${bar(pct(s.ram,s.ram_ossz),'Memória')}<span class="num">${hu(s.ram)} / ${hu(s.ram_ossz)} GB</span>`:'')+(s.hely_ossz?`<span>Tárhely</span>${bar(pct(s.hely_ossz-s.hely,s.hely_ossz),'Foglalt tárhely')}<span class="num">${hu(s.hely,0)} GB szabad</span>`:'');
    const k=D.mentes;$('#bk').textContent=(k?.ido?`Biztonsági másolat: ${new Date(k.ido*1000).toLocaleString(LOC,{month:'long',day:'numeric',hour:'2-digit',minute:'2-digit'})}, ${k.db} nap van meg.`:'Még nem készült biztonsági másolat.')+(k?.hiba?` Az utolsó próbálkozás nem sikerült: ${k.hiba}.`:'');
    const n=new Date(),now=(n.getHours()*60+n.getMinutes())/14.4;
    if(D.munkaido){const[a,b]=D.munkaido.split('-').map(t=>(+t.slice(0,2)*60+ +t.slice(3))/14.4);$('#win').innerHTML=`<div class="day">${a<=b?`<div style="width:${a}%">Szünet</div><div class="ok" style="width:${b-a}%">Dolgozhat ${esc(D.munkaido.replace('-',' és '))} között</div>`:`<div class="ok" style="width:${b}%"></div><div style="width:${a-b}%">Szünet</div><div class="ok" style="width:${100-a}%"></div>`}<u style="left:${now}%" title="Most"></u></div><div class="axis num"><span>0</span><span>6</span><span>12</span><span>18</span><span>24</span></div>`}else $('#win').textContent='Bármikor dolgozhat.';
    const nk=JSON.stringify(D.naplo);if(nk!==this.nk||!$('#lg').firstChild){this.nk=nk;$('#lg').innerHTML=D.naplo.map(([t,x])=>`<div>${new Date(t*1000).toLocaleString(LOC,{month:'2-digit',day:'2-digit',hour:'2-digit',minute:'2-digit'})}  <span>${esc(x)}</span></div>`).join('')}}};

/* a szerkeszto.js ezekből dolgozik */
Object.assign(window,{project,downloads,$,$$,api,say,esc,hu,load,state:()=>D,kozos:{$,$$,esc,hu,dur,day,local,bar,pct,S,L}});

/* ---- kilépés az asztali programból ---- */
/* el nem mentett kidolgozásnál és futó feldolgozásnál előbb kérdez; az asztali ablak hívja bezáráskor is. Igaz, ha mehet. */
window.kilepeskor=()=>new Promise(ok=>{const e=project.ed,uj=!!e?.valtozott(),fut=D?.dolgozo.allapot==='dolgozik';if(!uj&&!fut||$('.kild'))return ok(!$('.kild'));
  const d=document.createElement('dialog');let mehet=false;d.className='kild';document.body.append(d);d.onclose=()=>{d.remove();ok(mehet)};const ki=()=>{mehet=true;d.close()};
  d.innerHTML=`<h2>Kilépsz a programból?</h2>${uj?'<p>A kidolgozás változtatásait még nem mentetted el.</p>':''}${fut?'<p>A feldolgozó épp dolgozik. Ami eddig elkészült, megmarad, és a következő indításkor folytatja.</p>':''}<div class="gombok"><span class="sm uz" role="status"></span><button class="btn" data-m>Mégsem</button>${uj?'<button class="btn" data-k>Kilépés mentés nélkül</button><button class="btn pri" data-s>Mentés és kilépés</button>':'<button class="btn pri" data-k>Kilépés</button>'}</div>`;
  $('[data-m]',d).onclick=()=>d.close();$('[data-k]',d).onclick=ki;const s=$('[data-s]',d);if(s)s.onclick=async()=>{$$('button',d).forEach(b=>b.disabled=true);$('.uz',d).textContent='Mentés…';await e.ment();if(!e.valtozott())return ki();d.close()};
  d.showModal();(s||$('[data-k]',d)).focus()});

/* ---- keret ---- */
let view=null;
let volt=location.hash;
function go(){const a=location.hash.replace(/^#\/?/,'').split('/'),ott=a[0]==='p'&&project.slug===decodeURIComponent(a[1]||'')&&$('#lapok');
  /* lapok között a szerkesztő állapota megmarad; a projektből kilépve rákérdez, ha van el nem mentett változás */
  if(!ott&&project.ed){if(project.ed.valtozott()&&!confirm('A változtatások nincsenek elmentve. Kilépsz mentés nélkül?')){history.replaceState(null,'',volt);return}project.shut()}volt=location.hash;$$('#nav a').forEach(l=>{const n=l.getAttribute('href').slice(2);(n?a[0]===n:!['tervezo','feldolgozas','egbolt','statisztika'].includes(a[0]))?l.setAttribute('aria-current','page'):l.removeAttribute('aria-current')});scrollTo(0,0);
  view=a[0]==='p'?project:a[0]==='feldolgozas'?work:a[0]==='tervezo'?tervezo:a[0]==='egbolt'?home:a[0]==='statisztika'?statisztika:galeria;if(view!==project)project.slug=null;view.open(decodeURIComponent(a[1]||''),a[2])}
function frame(){
  const w=D?.dolgozo||{},ok=!down&&w.allapot!=='nem fut',busy=ok&&(w.allapot==='dolgozik'||w.allapot==='új képek felvétele');
  $('#srv').innerHTML=`<svg width="10" height="10" aria-hidden="true"><circle cx="5" cy="5" r="5" fill="${busy?'#2ba896':ok?'#a3aca9':'#fbb315'}"/></svg>${down?'Nincs kapcsolat':!ok?'A feldolgozó áll':busy?'Dolgozik':D.szunet?'Szünetel':w.allapot==='munkaidőn kívül'?'Munkaidőn kívül':'Üresjárat'}`;
  const t=down?'A program nem válaszol. Magától újra próbálkozik.':D.nas_hiba?D.nas_hiba+'. Amint visszajön, folytatja.':!ok?'A feldolgozó nem fut, új képek most nem kerülnek a stackbe.':'';
  $('#note').hidden=!t;$('#note div').textContent=t}
let first=true,count=0;
async function load(){
  try{D=await api('api/allapot');down=false;LAT=D.hely.lat*rad;LON=D.hely.lon}catch{down=true;if(D)frame();else $('#app').innerHTML='<p class="empty">A program nem válaszol. Magától újra próbálkozik.</p>';return}
  frame();if(first){first=false;addEventListener('hashchange',go);go();sugo.elso();return}
  view.draw();if(view===project&&++count%5===0&&project.p?.allapot==='fut')project.more()}
const loop=async()=>{if(first){await Nyelv.kesz;Nyelv.start()}if(!document.hidden||first)await load();setTimeout(loop,2000)};addEventListener('DOMContentLoaded',loop); // a többi fájl ekkorra biztosan betöltött
}
