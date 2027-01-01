/* Keverő: soronként egy réteg, egy csúszka. A képpontokat a szerkeszto.js render() számolja, ugyanazokkal a képletekkel, mint a kevero.py. */
const KEVSZIN=[['Természetes hidrogén',0xff2450],['Hidrogénvörös',0xff2a38],['Arany',0xffa51f],['Kékeszöld',0x18d6d0],['Kék',0x2f8dff],['Fehér',0xffffff]];
const KEVALAP={ha:0xff2450,o3:0x18d6d0};
const SZEM=on=>`<svg width="17" height="17" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true"><path d="M2 12s4-7 10-7 10 7 10 7-4 7-10 7S2 12 2 12Z"/><circle cx="12" cy="12" r="3"/>${on?'':'<path d="M3 3l18 18"/>'}</svg>`;
/* a csillagok külön rétegének kezdőértékei, ha a keverő kapcsolja be */
const KULONKEZD={kulon:1,csero:.7,cstelit:1.6,cslagy:.2};
window.keveroUI=(e,x,ki)=>{
  const box=$('#kevero'),K=LEPES.find(l=>l[0]==='ke')[3],hex=n=>'#'+(n|0).toString(16).padStart(6,'0');
  let lista=null,nyit=null,hozza=false,volt={},fut=null,sig='',url=`api/projekt/${e.slug}`;
  const nev=r=>r.forras==='projekt'?{ha:'Hidrogén (Hα)',o3:'Oxigén (OIII)',kep:'Másik kép, csillagok nélkül',csillag:'Másik kép csillagai'}[r.fajta]:r.nev;
  const honnan=r=>r.forras==='savok'?r.hely==='ha'?'A szűrő piros sávjából':'A szűrő kékeszöld sávjából':r.forras==='szuro'?r.hely==='l'?'Ez adja a részleteket':'Külön szűrővel készült képek':r.forras==='fajl'?'Képfájl':null;
  const sorok=()=>{const R=e.p.kulon?[{id:'obj',k:'kobj',n:'Objektum',al:'A képed, csillagok nélkül'},{id:'cs',k:'kcs',n:'Csillagok',al:'Külön rétegen'}]:[];
    for(const r of lista?.retegek||[])R.push({id:r.hely,k:'k_'+r.hely,n:nev(r),al:honnan(r),r,szin:r.hely!=='l'&&!['kep','csillag'].includes(r.fajta)?'s_'+r.hely:null,sajat:'123'.includes(r.hely)});return R};
  /* ---- kész keverések: csak az, amihez megvan a réteg ---- */
  const hely=f=>(lista?.retegek||[]).find(r=>r.hely===f||r.fajta===f)?.hely;
  const keszek=()=>{const h=hely('ha'),o=hely('o3'),s=hely('s2'),l=hely('l'),A=[['Ahogy volt',{}]],C=(q,v,c)=>({['k_'+q]:v,['s_'+q]:c});
    if(h)A.push(['Erősebb hidrogén',{kobj:.9,...C(h,.45,0xff2450)}]);
    if(h&&o)A.push(['Hubble-szerű',{kobj:0,kcs:.9,...C(h,.95,s?0xe0a92a:0xffa51f),...C(o,1.05,0x2f8dff),...(s?C(s,.8,0xff3a1e):{})}],['Hα + OIII',{kobj:0,kcs:.9,...C(h,.95,0xff2a38),...C(o,.9,0x18d6d0)}]);
    if(l)A.push(['L a részletekhez',{k_l:.8}]);
    return[...A,['Halkabb csillagok',{kcs:.55}],['Csillagok nélkül',{kcs:0}],['Csak a csillagok',{kobj:0,kcs:1.1}]]};
  const egyezik=b=>K.every(k=>k[0]==='s'&&!(e.p['k'+k.slice(1)]>0)||Math.abs(e.p[k]-(b[k]??BASE[k]))<1e-6);
  const kell=b=>['kobj','kcs','kr','kg','kb','k_l'].some(k=>k in b&&b[k]!==BASE[k]);
  const kulon=()=>{if(!e.p.kulon)Object.assign(e.p,KULONKEZD)};
  /* ---- a rétegek betöltése; amelyik még nem készült el, azt a program most számolja ki ---- */
  const tolt=async mind=>{
    if(fut){fut.mind||=mind;return}const[W,H]=ki.meret();if(!e.data||!ki.alive())return;const en=fut={mind};
    try{if(!lista){lista=await api(url+'/retegek');ui()}
      for(let ujra=true;ujra&&ki.alive()&&fut===en;){ujra=false;for(const r of lista.retegek){const s=r.hely;if(e.maps[s]||r.hiba||!(en.mind||e.p['k_'+s]>0))continue;
        const q=await fetch(`${url}/reteg/${s}?w=${W}&h=${H}`);if(!ki.alive()||fut!==en)return;
        if(!q.ok){r.hiba=(await q.json().catch(()=>({}))).detail||'A program hibát jelzett';ui();continue}
        const d=new Uint8Array(await q.arrayBuffer()),ch=+q.headers.get('X-Csatorna'),w=W>>1,h=H>>1,f=new Uint8Array(w*h*ch);if(!ki.alive()||fut!==en)return;
        for(let y=0,j=0;y<h;y++)for(let X=0,i=y*2*W*ch;X<w;X++,i+=2*ch)for(let n=0;n<ch;n++)f[j++]=d[i+n];
        e.maps[s]={ch,d,f};ui();if(e.p['k_'+s]>0||e.solo===s)ki.soon();ujra=true}}
    }catch(q){if(ki.alive())say(q.message)}finally{if(fut===en)fut=null}};
  /* ---- kis képek a sorokhoz: a legfényesebb rész környéke, ahogy az a réteg egymagában látszik ---- */
  let kozep=null;const hol=(w,h)=>{if(kozep?.d===e.half)return kozep;const R=24,nx=w/R|0,ny=h/R|0,f=new Float32Array(nx*ny);for(let y=0;y<ny;y++)for(let X=0;X<nx;X++){const v=[];for(let i=2;i<R;i+=5)for(let j=2;j<R;j+=5)v.push(e.half[((y*R+i)*w+X*R+j)*3+1]);f[y*nx+X]=v.sort((a,b)=>a-b)[v.length>>1]}
    const top=[...f].sort((a,b)=>b-a)[Math.max(3,nx*ny*.02|0)];let X=0,Y=0,n=0,q=0;f.forEach((v,i)=>{if(v>=top){const a=i%nx,b=i/nx|0;X+=a;Y+=b;q+=a*a+b*b;n++}});const m=Math.min(w,h),a=Math.min(.6*m,Math.max(.16*m,5*R*Math.sqrt(Math.max(0,q/n-(X/n)**2-(Y/n)**2))));return kozep={d:e.half,a,x:Math.min(w-a,Math.max(0,(X/n+.5)*R-a/2)),y:Math.min(h-a,Math.max(0,(Y/n+.5)*R-a/2))}};
  const kepek=()=>{if(!e.half||!ki.alive()||box.closest('section').hidden)return;const[W,H]=ki.meret(),w=W>>1,h=H>>1,N=72,z=hol(w,h),a=z.a/N,x0=z.x,y0=z.y,at=new Uint32Array(N*N);
    for(let y=0;y<N;y++)for(let X=0;X<N;X++)at[y*N+X]=(y0+y*a|0)*w+(x0+X*a|0);
    const mini=(s,ch,T)=>{const o=new T(N*N*ch);for(let i=0;i<at.length;i++)for(let n=0;n<ch;n++)o[i*ch+n]=s[at[i]*ch+n];return o};
    const d=mini(e.half,3,Uint16Array),cs=e.csh&&mini(e.csh,3,Uint16Array);
    for(const c of $$('canvas[data-kk]',box)){const id=c.dataset.kk,m=e.maps[id];if(!'obj cs'.includes(id)&&!m)continue;const g=c.getContext('2d'),im=g.createImageData(N,N);im.data.fill(255);render(d,csakez(e.p,id),im.data,cs,e.cf,m&&{[id]:{ch:m.ch,d:mini(m.d===m.f?m.d:m.f,m.ch,Uint8Array)}});g.putImageData(im,0,0);c.classList.remove('wait')}};
  /* ---- a panel ---- */
  const arny=n=>{const[r,g,b]=[n>>16&255,n>>8&255,n&255],M=Math.max(r,g,b),d=M-Math.min(r,g,b);return d?Math.round(60*(M===r?((g-b)/d+6)%6:M===g?(b-r)/d+2:(r-g)/d+4)):0};
  const szinek=s=>{const r=s.r,v=e.p[s.szin];return`<div class="ksz"><div class="kszc">${KEVSZIN.map(([n,c])=>`<button data-sc="${c}" aria-pressed="${v===c}"><i style="background:${hex(c)}"></i>${n}</button>`).join('')}</div><label class="sm mut">Más szín<input class="hue" type="range" min="0" max="359" value="${arny(v)}" data-hue></label>${r.forras==='projekt'?`<label class="sm mut">A galaxis rendes fénye ebben a rétegben<select data-levon><option value="">A program dönt</option><option value="1"${r.levon===true?' selected':''}>Levonja</option><option value="0"${r.levon===false?' selected':''}>Benne hagyja</option></select></label>`:''}</div>`};
  const sor=s=>{const v=e.p[s.k],rossz=s.r?.hiba,keszul=s.r&&!rossz&&!e.maps[s.id];
    return`<div class="kr${v>0?'':' off'}" data-sor="${s.id}"><button class="kic" data-szem aria-pressed="${v>0}" aria-label="${v>0?'Elrejtés':'Megjelenítés'}" title="${v>0?'Elrejtés':'Megjelenítés'}">${SZEM(v>0)}</button><button class="kkb" data-solo aria-pressed="${e.solo===s.id}" title="Csak ezt a réteget mutatja" aria-label="Csak ez a réteg"><canvas width="72" height="72" data-kk="${s.id}"${keszul?' class="wait"':''}></canvas></button>
      <div><div class="knev"><b${s.r?.forras==='fajl'?' translate="no"':''} id="kn-${s.id}">${esc(s.n)}</b><output class="num"></output></div><input type="range" min="0" max="150" aria-labelledby="kn-${s.id}"><div class="sm mut">${rossz?`<span class="figy">${esc(rossz)}</span>`:keszul&&fut?'Készül…':s.al?s.al:`<span translate="no">${esc(s.r.nev)}</span>`}</div></div>
      <div class="kj">${s.szin?`<button class="kszin" data-szin aria-expanded="${nyit===s.id}" title="Szín" aria-label="Szín"></button>`:''}${s.sajat?'<button class="kic" data-ki2 title="Réteg kivétele" aria-label="Réteg kivétele">×</button>':''}</div>${nyit===s.id&&s.szin?szinek(s):''}</div>`};
  const uj=()=>{const P=lista?.projektek||[],ops=L=>L.map(p=>`<option value="${esc(p.slug)}" translate="no">${esc([p.nev,p.szuro&&Nyelv.tr(p.szuro)].filter(Boolean).join(' · '))}</option>`).join(''),a=P.filter(p=>p.azonos),b=P.filter(p=>!p.azonos);
    return`<div class="kadd">${P.length?`<label for="kproj">Másik projektből</label><select id="kproj">${a.length?`<optgroup label="Ugyanaz az égitest">${ops(a)}</optgroup>`:''}${b.length?`<optgroup label="Más projektek">${ops(b)}</optgroup>`:''}</select><div class="pre" id="kfajta"></div><p class="sm mut">A csillagok alapján illeszti a képedre, elforgatva és más távcsőből is jó. A hidrogénrétegből levonja a galaxis rendes fényét, így csak a csillagbölcsők lesznek vörösek.</p>`:'<p class="sm mut">Ha ugyanerről az égitestről másik projekted is lesz, például LP szűrővel, annak a rétegei itt jelennek meg.</p>'}<button class="btn" id="kfajl">Képfájl…</button><p class="sm mut">TIFF, FITS, PNG vagy JPG, például egy máshol kidolgozott, csillagtalan kép.</p><input type="file" id="kfajlb" hidden accept=".tif,.tiff,.fit,.fits,.fts,.png,.jpg,.jpeg"></div>`};
  const fajtak=()=>{const d=$('#kfajta');if(!d)return;const p=lista.projektek.find(q=>q.slug===$('#kproj').value);d.innerHTML=[...(p?.ketsavos?[['ha','Hidrogén'],['o3','Oxigén']]:[]),['kep','A képe'],['csillag','A csillagai']].map(([k,n])=>`<button data-f="${k}">${n}</button>`).join('');$$('[data-f]',d).forEach(b=>b.onclick=()=>felvesz(b.dataset.f,()=>api(url+'/retegek','POST',{projekt:p.slug,fajta:b.dataset.f})))};
  const felvesz=async(fajta,kér)=>{ki.busy('Illesztem a csillagok alapján…');try{const r=await kér();if(!ki.alive())return;const s=r.hely;lista=r;delete e.maps[s];hozza=false;e.p['k_'+s]=fajta==='ha'||fajta==='o3'?.45:fajta==='csillag'?1:.5;e.p['s_'+s]=KEVALAP[fajta]??0xffffff;ui();tolt(true);ki.changed();say('A réteg bekerült a keverőbe.')}catch(q){say(q.message)}finally{ki.busy('')}};
  const van=()=>(lista?.retegek||[]).some(r=>r.hely==='ha'||r.fajta==='ha');
  function ui(){if(!ki.alive())return;
    box.innerHTML=`<div class="pre" id="kpre">${keszek().map(([n],i)=>`<button data-pre="${i}">${n}</button>`).join('')}</div>${e.p.kulon?'':`<div class="kegy"><p class="sm mut">A csillagok most egy képen vannak az objektummal. Külön rétegen a fényük és az objektumé is állítható.</p><button class="btn" id="kkulon">Csillagok külön rétegre</button></div>`}<div>${sorok().map(sor).join('')}</div>
      ${lista&&!hozza&&!van()&&!x.ketsavos?'<p class="sm mut khint">Ehhez a képhez nincs külön hidrogénfelvétel. Ha fotózol egyet kétsávos (LP) szűrővel ugyanerről az égitestről, itt hozzáadhatod, és a csillagbölcsők vörösen kiemelhetők.</p>':''}
      ${hozza?uj():''}<button class="kplusz" id="kplusz">${hozza?'Mégsem':'+ Réteg hozzáadása'}</button>
      <details class="grp"${e.p.kmod?' open':''}><summary>Hogyan adódjanak össze a rétegek?</summary>${[['Fényként','Ajánlott. Két fényes réteg sem ég ki.'],['Egyszerű összeadás','Erősebb, de a fényes részek kiéghetnek.'],['A világosabb marad','Hidrogénnél éles határokat hagyhat.']].map(([n,t],i)=>`<label class="kmod"><input type="radio" name="kmod" value="${i}"${e.p.kmod===i?' checked':''}><span>${n}<span class="sm mut">${t}</span></span></label>`).join('')}</details>`;
    $$('[data-pre]',box).forEach(b=>b.onclick=()=>{const q=keszek()[b.dataset.pre][1];Object.assign(e.p,Object.fromEntries(K.map(k=>[k,BASE[k]])),q);if(kell(q))kulon();e.solo=null;tolt();ki.changed()});
    const kk=$('#kkulon');if(kk)kk.onclick=()=>{kulon();ki.changed()};
    for(const s of sorok()){const d=box.querySelector(`[data-sor="${s.id}"]`),i=d.querySelector('input[type=range]'),q=z=>d.querySelector(z);
      i.oninput=()=>{e.p[s.k]=+i.value/100;ki.huz(true);tolt()};i.onchange=()=>{ki.huz(false);ki.changed()};
      q('[data-szem]').onclick=()=>{if(e.p[s.k]>0){volt[s.id]=e.p[s.k];e.p[s.k]=0}else e.p[s.k]=volt[s.id]||(s.r?.5:1);tolt();ki.changed()};
      q('[data-solo]').onclick=()=>{e.solo=e.solo===s.id?null:s.id;if(s.r)tolt(true);show();ki.soon()};
      if(s.szin)q('[data-szin]').onclick=()=>{nyit=nyit===s.id?null:s.id;ui()};
      if(s.sajat)q('[data-ki2]').onclick=async()=>{try{lista=await api(`${url}/retegek/${s.id}`,'DELETE');delete e.maps[s.id];if(e.solo===s.id)e.solo=null;e.p['k_'+s.id]=0;e.p['s_'+s.id]=BASE['s_'+s.id];ui();ki.changed()}catch(z){say(z.message)}};
      if(nyit===s.id&&s.szin){$$('[data-sc]',d).forEach(b=>b.onclick=()=>{e.p[s.szin]=+b.dataset.sc;ki.changed();ui()});const u=q('[data-hue]');u.oninput=()=>{const h=+u.value/60,X=1-Math.abs(h%2-1),c=[[1,X,0],[X,1,0],[0,1,X],[0,X,1],[X,0,1],[1,0,X]][Math.floor(h)%6];e.p[s.szin]=c.reduce((n,v)=>n*256+Math.round((.12+.88*v)*255),0);ki.huz(true)};u.onchange=()=>{ki.huz(false);ki.changed()};
        const l=q('[data-levon]');if(l)l.onchange=async()=>{try{lista=await api(`${url}/retegek/${s.id}`,'PATCH',{levon:l.value===''?null:l.value==='1'});delete e.maps[s.id];ui();tolt(true)}catch(z){say(z.message)}}}}
    $('#kplusz').onclick=()=>{hozza=!hozza;ui()};$$('[name=kmod]',box).forEach(i=>i.onchange=()=>{e.p.kmod=+i.value;ki.changed()});
    if(hozza){const p=$('#kproj');if(p){p.onchange=fajtak;fajtak()}const b=$('#kfajlb');$('#kfajl').onclick=()=>b.click();b.onchange=()=>{const f=b.files[0];if(f)felvesz('fajl',async()=>{const r=await fetch(`${url}/retegek/fajl?nev=${encodeURIComponent(f.name)}`,{method:'POST',headers:{'X-FF':'1'},body:f}),j=await r.json().catch(()=>({}));if(!r.ok)throw new Error(typeof j.detail==='string'?j.detail:'A program hibát jelzett');return j})}}
    sig=jelkep();show();kepek()}
  const jelkep=()=>[e.p.kulon,(lista?.retegek||[]).map(r=>r.hely+(r.hiba?1:0))].join();
  const show=()=>{if(sig&&sig!==jelkep())return ui();
    for(const s of sorok()){const d=box.querySelector(`[data-sor="${s.id}"]`);if(!d)continue;const v=e.p[s.k],i=d.querySelector('input[type=range]'),b=d.querySelector('[data-szem]'),on=v>0;if(+i.value!==Math.round(v*100))i.value=Math.round(v*100);d.querySelector('output').textContent=pc(v);d.classList.toggle('off',!on);if(b.getAttribute('aria-pressed')!==String(on)){b.setAttribute('aria-pressed',on);b.innerHTML=SZEM(on);b.title=on?'Elrejtés':'Megjelenítés';b.setAttribute('aria-label',b.title)}
      d.querySelector('[data-solo]').setAttribute('aria-pressed',e.solo===s.id);const c=d.querySelector('[data-szin]');if(c)c.style.background=hex(e.p[s.szin])}
    $$('[data-pre]',box).forEach(b=>b.setAttribute('aria-pressed',egyezik(keszek()[b.dataset.pre]?.[1]||{})))};
  const nevek=()=>keszek().find(([,b])=>egyezik(b))?.[0]||'egyéni';
  return{show,kepek,tolt,nev:nevek,nyit:()=>{if(!sig)ui();tolt(true);kepek()},zar:()=>{if(e.solo){e.solo=null;show();ki.soon()}},ujra:()=>{e.maps={};lista=null;fut=null;sig='';if(!box.closest('section').hidden)ui()}}};
