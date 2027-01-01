/* Szerkesztő: teljes képernyős nézet. A nehéz részt (zajszűrés, élesítés, csillagok) a szerver számolja,
   a színeket és a fényeket a böngésző, ugyanazokkal a képletekkel, mint a szerkeszto.py tone() függvénye. */
const BASE={fekete:0,kozep:1,feher:1,zaj:0,szin:0,eles:0,telit:1,hatter:0,hdr:0,csillag:0,csszin:0,paletta:0,halo:0,sima:0,vilag:.05,valodi:0,kiemel:0,hofok:0,arny:0,zoldki:0,voros:0,sarga:0,zold:0,cian:0,kek:0,bibor:0,porsav:0,haloe:0,halocs:0,halk:0,folt:0,kulon:0,csero:.7,cstelit:1.3,kerek:0,csmeret:1,cslagy:0,udvar:1,kobj:1,kcs:1,kr:1,kg:1,kb:1,kmod:0,k_l:0,k_ha:0,k_o3:0,k_s2:0,k_1:0,k_2:0,k_3:0,s_ha:0xff2450,s_o3:0x18d6d0,s_s2:0xff7a30,s_1:0xffffff,s_2:0xffffff,s_3:0xffffff,vbal:0,vfel:0,vjobb:1,valul:1};
/* ezekhez a szerver új képet számol, a többit a böngésző azonnal */
const HEAVY=['zaj','szin','halk','folt','eles','hdr','csillag','csszin','sima','hatter','paletta','halo','haloe','halocs','porsav','kulon','kerek','csmeret','cslagy','udvar'];
/* a képen lévő neurális hálók nevei */
const nets=p=>[p.halo&&(p.zaj>0||p.szin>0||p.halk>0)&&'zajszűrő',p.haloe&&p.eles>0&&'élesítő',p.halocs&&['zaj','szin','halk','folt','eles','hdr','csillag','csszin','sima','porsav','kulon'].some(k=>p[k]>0)&&'csillagleszedő'].filter(Boolean);
const neural=p=>nets(p).length>0;
const netText=window.netText=p=>neural(p)?`Neurális ${nets(p).join(', ').replace(/, ([^,]*)$/,' és $1')} van a képen: kitalált részlet is lehet rajta`:'';
/* újrarajzolt csillagok: ezt is jelezni kell, mert nem a felvett csillag látszik */
const rajzolt=p=>!!(p.kulon&&p.kerek&&(p.csero??.7)>0),rajzText=p=>rajzolt(p)?'A csillagok újrarajzolva, a mért helyük, fényük és színük szerint':'';
/* minden, ami a képen nem mérés, külön mondatokban */
const jelzesek=window.jelzesek=p=>[netText(p),rajzText(p)].filter(Boolean);
const pc=v=>Math.round(v*100)+'%';
/* A kidolgozás lépései, ugyanabban a sorrendben, ahogy a szerver számol (szerkeszto.py STEPS): [jel, név, mit csinál, beállításai] */
const LEPES=[
  ['st','Stílus','Indulj ki abból, ami tetszik, utána a lépéseknél finomítsd.',[]],
  ['ha','Háttér','Az égi átmenetek és foltok levonása.',['hatter','sima']],
  ['za','Zajszűrés','Csak a csillagok nélküli rétegen dolgozik.',['zaj','szin','halk']],
  ['el','Élesítés','A galaxiskarokat és ködszálakat emeli ki.',['eles','porsav']],
  ['cs','Csillagok','A csillagréteg külön úton megy.',['csillag','csszin','csero','cstelit','csmeret','cslagy']],
  ['fe','Fények','A halvány és a fényes részek aránya.',['fekete','kozep','feher','kiemel','hdr','vilag']],
  ['sz','Színek','Telítettség és színegyensúly.',['telit','hofok','arny','valodi','zoldki','folt','voros','sarga','zold','cian','kek','bibor']],
  ['ke','Keverő','Minden réteg egy csúszka. A kis képre kattintva csak azt a réteget látod.',['kobj','kcs','kr','kg','kb','kmod','k_l','k_ha','k_o3','k_s2','k_1','k_2','k_3','s_ha','s_o3','s_s2','s_1','s_2','s_3']],
  ['va','Vágás','A zajos széleket levághatod, vagy kiválaszthatod a képarányt.',['vbal','vfel','vjobb','valul']]];
/* Csúszkák: jel → [név, rövid magyarázat, legkisebb, legnagyobb, lépés, tizedesek (nélküle százalék), súgó] */
const CSUSZ={
  halk:['Halvány részek simítása','Szemcse ellen',0,1,.01,,'Csak a köd és a karok halvány szélén tünteti el a szemcsét. 80% a jó kezdés.'],zaj:['Zajszűrés','Simább kép',0,1,.01],szin:['Színzaj szűrése','',0,1,.01],
  eles:['Részletek','Élesebb szálak',0,1,.01,,'Élesebb galaxiskarok és ködszálak.'],porsav:['Sötét porsávok mélyítése','',0,1,.01],csillag:['Csillagok visszafogása','Kisebb csillagok',0,1,.01],csszin:['Csillagok saját színe','',0,1,.01],
  csero:['Csillagok ereje','Gyenge – erős',0,1,.01,,'A csillagok saját nyújtása. 100%-on akkora, mint a ködé, 0%-on eltűnnek. A köd közben nem változik.'],cstelit:['Csillagok színe','Fehér – élénk',0,3,.01],csmeret:['Csillagok mérete','',.4,2,.01],meret:['Csillagok mérete','Kisebb – eredeti',.4,1,.01,,'A felvett csillagokat veszi kisebbre: mindegyik a saját közepe felé húzódik össze, a fénye és a színe marad. A köd nem változik.'],cslagy:['Csillagok széle','Éles – lágy',0,1,.01,,'A csillag szélét mossa össze a háttérrel (feather), a közepe éles marad. 20–30% természetes, 100% már fénykoszorú.'],
  kiemel:['Halvány részek','Külső karok, ködszél',0,1,.01,,'A galaxis külső karjait és a köd szélét emeli ki.'],hdr:['Fényes magok visszafogása (HDR)','',0,1,.01],sotet:['Háttér sötétsége','',0,1,.01],fekete:['Feketepont','',0,.6,.005,2],kozep:['Középtónus','',.3,3,.01,2],feher:['Fehérpont','',.3,1,.005,2],
  telit:['Színek','Szürke – élénk',0,4,.01],hofok:['Színhőmérséklet','Hideg – meleg',-1,1,.01],folt:['Színfoltok a galaxison','Zöld, piros foltok',0,1,.01,,'A nagy, valótlan színfoltokat simítja ki, a karok kékje és a mag sárgája marad. Galaxisokhoz való, vörös ködnél hagyd 0-n.'],
  arny:['Árnyalat: zöld – bíbor','',-1,1,.01],valodi:['Valódi színarány','',0,1,.01],zoldki:['Zöld színzaj eltávolítása','',0,1,.01],voros:['Vörös','',-1,1,.01],sarga:['Sárga','',-1,1,.01],zold:['Zöld','',-1,1,.01],cian:['Kékeszöld','',-1,1,.01],kek:['Kék','',-1,1,.01],bibor:['Bíbor','',-1,1,.01],
  kr:['Piros','',0,1.5,.01],kg:['Zöld','',0,1.5,.01],kb:['Kék','',0,1.5,.01],
  sima:['Egyszínű háttér erőssége','',0,1,.01]};
/* a két összetett csúszka: a zajszűrés a színzajt is viszi, a háttér sötétsége pedig egyszínű háttérnél annak a világosságát */
const KULON={meret:{get:p=>Math.min(1,p.csmeret),set:(p,v)=>{p.csmeret=v}},zaj:{get:p=>p.zaj,set:(p,v)=>{p.zaj=v;p.szin=Math.min(1,v*2.25)}},sotet:{get:p=>p.sima>0?1-p.vilag/.15:p.fekete/.2,set:(p,v)=>{if(p.sima>0)p.vilag=.15*(1-v);else p.fekete=Math.min(.2*v,p.feher-.02)}}};

const HUE=['voros','sarga','zold','cian','kek','bibor'];
const CSKOD=300;/* ezzel a nyújtással utazik a csillagréteg (szerkeszto.py STAR_CODE) */
/* a keverő: mit kell egy képponttal csinálni (kevero.py); null, ha nem változtat a képen */
const KEVH=['l','ha','o3','s2','1','2','3'];
const keverve=p=>['kobj','kcs','kr','kg','kb'].some(k=>Math.abs((p[k]??1)-1)>1e-6)||KEVH.some(s=>(p['k_'+s]||0)>1e-6);
const keverd=(q,maps,kulon)=>{if(!q.egy&&!keverve(q))return null;
  const lv=(k,n,al=0)=>{const t=new Float32Array(n+1);for(let i=0;i<=n;i++){const x=Math.min(1,i/n),v=k<=1?k*x:1-Math.pow(1-x,k);t[i]=1-(1-v)*(1-al)}return t},m={add:[],mod:q.kmod};
  if(kulon||q.egy){m.o=lv(q.kobj,4096,q.kobj<1?.05*(1-q.kobj):0);m.c=['kr','kg','kb'].map(k=>Math.abs(q[k]-1)>1e-6?lv(q[k],4096):null);m.s=lv(q.kcs,4096);if(q.k_l>0&&maps?.l){m.l=maps.l.d;m.lw=Math.min(1,q.k_l);m.lk=Math.max(1,q.k_l)}}
  for(const s of KEVH.slice(1))if(q['k_'+s]>0&&maps?.[s]){const c=q['s_'+s];m.add.push({d:maps[s].d,n:maps[s].ch,t:lv(q['k_'+s],255),c:[(c>>16&255)/255,(c>>8&255)/255,(c&255)/255]})}
  return m.o||m.add.length?m:null};
/* ugyanaz a beállítás, de csak egy réteg látszik */
const csakez=(p,id)=>({...p,egy:1,kobj:+(id==='obj'),kcs:+(id==='cs'),kr:1,kg:1,kb:1,kmod:0,...Object.fromEntries(KEVH.map(s=>['k_'+s,+(s===id)])),...(KEVH.includes(id)?{['s_'+id]:0xffffff}:{})});
const render=(d,q,o,cs,cf,maps)=>{const mx=keverd(q,maps,!!cs);const N=65536,lut=new Float32Array(N),sm=q.sima||0,back=.2-.04*sm,lo=q.fekete+sm*Math.max(0,.16-q.fekete),hi=Math.max(q.feher,lo+.01),ig=1/q.kozep,fl=sm*q.vilag,fk=1-fl,real=q.valodi||0,lift=q.kiemel||0,t=q.telit,qb=back/(1-back);
  const T=q.hofok||0,M=q.arny||0,bal=T!==0||M!==0,g0=2**(.8*T+.25*M),g1=2**(-.5*M),g2=2**(-.8*T+.25*M),zk=q.zoldki||0,hs=HUE.map(k=>q[k]||0),hue=hs.some(v=>v);
  for(let i=0;i<N;i++)lut[i]=Math.pow(Math.min(1,Math.max(0,((i-1)/65534-lo)/(hi-lo))),ig);
  let gain,lev=0;if(lift){gain=new Float32Array(4097);lev=fl+fk*Math.pow(Math.max(0,Math.min(1,(back-lo)/(hi-lo))),ig);const D=Math.exp(4.6*lift)-1,G=.4,at=Math.asinh(D*G),sl=D/Math.sqrt(1+(D*G)**2),end=at+sl*(1-G);for(let i=0;i<4097;i++){const y=i/4096,u=(y-lev)/(1-lev);gain[i]=y>lev?(lev+(1-lev)*(u<=G?Math.asinh(D*u):at+sl*(u-G))/end)/y:1}}
  /* külön nyújtott csillagok: csillagfeny.py shine() */
  const ck=cs?cf*2**(6*(q.csero-1)):0,cv=cs?Math.min(1,q.csero/.1):0,ct=q.cstelit;let xl;if(cs){xl=new Float32Array(N);for(let i=0;i<N;i++){const v=i/65535;xl[i]=v/(CSKOD-(CSKOD-1)*v)}}
  for(let i=0,j=0;i<d.length;i+=3,j+=4){let a=d[i],g=d[i+1],c=d[i+2];if(g===0){o[j]=o[j+1]=o[j+2]=0;continue}
    if(bal||real){let R=Math.min(.999,(a-1)/65534),H=Math.min(.999,(g-1)/65534),B=Math.min(.999,(c-1)/65534),A=R/(1-R),G=H/(1-H),C=B/(1-B);
      if(bal){A=Math.max(0,qb+(A-qb)*g0);G=Math.max(0,qb+(G-qb)*g1);C=Math.max(0,qb+(C-qb)*g2);R=A/(1+A);H=G/(1+G);B=C/(1+C);if(real){if(R>.999){R=.999;A=999}if(H>.999){H=.999;G=999}if(B>.999){B=.999;C=999}}}
      if(real){const y=.3*R+.5*H+.2*B;let w=(y-back)/.12;if(w>0){w=w>1?1:w;w=w*w*(3-2*w)*real;const D=Math.max(.3*A+.5*G+.2*C-qb,1e-3),f=(v,z)=>z+w*(y*Math.min(3,Math.max(0,(v-qb)/D))-z);R=f(A,R);H=f(G,H);B=f(C,B);const m=Math.max(R,H,B);if(m>1){const k=(1-y)/(m-y);R=y+(R-y)*k;H=y+(H-y)*k;B=y+(B-y)*k}}}
      a=(R>0?R:0)*65534+1.5|0;g=(H>0?H:0)*65534+1.5|0;c=(B>0?B:0)*65534+1.5|0}
    let r=lut[a],G=lut[g],b=lut[c];
    if(t!==1){const y=.3*r+.5*G+.2*b,m=(y-.12)*4,k=t>1?1+(t-1)*(m<0?0:m>1?1:m):t;r=y+(r-y)*k;G=y+(G-y)*k;b=y+(b-y)*k;r=r<0?0:r>1?1:r;G=G<0?0:G>1?1:G;b=b<0?0:b>1?1:b}
    if(zk){const m=(r+b)/2;if(G>m)G+=zk*(m-G)}
    if(hue){const X=Math.max(r,G,b),Y=Math.min(r,G,b),D=X-Y;if(D>1e-6){let h=X===r?((G-b)/D+6)%6:X===G?(b-r)/D+2:(r-G)/D+4;const n=Math.min(5,h|0),z=h-n,k=1+hs[n]*(1-z)+hs[(n+1)%6]*z,y=.3*r+.5*G+.2*b;r=y+(r-y)*k;G=y+(G-y)*k;b=y+(b-y)*k;r=r<0?0:r>1?1:r;G=G<0?0:G>1?1:G;b=b<0?0:b>1?1:b}}
    r=fl+fk*r;G=fl+fk*G;b=fl+fk*b;
    if(lift){const y=.3*r+.5*G+.2*b;if(y>lev){const p=y*4096,n=p|0,k=n>4095?gain[4096]:gain[n]+(gain[n+1]-gain[n])*(p-n),Y=y*k;r*=k;G*=k;b*=k;const m=Math.max(r,G,b);if(m>1){const h=Math.max(0,(1-Y)/(m-Y));r=Y+(r-Y)*h;G=Y+(G-Y)*h;b=Y+(b-Y)*h}}}
    let sr=0,sg=0,sb=0;if(cs&&(cs[i]||cs[i+1]||cs[i+2])){let R=xl[cs[i]],H=xl[cs[i+1]],B=xl[cs[i+2]];if(bal){R*=g0;H*=g1;B*=g2}const y=.3*R+.5*H+.2*B,v=Math.min(1,ck*y/((ck-1)*y+1))*cv;R=Math.max(0,v*(1+(R/y-1)*ct));H=Math.max(0,v*(1+(H/y-1)*ct));B=Math.max(0,v*(1+(B/y-1)*ct));const m=Math.max(R,H,B);if(m>1){const k=(1-v)/Math.max(m-v,1e-6);R=v+(R-v)*k;H=v+(H-v)*k;B=v+(B-v)*k}sr=R;sg=H;sb=B}
    if(mx){const n=i/3;if(mx.o){const C=mx.c;r=mx.o[r*4096+.5|0];G=mx.o[G*4096+.5|0];b=mx.o[b*4096+.5|0];if(C[0])r=C[0][r*4096+.5|0];if(C[1])G=C[1][G*4096+.5|0];if(C[2])b=C[2][b*4096+.5|0];
        if(mx.l){const L=mx.l[n]/255,z=L>.1?1:L*10,y=.3*r+.5*G+.2*b,Y=Math.min(1,Math.max(0,y+mx.lw*z*z*(3-2*z)*(L*mx.lk-y))),k=Y/Math.max(y,1e-3);r=Math.min(1,r*k);G=Math.min(1,G*k);b=Math.min(1,b*k)}
        sr=mx.s[sr*4096+.5|0];sg=mx.s[sg*4096+.5|0];sb=mx.s[sb*4096+.5|0]}}
    if(sr||sg||sb){r=1-(1-r)*(1-sr);G=1-(1-G)*(1-sg);b=1-(1-b)*(1-sb)}
    if(mx)for(const a of mx.add){const n=a.n===1?i/3:i,f=a.n===1?0:1,A=a.t[a.d[n]]*a.c[0],B=a.t[a.d[n+f]]*a.c[1],C=a.t[a.d[n+2*f]]*a.c[2];
      if(mx.mod===0){r=1-(1-r)*(1-A);G=1-(1-G)*(1-B);b=1-(1-b)*(1-C)}else if(mx.mod===1){r=Math.min(1,r+A);G=Math.min(1,G+B);b=Math.min(1,b+C)}else{if(A>r)r=A;if(B>G)G=B;if(C>b)b=C}}
    o[j]=r*255;o[j+1]=G*255;o[j+2]=b*255}};

project.edit=async function(){
  if(this.ed)return;
  const x=this.x,e=this.ed={p:{...BASE,...(x.szerk||{})},data:null,slug:this.slug,l:'st',eddig:false,ki:{}},p0=this.p;let saved=JSON.stringify(e.p);
  document.body.classList.add('szerk');$('#side').hidden=true;$('#ed').hidden=false;$('#lsor').hidden=false;
  $('#eb').innerHTML=`<span class="sm mut" id="edirty" role="status"></span><button class="btn ic" id="eundo" title="Visszavonás (Ctrl+Z)" aria-label="Visszavonás">↶</button><button class="btn ic" id="eredo" title="Újra (Ctrl+Shift+Z)" aria-label="Újra">↷</button><button class="btn ic" data-sugo title="Súgó (F1)" aria-label="Súgó">?</button><button class="btn" id="eold" aria-pressed="false">Előtte–utána</button><button class="btn pri" id="esave">Mentés</button>`;
  const van=n=>x.halok?.includes(n),csusz=k=>{const[n,t,a,b,s,,h]=CSUSZ[k];return`<div class="set"${h?` title="${h}"`:''}><label for="s-${k}">${n}${t?`<span class="sm mut">${t}</span>`:''}</label><output class="num" id="s-${k}-o"></output><input type="range" id="s-${k}" min="${a}" max="${b}" step="${s}"></div>`};
  const kapcs=(id,n,t)=>`<div class="set tog"><label for="${id}">${n}${t?`<span class="sm mut">${t}</span>`:''}</label><input type="checkbox" class="sw" id="${id}"></div>`,tobb=(n,b)=>`<details class="grp"><summary>${n}<i hidden>módosítva</i></summary>${b}</details>`;
  const halo=(k,n,t)=>`<div class="neu">${kapcs('e-'+k,n,t)}<p class="sm mut"><b>Kitalálhat olyan részletet, ami nincs az égen.</b> Az adatlapon szerepel, a képre nem írjuk rá.</p></div>`;
  const PIP='<div class="tools pip"><button class="btn" data-pip aria-pressed="false">Fehér kijelölése a képen</button><button class="btn" data-seml>Semleges</button></div>';
  const LAP={
    st:`<div class="sabl" id="sabl"></div><h3>Stílusok</h3><div class="cards" id="cards"></div><form class="tools" id="nform" hidden><input type="text" id="e-nev" maxlength="40" placeholder="A stílus neve" aria-label="A stílus neve"><button class="btn">Elteszem</button></form><p class="sm mut">A stílus minden lépést beállít. A nyers mesterkép (FITS) nem változik.</p>`,
    ha:`<div class="set tog"><label for="e-hatter">Átmenetek kiegyenlítése</label><select id="e-hatter"><option value="0">Nem kell</option><option value="1">Sima felülettel</option>${x.felmeres?'<option value="2">Égbolthoz mérve</option>':''}</select></div>${x.felmeres?'<p class="sm mut">Égbolthoz mérve: az NSNS égboltfelmérésből tudja, melyik halvány fény valódi. A sávokat és foltokat levonja, a ködöt meghagyja.</p>':''}${kapcs('s-egysz','Egyszínű háttér','Eltűnnek a foltok, a galaxis és a csillagok maradnak. Ködnél a leghalványabb derengést is elviszi.')}${tobb('További beállítások',csusz('sima'))}`,
    za:csusz('zaj')+csusz('halk')+tobb('További beállítások',csusz('szin'))+(van('zaj')?halo('halo','Neurális zajszűrő','A Zajszűrés csúszka erejével. Az első számolás fél–egy perc.'):''),
    el:csusz('eles')+csusz('porsav')+(van('nagyit')?halo('haloe','Neurális élesítő','A Részletek csúszka erejével. Nagy távcsövek galaxis- és ködképein tanult, a zajt is csökkenti. A színekhez nem nyúl.'):''),
    cs:kapcs('e-kulon','Külön nyújtott csillagok','A köd csúszkái nem hizlalják őket.')+`<div data-kulon="0">${csusz('csillag')+csusz('csszin')}</div><div data-kulon="1">${csusz('csero')+`<div data-kerek="0">${csusz('meret')}</div>`+csusz('cslagy')+csusz('cstelit')+kapcs('e-udvar','Fényudvar levonása','A fényes csillagok körüli derengést viszi el. Kék reflexiós ködnél kapcsold ki.')}<div class="neu">${kapcs('e-kerek','Kerek csillagok','Újrarajzolja őket. A bemozdult, kómás csillagokat is rendbe teszi.')}<div data-kerek="1">${csusz('csmeret')}</div><p class="sm mut"><b>Rajzolt csillag kerül a képre, a mért helye, fénye és színe szerint.</b> Az adatlapon szerepel, a képre nem írjuk rá.</p></div></div>`+(van('csillag')?halo('halocs','Neurális csillagleszedő','A csillagok külön rétegét ez választja le: a visszafogásnál, az élesítésnél és a letölthető rétegeknél is.'):''),
    fe:`<canvas id="hist" role="img" aria-label="Hisztogram a fekete-, közép- és fehérponttal"></canvas>${csusz('kiemel')+csusz('hdr')+csusz('sotet')+tobb('További beállítások',csusz('fekete')+csusz('kozep')+csusz('feher'))}`,
    sz:`${x.ketsavos?`<div class="set tog"><label for="e-pal">Kétsávos szűrő</label><select id="e-pal"><option value="0">Természetes szín</option><option value="4">Hubble-szerű: arany és kék</option><option value="1">Vörös Hα, kékeszöld OIII</option><option value="2">Csak Hα</option><option value="3">Csak OIII</option></select></div>`:''}${csusz('telit')+csusz('hofok')+PIP+(x.ketsavos?'':csusz('folt'))/* kétsávosnál más a színek értelme */+tobb('További beállítások',csusz('arny')+csusz('valodi')+csusz('zoldki'))+tobb('Színek egyenként',HUE.map(csusz).join(''))}`,
    ke:`<div id="kevero"></div><div data-kulon="1">${tobb('Színcsatornák',csusz('kr')+csusz('kg')+csusz('kb'))}</div>`,
    va:'<div id="vagobox"></div>'};
  $('#ed').innerHTML=LEPES.map(([k,n,d])=>`<section data-l="${k}" hidden><div class="lcim"><h2>${n}</h2>${k==='st'?'':`<input type="checkbox" class="sw" data-be="${k}" aria-label="${n} bekapcsolva">`}</div><p class="sm mut">${d}</p>${LAP[k]}</section>`).join('')+`<div class="lvege"><label class="chk" id="eddigl"><input type="checkbox" id="eddig">A képet csak eddig a lépésig mutasd</label><p class="sm mut" id="kis" hidden>A kép nagy, ezért szerkesztés közben kicsinyítve látod. A mentés és a letöltés teljes méretű.</p></div>`;
  $('#lsor').innerHTML=LEPES.map(([k,n],i)=>`${i?'<i class="ar" aria-hidden="true"></i>':''}<button data-lep="${k}" aria-pressed="false"><span class="lkep">${i?'':'<b aria-hidden="true">✦</b>'}</span><b>${n}</b><small></small></button>`).join('');

  const c=document.createElement('canvas'),g=c.getContext('2d'),c2=document.createElement('canvas'),g2=c2.getContext('2d'),view=$('#view');
  let img=null,img2=null,raf=0,ctl=null,timer=0,lazy=0,elo=false,hist=null,had='',key='',before=null,cut=.5,drag=false,items=[],cel=null,fajta='',kesz=false,past=[saved],at=0,lapkep='',ltimer=0,lsig='';
  const alive=()=>this.ed===e&&$('#ed'),cmp=()=>$('#eold')?.getAttribute('aria-pressed')==='true',state=()=>JSON.stringify(e.p),same=q=>Object.keys(BASE).filter(k=>!CROP.includes(k)).every(k=>Math.abs((q[k]??BASE[k])-e.p[k])<1e-6);
  const busy=t=>{view.querySelector('.busy')?.remove();if(t)steps(busyBox(view,t),e.slug)};
  /* amit a kép mutat: minden, vagy csak a kiválasztott lépésig. A hálók és a paletta kapcsolója marad, mert átállításuk újraszámolással járna */
  const most=()=>{const n=LEPES.findIndex(l=>l[0]===e.l);if(!e.eddig||n<1||e.l==='va')return e.p;const q={...e.p};for(const l of LEPES.slice(n+1,-1))for(const k of l[3])q[k]=BASE[k];return q};
  e.valtozott=()=>state()!==saved;e.kerdes=()=>Object.entries(e.p).map(q=>q.join('=')).join('&');

  /* ---- rajzolás: húzás közben negyed annyi pixellel, hogy ne akadjon ---- */
  const paint=()=>{raf=0;if(!alive()||!e.data)return;let q={...most(),sima:e.sima};if(e.solo)q=csakez(q,e.solo);const fel=s=>Object.fromEntries(Object.entries(e.maps).map(([k,m])=>[k,{ch:m.ch,d:m[s]}]));
    if(drag&&c.width>700){render(e.half,q,img2.data,e.csh,e.cf,fel('f'));g2.putImageData(img2,0,0);g.drawImage(c2,0,0,c.width,c.height)}else{render(e.data,q,img.data,e.cs,e.cf,fel('d'));g.putImageData(img,0,0);kev.kepek()}bars();line()};
  const line=()=>{const on=cmp()&&before;if(on)g.putImageData(before,0,0,0,0,Math.round(cut*c.width),c.height);this.cut=on?cut:null;this.over()};
  const soon=()=>{if(!raf)raf=requestAnimationFrame(paint)};
  this.setcut=v=>{cut=Math.min(.98,Math.max(.02,v));soon()};
  const marks=()=>{const p=e.p;return{fekete:p.fekete,kozep:p.fekete+(p.feher-p.fekete)*Math.pow(.5,p.kozep),feher:p.feher}};
  const bars=()=>{const H=$('#hist');if(!H||!hist||!H.clientWidth)return;const R=devicePixelRatio||1,W=H.clientWidth,T=H.clientHeight;H.width=W*R;H.height=T*R;const q=H.getContext('2d');q.scale(R,R);q.globalCompositeOperation='screen';
    hist.h.forEach((v,n)=>{q.fillStyle=['#d8453a','#3f9d4d','#3f6fe0'][n];q.beginPath();q.moveTo(0,T);for(let i=0;i<256;i++)q.lineTo(i/255*W,T-Math.sqrt(v[i]/hist.m)*(T-12));q.lineTo(W,T);q.fill()});q.globalCompositeOperation='source-over';
    for(const[k,v]of Object.entries(marks())){const X=Math.min(W-1.5,Math.max(1.5,v*W));q.strokeStyle=q.fillStyle=k==='fekete'?'#9aa5a2':k==='feher'?'#fff':'#8fdccf';q.lineWidth=2;q.beginPath();q.moveTo(X,0);q.lineTo(X,T);q.stroke();q.beginPath();q.arc(Math.min(W-7,Math.max(7,X)),T-9,6,0,7);q.fill()}};

  e.maps={};e.solo=null;
  const kev=keveroUI(e,x,{alive,soon,meret:()=>[c.width,c.height],busy:t=>busy(t),changed:()=>changed(),huz:v=>{drag=v;show();soon();if(v&&!elo)later()}});

  /* ---- a szerver által számolt kép ---- */
  const heavy=()=>{const q=most();return HEAVY.map(k=>k+'='+q[k]).join('&')};
  const get=async()=>{clearTimeout(lazy);elo=true;const u=heavy(),q0=most(),k=[e.p.hatter,e.p.paletta,e.p.halo,e.p.haloe,e.p.halocs,e.p.kulon,e.p.udvar].join(),sm=q0.sima;if(u===had)return kepek();ctl?.abort();const mine=ctl=new AbortController();
    busy(k===key?'Számolás…':e.p.halo||e.p.haloe||e.p.halocs?'Neurális háló indul, akár egy percig is tarthat…':'Előkészítés, 10–30 másodperc…');
    try{const r=await fetch(`api/projekt/${e.slug}/szerkeszto?${u}`,{signal:mine.signal});if(!r.ok)throw new Error((await r.json().catch(()=>({}))).detail||'A program hibát jelzett');const b=await r.arrayBuffer();if(!alive())return;
      const W=+r.headers.get('X-Szelesseg'),H=+r.headers.get('X-Magassag'),d=new Uint16Array(b,0,W*H*3),w=W>>1,h=H>>1,N=+r.headers.get('X-Csillagok'),F=+r.headers.get('X-Nyujtas');e.data=d;e.cs=e.csh=null;e.cf=F;
      if(F){/* a csillagos pontok sorszáma és fénye a kép után jön */const t=Math.ceil(W*H*6/4)*4,at=new Uint32Array(b,t,N),v=new Uint16Array(b,t+4*N,3*N),cs=e.cs=new Uint16Array(W*H*3);for(let i=0,j=0;i<N;i++,j+=3){const q=at[i]*3;cs[q]=v[j];cs[q+1]=v[j+1];cs[q+2]=v[j+2]}
        const s=e.csh=new Uint16Array(w*h*3);for(let y=0,j=0;y<h;y++)for(let X=0,i=y*2*W*3;X<w;X++,i+=6,j+=3){s[j]=cs[i];s[j+1]=cs[i+1];s[j+2]=cs[i+2]}}
      e.sima=sm;had=u;
      if(c.width!==W||c.height!==H||!img){c.width=W;c.height=H;img=g.createImageData(W,H);img.data.fill(255);c2.width=w;c2.height=h;img2=g2.createImageData(w,h);img2.data.fill(255)}
      const s=e.half=new Uint16Array(w*h*3);for(let y=0,j=0;y<h;y++)for(let X=0,i=y*2*W*3;X<w;X++,i+=6,j+=3){s[j]=d[i];s[j+1]=d[i+1];s[j+2]=d[i+2]}
      const q=[0,1,2].map(()=>new Uint32Array(256));for(let i=0;i<s.length;i+=3)if(s[i+1])for(let n=0;n<3;n++)q[n][s[i+n]>>8]++;hist={h:q,m:Math.max(...q.map(a=>Math.max(...a.subarray(1,255))))||1};
      $('#kis').hidden=+r.headers.get('X-Kicsinyites')>=1;if(!c.isConnected){this.canvas(c);this.refit()}busy('');paint();key=k;kepek();kev.tolt(e.l==='ke')}
    catch(q){if(q.name!=='AbortError'&&alive()){busy('');say(q.message)}}};
  const later=()=>{clearTimeout(timer);timer=setTimeout(get,180)};
  /* a nehéz számolás csak akkor indul, ha tényleg szerkesztesz: a mentett kép addig is látszik */
  const indul=()=>{if(!elo&&alive()&&this.most==='kidolgozas')get()};
  e.ujra=()=>{had=key=lsig='';before=null;kev.ujra();if(elo)get();else this.pic()};

  /* ---- kis képek a lépésekről ---- */
  const kepek=()=>{clearTimeout(ltimer);ltimer=setTimeout(async()=>{if(!alive()||!e.data||drag)return;const u=e.kerdes();if(u===lsig)return;try{const r=await fetch(`api/projekt/${e.slug}/lepesek.jpg?${u}`);if(!r.ok||!alive())return;const url=URL.createObjectURL(await r.blob());lsig=u;
      const im=new Image();im.onload=()=>{if(lapkep)URL.revokeObjectURL(lapkep);lapkep=url;$$('#lsor .lkep').forEach((k,i)=>{if(i){k.style.backgroundImage=`url(${url})`;k.style.backgroundPosition=`0 ${(i-1)/(LEPES.length-2)*100}%`}})};im.src=url}catch{}},350)};

  /* ---- sablon a célpont fajtájához: a felismert fajta áll elöl, a listából másik is választható ---- */
  const alap=s=>{e.p={...BASE,...s.beallitas,...Object.fromEntries(CROP.map(k=>[k,e.p[k]]))};e.ki={};changed()};
  const sablon=()=>{const S=items.filter(s=>s.sablon),B=$('#sabl');if(!S.length){B.innerHTML='<span class="ph0 wait"></span><p class="sm mut">Megnézem, mi van a képen…</p>';return}
    fajta=fajta||S.find(s=>same(s.beallitas))?.sablon||cel?.fajta||'';const s=S.find(q=>q.sablon===fajta),i=items.indexOf(s);
    B.innerHTML=`<div class="card">${s?`<button data-s="${i}" aria-pressed="${same(s.beallitas)}">${s.kep?`<img src="${s.kep}" alt="">`:'<span class="ph0 wait"></span>'}<span>Sablon</span></button>`:'<span class="ph0" aria-hidden="true">?</span>'}</div><div><label for="e-fajta">Mi van a képen?</label><select id="e-fajta">${s?'':'<option value="">Válaszd ki…</option>'}${S.map(q=>`<option value="${q.sablon}"${q===s?' selected':''}>${q.nev}</option>`).join('')}</select><p class="sm mut">${cel?.nev?`<span>Felismertem:</span> <b translate="no">${esc(cel.nev)}</b>${cel.alias?`, <span>${esc(cel.alias)}</span>`:''}`:cel?'<span>A fényekből tippelem, mert a katalógusban nincs itt ismert égitest.</span>':kesz?'<span>Nem ismertem fel a célpontot, válaszd ki te.</span>':''}</p></div>`;
    $('#e-fajta').onchange=q=>{fajta=q.target.value;const s=S.find(z=>z.sablon===fajta);if(s){sablon();alap(s)}};const b=B.querySelector('[data-s]');if(b)b.onclick=()=>alap(s)};
  /* ---- stílusok ---- */
  const cards=()=>{$('#cards').innerHTML=(items.length?items.map((s,i)=>s.sablon?'':`<div class="card"><button data-s="${i}" aria-pressed="${same(s.beallitas)}">${s.kep?`<img src="${s.kep}" alt="">`:'<span class="ph0 wait"></span>'}<span>${esc(s.nev)}</span></button>${s.id?`<button class="del" data-d="${i}" aria-label="${esc(s.nev)} törlése" title="Törlés">×</button>`:''}</div>`).join(''):Array(4).fill('<div class="card"><button disabled><span class="ph0"></span><span>…</span></button></div>').join(''))+`<div class="card"><button id="addst"><span class="ph0">+</span><span>Saját stílus</span></button></div>`;
    sablon();$$('[data-s]').forEach(b=>b.onclick=()=>alap(items[b.dataset.s]));
    $$('[data-d]').forEach(b=>b.onclick=async()=>{const s=items[b.dataset.d];if(!confirm(`Törlöd a(z) „${s.nev}” stílust?`))return;try{await api('api/valtozat/'+s.id,'DELETE');items=items.filter(q=>q!==s);cards();say('Törölve.')}catch(q){say(q.message)}});
    $('#addst').onclick=()=>{$('#nform').hidden=!$('#nform').hidden;if(!$('#nform').hidden)$('#e-nev').focus()}};
  const styles=async()=>{const u=`api/projekt/${e.slug}/stilusok?paletta=0&halo=${e.p.halo}`;try{for(const t of['&kepek=false','']){const r=await api(u+t);if(!alive())return;items=r.elemek;cel=r.sablon;kesz=!t;cards();show()}}catch(q){if(alive())say(q.message)}};
  $('#nform').onsubmit=async q=>{q.preventDefault();const n=$('#e-nev').value.trim();if(!n){say('Előbb írj be egy nevet.');return}try{await api(`api/projekt/${e.slug}/valtozat`,'POST',{nev:n,beallitas:e.p});$('#nform').hidden=true;$('#e-nev').value='';await styles();say(`„${n}” a stílusok közé került.`)}catch(z){say(z.message)}};

  /* ---- lépések: melyik aktív, mi van beállítva benne ---- */
  const aktiv=k=>{const l=LEPES.find(q=>q[0]===k);if(k==='cs')return !!(e.p.kulon||e.p.csillag>0||e.p.csszin>0);if(k==='ke')return keverve(e.p);return l[3].some(q=>Math.abs(e.p[q]-BASE[q])>1e-6&&!(q==='vilag'&&!e.p.sima))};
  const jel=k=>{const p=e.p;if(k==='st'){const s=items.find(q=>same(q.beallitas));return s?s.nev:'egyéni'}if(!aktiv(k))return k==='va'?'teljes kép':'kikapcsolva';
    return{ha:[['','sima felülettel','égbolthoz mérve'][p.hatter],p.sima>0&&'egyszínű'].filter(Boolean).join(', '),za:pc(p.zaj||p.halk||p.szin),el:pc(p.eles||p.porsav),cs:p.kulon?p.kerek?'kerek':pc(p.csero):pc(p.csillag||p.csszin),fe:'módosítva',sz:pc(p.telit),ke:kev.nev(),va:'levágva'}[k]};
  const halos=k=>({za:e.p.halo&&(e.p.zaj>0||e.p.szin>0||e.p.halk>0),el:e.p.haloe&&e.p.eles>0,cs:e.p.halocs&&neural({...e.p,halo:0,haloe:0})})[k];
  const lep=k=>{const volt=e.l;e.l=k;$$('#ed section').forEach(s=>s.hidden=s.dataset.l!==k);$$('[data-lep]').forEach(b=>{const on=b.dataset.lep===k;b.setAttribute('aria-pressed',on);if(on)b.scrollIntoView({block:'nearest',inline:'nearest'})});$('#eddigl').hidden=k==='st'||k==='va';
    try{sessionStorage.setItem('lepes',k)}catch{}if(k==='ke')kev.nyit();else kev.zar();sugo.mozdul();if((k==='va')!==(volt==='va'))uncrop.mod(k==='va');bars();if(e.eddig){soon();if(heavy()!==had)later()}};
  $$('[data-lep]').forEach((b,i,B)=>{b.onclick=()=>{indul();lep(b.dataset.lep)};b.onkeydown=q=>{const d={ArrowRight:1,ArrowLeft:-1}[q.key];if(d&&B[i+d]){q.preventDefault();B[i+d].focus();B[i+d].click()}}});
  $('#eddig').onchange=q=>{e.eddig=q.target.checked;indul();soon();if(heavy()!==had)later()};
  /* kikapcsoláskor megjegyzi a beállításokat; bekapcsoláskor azokat, vagy a sablon értékeit teszi vissza */
  $$('[data-be]').forEach(b=>b.onchange=()=>{const k=b.dataset.be,K=[...LEPES.find(q=>q[0]===k)[3],...(k==='cs'?['kulon','kerek','udvar']:[])],of=q=>Object.fromEntries(K.map(z=>[z,q[z]??BASE[z]]));
    if(!b.checked){e.ki[k]=of(e.p);Object.assign(e.p,of(BASE))}else{const kezd={ha:{hatter:x.felmeres?2:1},za:{zaj:.5,szin:1},el:{eles:.6},cs:{kulon:1,csero:.7,cstelit:1.6,cslagy:.2},fe:{fekete:.1,feher:.95},sz:{telit:1.6},ke:x.ketsavos?{k_ha:.45}:{...(e.p.kulon?{}:KULONKEZD),kcs:.6},va:x.vagas?Object.fromEntries(CROP.map((z,i)=>[z,x.vagas[i]])):{vbal:.05,vfel:.05,vjobb:.95,valul:.95}}[k],ki=items.find(s=>s.sablon&&s.sablon===fajta)||items.find(s=>!s.sablon),aj=ki&&k!=='va'&&k!=='ke'?of(ki.beallitas):null;
      Object.assign(e.p,e.ki[k]||(aj&&K.some(z=>aj[z]!==BASE[z])?aj:{...of(BASE),...kezd}))}if(k==='ke')kev.tolt();changed();if(k==='va')this.over()});

  /* ---- vezérlők ---- */
  const show=()=>{const p=e.p,illik=items.find(s=>s.sablon&&same(s.beallitas));if(illik&&illik.sablon!==fajta){fajta=illik.sablon;sablon()}/* visszavonás után is azt a fajtát mutassa, amelyik a képen van */
    for(const[k,[,,a,b,,d]]of Object.entries(CSUSZ)){const s=$('#s-'+k);if(!s)continue;const v=KULON[k]?KULON[k].get(p):p[k];s.value=Math.min(b,Math.max(a,v));$('#s-'+k+'-o').textContent=d?hu(v,d):pc(Math.min(b,Math.max(a,v)))}
    $('#s-egysz').checked=p.sima>0;$('#e-hatter').value=p.hatter;$$('[data-kulon]').forEach(q=>q.hidden=+q.dataset.kulon!==p.kulon);$$('[data-kerek]').forEach(q=>q.hidden=+q.dataset.kerek!==p.kerek);for(const k of['halo','haloe','halocs','kulon','kerek','udvar'])if($('#e-'+k))$('#e-'+k).checked=!!p[k];if($('#e-pal'))$('#e-pal').value=p.paletta;
    kev.show();
    $$('#ed .grp').forEach(s=>{if(s.closest('#kevero'))return;const K=$$('input[type=range]',s).map(q=>q.id.slice(2));s.querySelector('i').hidden=K.every(k=>Math.abs(p[k]-BASE[k])<1e-6)});
    $$('[data-be]').forEach(b=>b.checked=aktiv(b.dataset.be));$$('[data-lep]').forEach(b=>{const k=b.dataset.lep,t=jel(k),m=b.querySelector('small');if(m.textContent!==t)m.textContent=t;b.classList.toggle('off',k!=='st'&&k!=='va'&&!aktiv(k));b.classList.toggle('hl',!!halos(k));b.title=halos(k)?'Neurális háló dolgozik benne':''});const st=items.find(q=>same(q.beallitas)),sk=$('#lsor .lkep'),su=st?.kep||'';if(sk.dataset.u!==su){sk.dataset.u=su;sk.classList.toggle('van',!!su);sk.style.backgroundImage=su?`url(${su})`:''}
    $$('[data-s]').forEach(b=>b.setAttribute('aria-pressed',same(items[b.dataset.s].beallitas)));
    $('#edirty').textContent=e.valtozott()?'Nincs elmentve':'';$('#esave').disabled=!e.valtozott();let w=$('.vw .nw');const jel_=jelzesek(p);if(jel_.length){if(!w){$('.vw').insertAdjacentHTML('beforeend','<div class="nw" role="status"></div>');w=$('.vw .nw')}const t=jel_.map(q=>`<span>${q}</span>`).join('<br>');if(w.dataset.t!==t){w.dataset.t=t;w.innerHTML=t}}else w?.remove();$('#eundo').disabled=at<1;$('#eredo').disabled=at>=past.length-1;if(this.labels)this.over()};
  const commit=()=>{const s=state();if(s===past[at])return;past=past.slice(0,at+1);past.push(s);if(past.length>80)past.shift();at=past.length-1};
  const frissit=()=>{show();soon();kev.tolt();if(!elo||heavy()!==had)later();else kepek()};
  const changed=()=>{commit();frissit()};
  const step=d=>{if(!past[at+d])return;at+=d;e.p=JSON.parse(past[at]);this.over();frissit()};
  for(const k of Object.keys(CSUSZ)){const el=$('#s-'+k);if(!el)continue;const fn=KULON[k]?v=>KULON[k].set(e.p,v):v=>{e.p[k]=v};
    el.oninput=()=>{const was=heavy();fn(+el.value);if(e.p.feher<e.p.fekete+.02){if(k==='feher')e.p.fekete=Math.max(0,e.p.feher-.02);else e.p.feher=Math.min(1,e.p.fekete+.02)}drag=true;show();soon();if(heavy()!==was||!elo)later()};el.onchange=()=>{drag=false;changed()}}
  const flip=(id,k)=>{const el=$(id);if(el)el.onchange=q=>{e.p[k]=q.target.type==='checkbox'?(q.target.checked?1:0):+q.target.value;changed()}};flip('#s-egysz','sima');flip('#e-hatter','hatter');flip('#e-halo','halo');flip('#e-haloe','haloe');flip('#e-halocs','halocs');{const el=$('#e-kerek');if(el)el.onchange=()=>{e.p.kerek=el.checked?1:0;if(!e.p.kerek)e.p.csmeret=Math.min(1,e.p.csmeret);changed()}}flip('#e-udvar','udvar');{const el=$('#e-kulon');el.onchange=()=>{e.p.kulon=el.checked?1:0;if(!e.p.kulon)e.p.kerek=0;changed()}}flip('#e-pal','paletta');
  const H=$('#hist');let grab=null;const move=q=>{const r=H.getBoundingClientRect(),v=Math.min(1,Math.max(0,(q.clientX-r.left)/r.width)),p=e.p;
    if(grab==='fekete')p.fekete=Math.min(.6,v,p.feher-.02);else if(grab==='feher')p.feher=Math.max(.3,v,p.fekete+.02);else{const f=Math.min(.98,Math.max(.02,(v-p.fekete)/(p.feher-p.fekete)));p.kozep=Math.min(3,Math.max(.3,Math.log(f)/Math.log(.5)))}show();soon()};
  H.onpointerdown=q=>{const r=H.getBoundingClientRect(),v=(q.clientX-r.left)/r.width;grab=Object.entries(marks()).sort((a,b)=>Math.abs(a[1]-v)-Math.abs(b[1]-v))[0][0];drag=true;H.setPointerCapture(q.pointerId);move(q)};H.onpointermove=q=>{if(grab)move(q)};H.onpointerup=H.onpointercancel=()=>{if(grab){grab=null;drag=false;changed()}};

  /* ---- fehérpipetta: a kijelölt folt a háttér fölötti lineáris fényében legyen egyforma a három szín ---- */
  let pick=false;const pip=on=>{pick=on;$('[data-pip]').setAttribute('aria-pressed',on);view.classList.toggle('pick',on)};
  $('[data-pip]').onclick=()=>{indul();pip(!pick);if(pick)say('Kattints egy fehérnek szánt csillagra vagy a galaxis világos részére.')};
  $('[data-seml]').onclick=()=>{e.p.hofok=e.p.arny=0;changed()};
  const drop=q=>{if(!pick||!e.data)return;q.stopPropagation();q.preventDefault();const r=c.getBoundingClientRect(),X=Math.round((q.clientX-r.left)/r.width*c.width),Y=Math.round((q.clientY-r.top)/r.height*c.height),n=Math.max(2,Math.round(c.width/300)),s=[0,0,0],cl=[0,0,0],bk=.2-.04*(e.sima||0);let m=0,cm=0;
    for(let y=Y-n;y<=Y+n;y++)for(let x=X-n;x<=X+n;x++){if(x<0||y<0||x>=c.width||y>=c.height)continue;const i=(y*c.width+x)*3,v=[0,1,2].map(k=>(e.data[i+k]-1)/65534);if(v[1]<=0||Math.max(...v)>.96)continue;v.forEach((z,k)=>s[k]+=z/(1-z)-bk/(1-bk));m++;if(e.cs&&e.cs[i+1]){for(let k=0;k<3;k++){const q=e.cs[i+k]/65535;cl[k]+=q/(CSKOD-(CSKOD-1)*q)}cm++}}
    /* külön nyújtott csillagnál a csillag saját fénye számít, nem a mögötte lévő ködé */
    if(cm>m*.15&&Math.min(...cl)/cm*e.cf>.05){for(let k=0;k<3;k++)s[k]=cl[k];m=cm/e.cf}
    pip(false);if(!m||s.some(z=>z/m<.03)){say('Ez a folt túl halvány vagy kiégett. Válassz világosabb, de nem fehérre égett részt.');return}
    const L=s.map(Math.log2),lim=v=>Math.round(Math.min(1,Math.max(-1,v))*100)/100;e.p.hofok=lim((L[2]-L[0])/1.6);e.p.arny=lim((L[1]-(L[0]+L[2])/2)/.75);changed();say('A fehérpont beállítva.')};
  view.addEventListener('pointerdown',drop,true);

  /* ---- felső sáv ---- */
  const uncrop=cropper(this,x,e,changed);
  $('#eundo').onclick=()=>step(-1);$('#eredo').onclick=()=>step(1);
  const keys=q=>{if(this.most==='kidolgozas'&&(q.ctrlKey||q.metaKey)&&q.key.toLowerCase()==='z'&&q.target.type!=='text'){q.preventDefault();step(q.shiftKey?1:-1)}};addEventListener('keydown',keys);
  const leave=q=>{if(e.valtozott())q.preventDefault()};addEventListener('beforeunload',leave);const size=()=>{this.refit();bars()};addEventListener('resize',size);
  $('#eold').onclick=async()=>{indul();const on=!cmp();$('#eold').setAttribute('aria-pressed',on);if(on&&!before){busy('Kiinduló kép…');try{const r=await fetch(`api/projekt/${e.slug}/szerkeszto`),d=new Uint16Array(await r.arrayBuffer());if(!alive())return;before=g.createImageData(+r.headers.get('X-Szelesseg'),+r.headers.get('X-Magassag'));before.data.fill(255);render(d,BASE,before.data)}catch{say('A kiinduló kép nem töltődött be')}busy('')}paint()};
  const elozo=()=>indul();for(const k of['#ed','#lsor'])for(const n of['pointerenter','focusin'])$(k).addEventListener(n,elozo);
  this.shut=()=>{uncrop();for(const q of[timer,lazy,ltimer])clearTimeout(q);ctl?.abort();removeEventListener('keydown',keys);removeEventListener('beforeunload',leave);removeEventListener('resize',size);view.removeEventListener('pointerdown',drop,true);view.classList.remove('pick');if(lapkep)URL.revokeObjectURL(lapkep);$('.vw .nw')?.remove();document.body.classList.remove('szerk');this.ed=null;this.cut=null;this.shut=null};
  e.ment=async()=>{const b=$('#esave');b.disabled=true;busy('Mentés teljes méretben, nagy képnél pár perc is lehet…');const s=state();e.mentes=true;try{await api(`api/projekt/${e.slug}/szerkeszto`,'PUT',JSON.parse(s));saved=s;x.szerk=JSON.parse(s);if(this.x)this.x.szerk=x.szerk;await load();say('Mentve. Új képek után is ezzel a beállítással készül a kép.')}catch(q){say(q.message)}e.mentes=false;if(alive()){busy('');show();this.draw()}};
  $('#esave').onclick=e.ment;
  cards();styles();let kezd='st';try{kezd=sessionStorage.getItem('lepes')||'st'}catch{}show();this.draw();lep(LEPES.some(l=>l[0]===kezd)?kezd:'st');this.refit();
  if(HEAVY.every(k=>e.p[k]===BASE[k]))get().then(()=>{/* a stílusokhoz kellő előkészítés a háttérben, hogy a választás után ne kelljen várni */const s=items.find(q=>q.sablon&&q.sablon===fajta)?.beallitas;if(alive()&&(s||!x.ketsavos))fetch(`api/projekt/${e.slug}/szerkeszto?csak_elokeszit=true&hatter=${s?s.hatter:1}&kulon=${s?s.kulon:0}&udvar=${s?s.udvar:1}`).catch(()=>{})});else lazy=setTimeout(indul,2500)};
