/* Kivitel: vágókeret, kész kép, feliratos változat és kidolgozási adatlap.
   A képet a szerver számolja teljes méretben, a feliratot és az adatlapot a böngésző rajzolja rá. */
const CROP=['vbal','vfel','vjobb','valul'],FULL={vbal:0,vfel:0,vjobb:1,valul:1};
const cropped=p=>CROP.some(k=>Math.abs((p[k]??FULL[k])-FULL[k])>1e-4);

/* ---- hol tart a szerver ---- */
const steps=window.steps=(box,slug)=>{
  const t0=Date.now(),ask=async()=>{let r={};try{r=await api(`api/projekt/${slug}/lepes`)}catch{}if(!box.isConnected)return;const bar=box.querySelector('progress');
    if(r.lepes){box.querySelector('span').textContent=`${r.lepes}${r.resz?`, a kép ${r.resz[0]}. sávja a ${r.resz[1]}-ből`:''}${r.ossz>1?`: ${r.kesz} / ${r.ossz}`:''} · ${Math.round((Date.now()-t0)/1000)} mp`;bar.hidden=!(r.ossz>1);if(r.ossz>1)bar.value=r.kesz/r.ossz}
    setTimeout(ask,600)};setTimeout(ask,700)};
const busyBox=(parent,text,cls='busy')=>{parent.insertAdjacentHTML('beforeend',`<div class="${cls}" role="status"><span>${text}</span><progress max="1" value="0" hidden></progress></div>`);return parent.lastElementChild};

/* ---- vágókeret a szerkesztő képén ---- */
const RATIOS=[['','Szabad'],['1','1:1'],['0.8','4:5'],['1.25','5:4'],['0.75','3:4'],['1.33333','4:3'],['0.5625','9:16'],['1.77778','16:9']];
/* segédvonalak a vágókereten: [jel, név, vonalak százalékban: x1 y1 x2 y2] */
const SEGED=[['h','Harmadok',[[33.333,0,33.333,100],[66.667,0,66.667,100],[0,33.333,100,33.333],[0,66.667,100,66.667]]],
  ['a','Aranymetszés',[[38.197,0,38.197,100],[61.803,0,61.803,100],[0,38.197,100,38.197],[0,61.803,100,61.803]]],
  ['k','Középkereszt',[[50,0,50,100],[0,50,100,50]]],
  ['t','Átlók',[[0,0,100,100],[100,0,0,100]]]];
const cropper=window.cropper=(o,x,e,changed)=>{
  const v=$('#view'),size=()=>o.p.meret||[1,1];let on=false,ratio=0;
  let sv='';try{sv=localStorage.getItem('seged')||''}catch{}
  const vonalak=(q=v.querySelector('.crop'))=>{if(!q)return;q.querySelector('svg')?.remove();const L=on?SEGED.filter(s=>sv.includes(s[0])).flatMap(s=>s[2]):[];if(L.length){const d=L.map(([a,b,c,f])=>`M${a} ${b}L${c} ${f}`).join('');q.insertAdjacentHTML('afterbegin',`<svg viewBox="0 0 100 100" preserveAspectRatio="none" aria-hidden="true"><path class="sot" d="${d}"/><path d="${d}"/></svg>`)}};
  const get=()=>CROP.map(k=>e.p[k]??FULL[k]),put=(q,done)=>{CROP.forEach((k,i)=>{e.p[k]=Math.round(Math.min(1,Math.max(0,q[i]))*1e4)/1e4});o.over();if(done)changed()};
  /* a legnagyobb, adott arányú keret a mostani közepén */
  const shape=(q,r)=>{const[W,H]=size(),cx=(q[0]+q[2])/2,cy=(q[1]+q[3])/2;let w=(q[2]-q[0])*W,h=(q[3]-q[1])*H;if(w/h>r)w=h*r;else h=w/r;return[cx-w/W/2,cy-h/H/2,cx+w/W/2,cy+h/H/2]};
  const drag=(h,q0,dx,dy)=>{let[a,b,c,d]=q0;const m=.05,[W,H]=size();
    if(h==='m'){dx=Math.min(1-c,Math.max(-a,dx));dy=Math.min(1-d,Math.max(-b,dy));return[a+dx,b+dy,c+dx,d+dy]}
    if(h.includes('w'))a=Math.min(c-m,Math.max(0,a+dx));if(h.includes('e'))c=Math.max(a+m,Math.min(1,c+dx));if(h.includes('n'))b=Math.min(d-m,Math.max(0,b+dy));if(h.includes('s'))d=Math.max(b+m,Math.min(1,d+dy));
    if(!ratio)return[a,b,c,d];
    const k=ratio*H/W;/* szélesség = k · magasság, a kép arányában mérve */
    let w=c-a,t=d-b;if(h==='n'||h==='s')w=t*k;else t=w/k;
    const X=h.includes('w')?c:h.includes('e')?a:(a+c)/2,Y=h.includes('n')?d:h.includes('s')?b:(b+d)/2,sx=h.includes('w')?-1:h.includes('e')?1:0,sy=h.includes('n')?-1:h.includes('s')?1:0;
    const mw=sx<0?X:sx>0?1-X:2*Math.min(X,1-X),mt=sy<0?Y:sy>0?1-Y:2*Math.min(Y,1-Y),f=Math.min(1,mw/w,mt/t);w*=f;t*=f;
    const A=sx<0?X-w:sx>0?X:X-w/2,B=sy<0?Y-t:sy>0?Y:Y-t/2;return[A,B,A+w,B+t]};
  o.frame=(X,Y,W,H)=>{let q=v.querySelector('.crop');if(!on&&!cropped(e.p)){q?.remove();return}
    if(!q){q=document.createElement('div');q.className='crop';q.innerHTML=['n','s','w','e','nw','ne','sw','se'].map(h=>`<i data-h="${h}" tabindex="0" role="slider" aria-label="Vágókeret ${({n:'felső',s:'alsó',w:'bal',e:'jobb',nw:'bal felső',ne:'jobb felső',sw:'bal alsó',se:'jobb alsó'})[h]} széle" aria-valuenow="0"></i>`).join('');v.append(q);
      let g=null;q.onpointerdown=a=>{if(!on)return;a.stopPropagation();a.preventDefault();q.setPointerCapture(a.pointerId);const c=v.querySelector('canvas').getBoundingClientRect();g={h:a.target.dataset.h||'m',q:get(),x:a.clientX,y:a.clientY,w:c.width,k:c.height}};
      q.onpointermove=a=>{if(g){a.stopPropagation();put(drag(g.h,g.q,(a.clientX-g.x)/g.w,(a.clientY-g.y)/g.k))}};q.onpointerup=q.onpointercancel=()=>{if(g){g=null;changed()}};
      q.onkeydown=a=>{const m={ArrowLeft:[-.005,0],ArrowRight:[.005,0],ArrowUp:[0,-.005],ArrowDown:[0,.005]}[a.key];if(m&&on){a.preventDefault();put(drag(a.target.dataset.h||'m',get(),...m),true)}}}
    const[a,b,c,d]=get();q.classList.toggle('on',on);if(on!==!!q.dataset.sv){if(on)q.dataset.sv=1;else delete q.dataset.sv;vonalak(q)}q.style.cssText=`left:${X+a*W}px;top:${Y+b*H}px;width:${(c-a)*W}px;height:${(d-b)*H}px`;const n=$('#crn');if(n)n.textContent=`${Math.round((c-a)*size()[0])} × ${Math.round((d-b)*size()[1])} px`};
  const bar=()=>{const B=$('#vagobox');B.innerHTML='';if(!on)return;B.insertAdjacentHTML('beforeend',`<div class="cropbar"><p class="num" id="crn"></p>${x.vagas?'<button class="btn" id="cra" title="A zajos szélek nélkül, ahol kevés kép fedi egymást">Ajánlott</button>':''}<button class="btn" id="crt">Teljes kép</button><select id="crr" aria-label="Képarány">${RATIOS.map(([k,n])=>`<option value="${k}">${n}</option>`).join('')}</select><p class="sm mut">Húzd a keret sarkait a képen, vagy fogd meg a közepét.</p><p class="sm"><b>Segédvonalak</b></p>${SEGED.map(([k,n])=>`<button class="btn" data-sv="${k}" aria-pressed="${sv.includes(k)}">${n}</button>`).join('')}</div>`);
    $$('[data-sv]',B).forEach(b=>b.onclick=()=>{const k=b.dataset.sv;sv=sv.includes(k)?sv.replace(k,''):sv+k;try{localStorage.setItem('seged',sv)}catch{}b.setAttribute('aria-pressed',sv.includes(k));vonalak()});
    $('#crr').value=ratio?RATIOS.find(q=>+q[0]===ratio)[0]:'';if(x.vagas)$('#cra').onclick=()=>put(ratio?shape(x.vagas,ratio):x.vagas,true);$('#crt').onclick=()=>{ratio=0;$('#crr').value='';put([0,0,1,1],true)};$('#crr').onchange=q=>{ratio=+q.target.value;if(ratio)put(shape(get(),ratio),true)}};
  const set=q=>{on=q;bar();o.over()};
  const vege=()=>{$('.cropbar')?.remove();v.querySelector('.crop')?.remove();o.frame=null};vege.mod=set;return vege};

/* ---- szövegek ---- */
const HONAP=['január','február','március','április','május','június','július','augusztus','szeptember','október','november','december'];
const datum=d=>{const[y,m,n]=d.split('-').map(Number);return`${y}. ${HONAP[m-1]} ${n}.`};
const nights=x=>{const L=x.ejszakak.map(q=>q.nap).sort(),a=L[0],b=L[L.length-1];if(!L.length)return'';if(Nyelv.lang!=='hu'){const f=new Intl.DateTimeFormat(LOC,{year:'numeric',month:'long',day:'numeric',timeZone:'UTC'}),D=q=>new Date(q+'T12:00Z');return a===b?f.format(D(a)):f.formatRange(D(a),D(b))+(L.length>2?t(', {0} éjszaka',L.length):'')}if(a===b)return datum(a);
  const end=a.slice(0,7)===b.slice(0,7)?`${datum(a).slice(0,-1)}–${+b.slice(8)}.`:`${datum(a)} – ${a.slice(0,4)===b.slice(0,4)?datum(b).slice(6):datum(b)}`;return L.length===2&&a.slice(0,7)===b.slice(0,7)?end:`${end}, ${L.length} éjszaka`};
const light=s=>s>=5400?`${hu(s/3600)} óra`:`${Math.round(s/60)} perc`;
/* csak a felhasznált képek; ha nincs róluk adat (a távcső saját stackje), akkor mind */
const exposures=(p,x)=>(x.jo_exp?.length?x.jo_exp:p.exp||[]).map(([t,n])=>`${n} × ${hu(t)} s`).join(', ');
const total=p=>p.jo_mp||(p.exp||[]).reduce((a,[t,n])=>a+t*n,0);
const title=p=>p.alias?`${p.nev} · ${Nyelv.tr(p.alias)}`:p.nev;
const me=()=>{try{return localStorage.getItem('kepnev')||''}catch{return''}};

/* ---- rajzolás ---- */
const FONT='"Avenir Next","Segoe UI",system-ui,-apple-system,"Helvetica Neue",Arial,sans-serif';
const font=(g,s,w=400)=>{g.font=`${w} ${s}px ${FONT}`};
/* egy sor szöveg; ha nem fér ki, kisebb betűvel */
const text=(g,t,x,y,s,{w=400,c='#fff',max=1e9,al='left'}={})=>{font(g,s,w);const k=g.measureText(t).width;if(k>max)font(g,Math.max(8,s*max/k),w);g.fillStyle=c;g.textAlign=al;g.fillText(t,x,y)};
const canvas=(w,h)=>{const c=document.createElement('canvas');c.width=Math.round(w);c.height=Math.round(h);return[c,Nyelv.vaszon(c.getContext('2d'))]};

const annotate=(im,p,x,look)=>{
  const W=im.width,H=im.height,u=Math.min(W,H)/1000,strip=Math.round(102*u),[c,g]=canvas(W,H+strip),e=x.eg;
  g.drawImage(im,0,0);
  if(e&&p.meret){
    const q=CROP.map(k=>look[k]??FULL[k]),k=W/((q[2]-q[0])*p.meret[0]),ox=q[0]*p.meret[0],oy=q[1]*p.meret[1];
    const out=(t,X,Y,s,al='center')=>{font(g,s,600);g.textAlign=al;g.lineJoin='round';g.lineWidth=s*.22;g.strokeStyle='#000c';g.strokeText(t,X,Y);g.fillStyle='#fff';g.fillText(t,X,Y)};
    g.save();g.beginPath();g.rect(0,0,W,H);g.clip();const used=[],all=[...e.objektumok,...(project.regio?(e.regiok||[]).map(q=>[...q,1]):[]),...(project.mozgo?kisbolygok.utak(x).map(q=>[q.felirat,q.hely[1][0],q.hely[1][1],Math.hypot(q.hely[2][0]-q.hely[0][0],q.hely[2][1]-q.hely[0][1])/2,2,q.hely]):[])],rings=all.filter(q=>!q[5]).map(([,a,b,r])=>[(a-ox)*k,(b-oy)*k,Math.max(14*u,r*k)]);
    for(const[n,a,b,r,small,ut]of all){const s=(small===1?19:small?21:24)*u,X=(a-ox)*k,Y=(b-oy)*k,R=ut?Math.max(6*u,Math.abs(ut[2][1]-ut[0][1])*k/2):Math.max((small?9:14)*u,r*k);if(X<0||Y<0||X>W||Y>H)continue;
      g.strokeStyle=ut?'#9cc8ff':small?'#ff9ecb':'#8fdccf';g.lineWidth=(ut?3.4:2.2)*u;g.lineCap='round';g.beginPath();if(ut){g.moveTo((ut[0][0]-ox)*k,(ut[0][1]-oy)*k);g.lineTo((ut[2][0]-ox)*k,(ut[2][1]-oy)*k)}else g.arc(X,Y,R,0,7);g.stroke();font(g,s,600);const half=g.measureText(n).width/2+6*u,tx=Math.min(W-half,Math.max(half,X));
      /* a felirat a kör fölé, alá vagy belülre kerül: ahol elfér, nem takar másik feliratot, és lehetőleg kört sem metsz */
      const bad=y=>(y>s*1.2&&y<H-8*u?0:100)+used.filter(z=>Math.abs(z[0]-tx)<z[2]+half&&Math.abs(z[1]-y)<s*1.2).length*20+rings.filter(([A,B,C])=>{const dx=Math.abs(A-tx),dy=Math.abs(B-y+s*.35),lo=Math.hypot(Math.max(0,dx-half),Math.max(0,dy-s*.6)),hi=Math.hypot(dx+half,dy+s*.6);return C>lo&&C<hi}).length*3,
        y=[Y-R-10*u,Y+R+s,Y+R-s*.6,Y-R+s*1.3].map((v,i)=>[bad(v)+i*.1,v]).sort((a,b)=>a[0]-b[0])[0][1];used.push([tx,y,half]);out(n,tx,y,s)}
    const px=60/e.ivmp*k,st=[1,2,5,10,20,30,60].find(z=>z*px>90*u)||60,D=e.cd[0][0]*e.cd[1][1]-e.cd[0][1]*e.cd[1][0],inv=(a,b)=>{const X=(e.cd[1][1]*a-e.cd[0][1]*b)/D,Y=(-e.cd[1][0]*a+e.cd[0][0]*b)/D,z=Math.hypot(X,Y);return[X/z,Y/z]};
    g.lineCap='round';for(const[col,lw]of[['#000c',8*u],['#fff',4*u]]){g.strokeStyle=col;g.lineWidth=lw;g.beginPath();g.moveTo(28*u,H-30*u);g.lineTo(28*u+st*px,H-30*u);g.stroke();
      for(const[a,b]of[[0,1],[1,0]]){const[X,Y]=inv(a,b);g.beginPath();g.moveTo(W-80*u,H-80*u);g.lineTo(W-80*u+X*40*u,H-80*u+Y*40*u);g.stroke()}}
    out(`${st} ívperc`,28*u,H-44*u,20*u,'left');for(const[n,a,b]of[['É',0,1],['K',1,0]]){const[X,Y]=inv(a,b);out(n,W-80*u+X*60*u,H-80*u+Y*60*u+7*u,20*u)}
    g.restore()}
  g.fillStyle='#0b0f0f';g.fillRect(0,H,W,strip);const m=28*u,name=me();font(g,22*u,500);const nw=name?Math.min(W*.4,g.measureText(name).width)+m:0;
  text(g,title(p),m,H+44*u,32*u,{w:700,max:W-2*m-nw});if(name)text(g,name,W-m,H+44*u,22*u,{w:500,al:'right',c:'#d5dedb',max:W*.4});
  text(g,[x.tavcso?.join(', '),`${exposures(p,x)}, összesen ${light(total(p))}`,nights(x),p.szuro&&`${p.szuro} szűrő`].filter(Boolean).map(Nyelv.tr).join(' · '),m,H+80*u,21*u,{c:'#b9c6c2',max:W-2*m});
  return c};

/* a kidolgozás minden beállítása, ami eltér az alaptól */
const ADATLAP={fekete:'Feketepont',kozep:'Középtónus',feher:'Fehérpont',kiemel:'Halvány részek kiemelése',hdr:'Fényes magok visszafogása (HDR)',hofok:'Színhőmérséklet',arny:'Árnyalat: zöld – bíbor',valodi:'Valódi színarány',telit:'Telítettség',zoldki:'Zöld színzaj eltávolítása',folt:'Színfoltok kisimítása a galaxison',
  voros:'Vörös színek',sarga:'Sárga színek',zold:'Zöld színek',cian:'Kékeszöld színek',kek:'Kék színek',bibor:'Bíbor színek',eles:'Élesítés',porsav:'Sötét porsávok mélyítése',zaj:'Zajszűrés',szin:'Színzaj szűrése',halk:'Halvány részek simítása',sima:'Egyszínű háttér',vilag:'Egyszínű háttér világossága',csillag:'Csillagok visszafogása',csszin:'Csillagok saját színe',csero:'Csillagok ereje',cstelit:'Csillagok színe',csmeret:'Csillagok mérete',cslagy:'Csillagok szélének elmosása',
  kobj:'Objektum a keverőben',kcs:'Csillagok a keverőben',kr:'Piros csatorna',kg:'Zöld csatorna',kb:'Kék csatorna',k_l:'Fényességréteg (L)',k_ha:'Hidrogénréteg (Hα)',k_o3:'Oxigénréteg (OIII)',k_s2:'Kénréteg (SII)',k_1:'1. hozzáadott réteg',k_2:'2. hozzáadott réteg',k_3:'3. hozzáadott réteg'};
const recipe=(p,x,look)=>{
  const q={...BASE,...look},R=[],yes=k=>Math.abs(q[k]-BASE[k])>1e-6,sg=v=>`${v>0?'+':v<0?'−':''}${Math.round(Math.abs(v)*100)}%`;
  if(q.paletta)R.push(['Színpaletta',['','Vörös Hα, kékeszöld OIII','Csak Hα','Csak OIII','Hubble-szerű: arany és kék'][q.paletta]]);
  if(q.hatter)R.push(['Háttér átmenetei',q.hatter===2?'NSNS égboltfelméréshez mérve':'sima felülettel levonva']);
  for(const[k,n]of Object.entries(ADATLAP)){if(!yes(k)&&!(q.kulon&&k==='csero')||k==='vilag'&&!q.sima||(q.kulon?['csillag','csszin']:['csero','cstelit','csmeret','cslagy']).includes(k)||!q.kulon&&['kobj','kcs','kr','kg','kb','k_l'].includes(k))continue;const[,,a,,,d]=CSUSZ[k]||[];R.push([n,d?hu(q[k],d):a<0?sg(q[k]):pc(q[k])])}
  if(q.kulon&&q.kerek)R.push(['Kerek csillagok','újrarajzolva']);
  for(const n of nets(q))R.push([`Neurális ${n}`,'bekapcsolva']);
  if(cropped(q))R.push(['Vágás',`${Math.round((q.vjobb-q.vbal)*p.meret[0])} × ${Math.round((q.valul-q.vfel)*p.meret[1])} px`]);
  return R};

const card=(im,p,x,look)=>{
  const W=2160,H=2700,[c,g]=canvas(W,H),m=130,q=CROP.map(k=>look[k]??FULL[k]);
  /* a kép elmosva, sötétítve: kicsinyítés és több lépcsős nagyítás, így minden böngészőben egyforma */
  const k=Math.max(W/im.width,H/im.height),w=W/k,h=H/k;let[a,ga]=canvas(W/16,H/16);ga.imageSmoothingQuality='high';let[b,gb]=canvas(W/4,H/4);gb.imageSmoothingQuality='high';gb.drawImage(im,(im.width-w)/2,(im.height-h)/2,w,h,0,0,b.width,b.height);
  ga.drawImage(b,0,0,a.width,a.height);for(let i=0;i<3;i++){const[z,gz]=canvas(a.width,a.height);[[-1,-1],[1,-1],[-1,1],[1,1]].forEach(([X,Y],j)=>{gz.globalAlpha=1/(j+1);gz.drawImage(a,X*.8,Y*.8)});a=z}
  for(const s of[12,6,3]){const[z,gz]=canvas(W/s,H/s);gz.imageSmoothingQuality='high';gz.drawImage(a,0,0,z.width,z.height);a=z}
  g.imageSmoothingQuality='high';g.fillStyle='#0b0f0f';g.fillRect(0,0,W,H);g.drawImage(a,-20,-20,W+40,H+40);g.fillStyle='rgba(6,10,10,.52)';g.fillRect(0,0,W,H);
  const e=x.eg,own=p.allapot!=='csak_stack',mm=p.meret?[(q[2]-q[0])*p.meret[0],(q[3]-q[1])*p.meret[1]]:null,f=s=>e&&mm?hu(s*e.ivmp/60,0):'';
  const shot=[['Távcső',x.tavcso?.join(', ')],['Dátum',nights(x)],['Expozíció',exposures(p,x)],['Összes fény',light(total(p))],['Szűrő',p.szuro],['Képmező',e&&mm?`${f(mm[0])} × ${f(mm[1])} ívperc`:''],['Határfényesség',x.meres?.hatar?`${hu(x.meres.hatar)} magnitúdó`:'']];
  const st=own?[['Felhasznált képek',`${p.stackben} / ${p.db}`],['Kiugró pixelek szűrése',`${hu(p.szigma)} szigma${p.alapos?', két körben':''}`],['Képek súlyozása',{zaj_elesseg:'zaj és élesség',zaj:'zaj',egyforma:'egyforma'}[p.sulyozas]],['Drizzle',p.drizzle>1?'2×':''],['Érzékelő foltjai',p.mintazat?'levonva':''],['Színes pontok',p.szinpont&&p.drizzle<2?'közvetlenül stackelve':''],['Válogatás',p.legjobb<100?`a legjobb ${p.legjobb}%`:''],['Üstökös mód',p.ustokos?'igen':'']]:[['Forrás','a távcső saját stackje']];
  const clean=L=>L.filter(r=>r[1]),R=recipe(p,x,look),A=clean(shot),B=clean(st),half=(W-2*m-90)/2,n=Math.ceil(R.length/2),net=jelzesek(look);
  /* sormagasság: a teljes tartalom kitöltse, de ne feszítse szét a lapot */
  const rows=Math.max(A.length,B.length)+Math.max(1,n),row=Math.min(84,(H-1010-(net.length?40+50*net.length:0))/rows),fs=Math.min(38,row*.5);
  text(g,p.nev,m,290,150,{w:700,max:W-2*m});if(p.alias)text(g,p.alias,m,380,60,{c:'#cfe0db',max:W-2*m});
  const list=(L,X,Y,head)=>{text(g,head,X,Y,46,{w:600,c:'#8fdccf'});let y=Y+34;for(const[t,v]of L){y+=row;font(g,fs);const vw=Math.min(half*.62,g.measureText(v).width);text(g,t,X,y-row*.32,fs,{c:'#b9c6c2',max:half-vw-24});text(g,v,X+half,y-row*.32,fs,{w:600,al:'right',max:half*.62});g.fillStyle='#ffffff22';g.fillRect(X,y-2,half,2)}return y};
  const y1=Math.max(list(A,m,530,'Felvétel'),list(B,m+half+90,530,'Stackelés'))+120;
  if(R.length){list(R.slice(0,n),m,y1,'Kidolgozás');if(R.length>n)list(R.slice(n),m+half+90,y1,'')}else list([['Beállítás','automatikus nyújtás']],m,y1,'Kidolgozás');
  net.forEach((t,i)=>text(g,Nyelv.tr(t)+'.',m,H-165-50*(net.length-1-i),34,{c:'#ffd36b',max:W-2*m}));
  text(g,'Készült: FITSFighter',m,H-95,32,{c:'#9fb0ab'});if(me())text(g,me(),W-m,H-95,36,{w:600,al:'right',max:W*.55});
  return c};

/* ---- letöltés ---- */
const KINDS={png:['','png'],jpg:['','jpg'],felirat:['-feliratos','png'],adatlap:['-adatlap','png'],nagy:['-nagyitott','png']};
const makeImage=window.makeImage=async(kind,p,x,query,look)=>{
  const[tail,ext]=KINDS[kind],r=await fetch(`letoltes/${p.slug}/${kind==='nagy'?'nagyitott.png':`kesz.${kind==='jpg'?'jpg':'png'}`}${query?'?'+query:''}`);
  if(!r.ok)throw new Error((await r.json().catch(()=>({}))).detail||'A program hibát jelzett');let blob=await r.blob();
  if(kind==='felirat'||kind==='adatlap'){const im=await createImageBitmap(blob),c=(kind==='felirat'?annotate:card)(im,p,x,look);im.close();blob=await new Promise(q=>c.toBlob(q,'image/png'));if(!blob)throw new Error('A böngésző nem tudta elkészíteni a képet')}
  return{blob,name:`${p.slug}${tail}.${ext}`}};
let making=false;
document.addEventListener('click',async a=>{const b=a.target.closest('[data-ki]');if(!b||making)return;making=true;const p=project.p,x=project.x,e=project.ed,look=e?{...e.p}:x.szerk||{},query=e?Object.entries(look).map(q=>q.join('=')).join('&'):'';
  const box=busyBox(document.body,'Kép készítése teljes méretben…','busy keszul');steps(box,p.slug);
  try{const{blob,name}=await makeImage(b.dataset.ki,p,x,query,look),l=document.createElement('a');l.href=URL.createObjectURL(blob);l.download=name;document.body.append(l);l.click();l.remove();setTimeout(()=>URL.revokeObjectURL(l.href),60000);say(`Letöltve: ${name}`)}
  catch(q){say(q.message)}finally{box.remove();making=false}});
document.addEventListener('change',a=>{if(a.target.matches('.regio'))project.setRegio(a.target.checked);if(a.target.matches('.mozgo'))project.setMozgo(a.target.checked)});
document.addEventListener('input',a=>{if(a.target.matches('.kepnev'))try{localStorage.setItem('kepnev',a.target.value.trim())}catch{}});
/* a letöltés menü képes része */
window.pictures=()=>{const B=(k,t,d)=>`<button data-ki="${k}"><b>${t}</b><span class="sm mut">${d}</span></button>`;
  return B('png','Kész kép, PNG','Teljes méret, veszteség nélkül')+B('jpg','Kész kép, JPG','Kisebb fájl, megosztáshoz')+(project.x?.halok?.includes('nagyit')?B('nagy','Nagyított kép, PNG',`${project.p.drizzle>1?'A drizzle miatt már kétszeres méretű, ez élesíti':'Kétszeres méret, élesítve'} neurális hálóval: kitalált részlet is lehet rajta. Elsőre több perc.`):'')+B('felirat','Feliratos kép','PNG az objektumok nevével és a felvétel adataival')+B('adatlap','Kidolgozási adatlap','PNG elmosott háttérrel, rajta minden beállítás')+`<label class="sm mut kn">Neved a feliratos képre és az adatlapra<input type="text" class="kepnev" maxlength="60" placeholder="nem kötelező" value="${esc(me())}"></label>`+(project.x?.eg?.regiok?.length?`<label class="chk sm rg"><input type="checkbox" class="regio"${project.regio?' checked':''}> Csillagbölcsők neve is a feliratos képen</label>`:'')+(kisbolygok.utak(project.x).length?`<label class="chk sm rg"><input type="checkbox" class="mozgo"${project.mozgo?' checked':''}> Kisbolygók útja és neve is a feliratos képen</label>`:'')};
