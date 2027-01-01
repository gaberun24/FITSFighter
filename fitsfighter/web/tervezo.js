/* Esti tervező: mit érdemes az adott éjjel fotózni. A számítások az egbolt.js-ben vannak. */
(()=>{
const p2=n=>String(n).padStart(2,'0'),hm=m=>p2(Math.floor(m/60)%24)+':'+p2(Math.round(m)%60),h1=v=>hu(v,v<1?1:1);
const tonight=()=>{const d=new Date();if(d.getHours()<12)d.setDate(d.getDate()-1);d.setHours(0,0,0,0);return d};
const plus=(d,n)=>new Date(d.getFullYear(),d.getMonth(),d.getDate()+n);
const phase=(N,day,lat,lon)=>{const a=N[54].hold.arany,b=Egbolt.moon(plus(day,2)).arany,up=b>a,pc=Math.round(a*100);
  return`${a<.03?'újhold':a>.97?'telihold':`${up?'növő':'fogyó'} ${a<.4?'holdsarló':a<.6?'félhold':'Hold'}`}, ${pc}%`};
/* egy éjszaka teljes terve */
const compute=(D,day,extra)=>{const{lat,lon}=D.hely,hz=Egbolt.horizon(D.hely.horizont),N=Egbolt.night(day,lat,lon),mine=D.projektek.filter(p=>p.allapot!=='csak_stack'&&p.ra!=null);
  const own=mine.map(p=>{const miss=Math.max(0,p.cel-p.jo_mp/3600);return{p,nev:p.nev,alias:p.alias,szuro:p.szuro,ra:p.ra,dec:p.dec,miss,van:p.jo_mp/3600,fontos:miss?1:.1,norma:Egbolt.norm(p,lat,hz),...Egbolt.track(p,N,lat,lon,p.szuro==='LP',hz)}}),rank=t=>t.fontos*Math.log(1+t.orak*t.norma/(1+t.van));own.sort((a,b)=>rank(b)-rank(a));
  const fresh=(extra||[]).filter(o=>!mine.some(p=>Egbolt.sep(p,o)<.6)).map(o=>({...o,...Egbolt.track(o,N,lat,lon,o.szuro==='LP',hz)})).map(o=>({...o,jo:o.orak*Math.min(1,Math.max(.35,o.meret/10))*(o.meret>75?.6:1)})).sort((a,b)=>b.jo-a.jo);
  const good=own.filter(t=>t.orak>.3);return{N,hz,own,fresh,good,terv:Egbolt.plan(good,N),dark:N.filter(q=>q.sotet>0),hold:Egbolt.cross(N,q=>q.holdMag),fazis:phase(N,day,lat,lon)}};
const moonText=(R)=>{const k=R.hold,up=R.dark.some(q=>q.holdMag>0);return`${R.fazis}${!up?', sötétben végig a látóhatár alatt':''}${k.kel!=null?`, ${hm(k.kel)}-kor kel`:''}${k.nyugszik!=null?`, ${hm(k.nyugszik)}-kor nyugszik`:''}`};
/* az áttekintő oldal egysoros ajánlása */
let memo={};
window.tonightLine=D=>{if(!D.hely.nev)return'';const day=tonight(),key=+day+JSON.stringify(D.hely)+JSON.stringify(D.projektek.map(p=>[p.slug,p.jo_mp,p.cel,p.allapot==='csak_stack']));if(memo.key===key)return memo.t;const R=compute(D,day);
  const t=R.terv.length?R.terv.slice(0,3).map(b=>`<b>${esc(R.good[b.j].nev)}</b> ${hm(b.a)}–${hm(b.b)}`).join(', utána ')+'.':'egyik projekted sem látszik jól sötétben.';memo={key,t:`Ma este: ${t} <a href="#/tervezo">Esti tervező</a>`};return memo.t};

const W=600,H=60;
const chart=(R,t,lo,hi)=>{const X=m=>(m-lo)/(hi-lo)*W,Y=a=>H-Math.max(0,a)/90*H,N=R.N;let s='';
  N.forEach((q,i)=>{if(q.m<lo||q.m>=hi)return;const x=X(q.m),w=X(q.m+Egbolt.STEP)-x+.3;if(q.sotet<1)s+=`<rect x="${x}" y="0" width="${w}" height="${H}" fill="#fff" opacity="${(.07*(1-q.sotet)).toFixed(3)}"/>`;const p=t.P[i];if(p.w>.02)s+=`<rect x="${x}" y="${Y(p.a)}" width="${w}" height="${H-Y(p.a)}" fill="#2ba896" opacity="${(.1+.75*p.w).toFixed(2)}"/>`});
  if(R.hz){let d='';N.forEach((q,i)=>{if(q.m<lo||q.m>hi)return;const h=t.P[i].h;d+=(d?'L':'M')+X(q.m).toFixed(1)+' '+(h===null?H+2:Y(h)).toFixed(1)});if(d)s+=`<path d="${d}L${X(hi)} ${H+2}L${X(lo)} ${H+2}Z" fill="#8d7a55" opacity=".5"/>`}
  const path=f=>{let d='',on=false;N.forEach((q,i)=>{if(q.m<lo||q.m>hi)return;const a=f(q,i);if(a<=0){on=false;return}d+=(on?'L':'M')+X(q.m).toFixed(1)+' '+Y(a).toFixed(1);on=true});return d};
  return`<svg viewBox="0 0 ${W} ${H}" preserveAspectRatio="none" aria-hidden="true"><path d="M0 ${Y(30)}H${W}" stroke="#ffffff30" vector-effect="non-scaling-stroke"/>${s}<path d="${path(q=>q.holdMag)}" fill="none" stroke="#d6c58a" stroke-width="1.500" stroke-dasharray="4 4" vector-effect="non-scaling-stroke"/><path d="${path((q,i)=>t.P[i].a)}" fill="none" stroke="#5fd3c2" stroke-width="2" vector-effect="non-scaling-stroke"/><path class="cur" d="" stroke="#fff" vector-effect="non-scaling-stroke"/></svg>`};
const note=(t,R)=>{if(t.orak<=.3){const min=R.hz?Egbolt.LOW:Egbolt.MIN,dark=t.P.filter((p,i)=>p.a>=min&&R.N[i].sotet>0),up=dark.some(p=>!p.tak);return up?(t.holdArt>.5?'A holdfény miatt ma alig ér valamit.':'Csak rövid ideig látszik jól.'):dark.length?'Amíg sötét van, végig takarásban marad.':R.hz?'Sötétben nem emelkedik 15° fölé.':'Sötétben nem emelkedik 30° fölé.'}
  const L=[`Legjobb ${hm(t.ablak[0])} és ${hm(t.ablak[1])} között, ${Math.round(t.mag)}° magasan`];L.push(t.holdArt>.5?`a Hold erősen zavar, ${Math.round(t.rho)}°-ra van`:t.holdArt>.2?`a Hold kicsit zavar, ${Math.round(t.rho)}°-ra van`:'a Hold nem zavar');return L.join(', ')+'.'};
/* mikor bukkan elő a fák, házak mögül, és mikor tűnik el mögöttük, amíg sötét van */
const cover=(t,R)=>{if(!R.hz||t.orak<=.3)return'';const n=t.P.length,ok=i=>t.P[i].w>0,b=i=>i>=0&&i<n&&t.P[i].tak&&t.P[i].a>=Egbolt.LOW&&R.N[i].sotet>0,a=t.P.findIndex((p,i)=>ok(i)&&b(i-1)),z=t.P.findIndex((p,i)=>b(i)&&i>0&&ok(i-1));
  return(a>=0?` <span>${hm(R.N[a].m)} előtt takarásban van.</span>`:'')+(z>=0?` <span>${hm(R.N[z].m)} után takarásban van.</span>`:'')};
const item=(t,R,lo,hi,i,side)=>`<div class="tv"><div class="rt"><span>${t.p?`<a href="#/p/${t.p.slug}"><b>${esc(t.nev)}</b></a>`:`<b>${esc(t.nev)}</b>`} <span class="mut sm">${esc([t.alias,t.szuro&&t.szuro+' szűrő'].filter(Boolean).join(', '))}</span></span><span class="sm num">${side}</span></div>
<div class="tc" data-t="${i}" tabindex="0" role="img" aria-label="${esc(t.nev)} magassága az éjszaka folyamán. ${esc(note(t,R))}">${chart(R,t,lo,hi)}</div><p class="sm mut num tip" aria-live="polite"><span>${note(t,R)}</span>${cover(t,R)}</p></div>`;

window.tervezo={
  day:null,kind:'mind',
  open(){this.day=this.day&&+this.day>=+tonight()?this.day:tonight();this.sig='';
    $('#app').innerHTML=`<div class="lead"><h1>Esti tervező</h1><div class="tools" style="margin:0;align-items:center"><button class="btn ic" id="t0" aria-label="Előző éjszaka">‹</button><b id="td"></b><button class="btn ic" id="t2" aria-label="Következő éjszaka">›</button><button class="btn" id="t1">Ma este</button></div><p class="mut num" id="ti"></p><p class="sm mut" id="th"></p></div>
<section class="b"><h2>Javasolt menetrend</h2><div id="tm"></div></section>
<div class="cols"><section class="b"><h2>Projektjeid</h2><div id="tp"></div></section><section class="b"><div class="lh"><h2>Új célpontok</h2><select id="tk" aria-label="Fajta"><option value="mind">Minden fajta</option><option value="galaxis">Galaxisok</option><option value="köd">Ködök</option><option value="halmaz">Csillaghalmazok</option></select></div><div id="tn"></div></section></div>
<p class="sm mut" style="margin-top:18px"><span class="lg"><i style="background:#5fd3c2"></i>célpont magassága</span> <span class="lg"><i class="dh"></i>Hold magassága</span> <span class="lg" id="tl2" hidden><i class="fa"></i>fák, házak</span> A vékony vonal 30°. Minél élénkebb a zöld, annál többet ér az az idő. Az „értékes óra” azt mutatja, mennyi zenitközeli, holdmentes órával ér fel az éjszaka. A felhőket a tervező nem ismeri.</p>`;
    const go=n=>{this.day=n?plus(this.day,n):tonight();this.draw()};$('#t0').onclick=()=>go(-1);$('#t2').onclick=()=>go(1);$('#t1').onclick=()=>go(0);$('#tk').value=this.kind;$('#tk').onchange=q=>{this.kind=q.target.value;this.draw()};
    if(!this.list)api('api/celpontok').then(r=>{this.list=r;this.draw()}).catch(q=>say(q.message));this.draw()},
  draw(){const D=state();if(!D||!$('#tm'))return;const sig=JSON.stringify([+this.day,this.kind,!!this.list,D.hely,D.projektek.map(p=>[p.slug,p.jo_mp,p.cel,p.allapot==='csak_stack'])]);if(sig===this.sig)return;this.sig=sig;
    const R=compute(D,this.day,this.list),next=plus(this.day,1);
    $('#td').textContent=`${this.day.toLocaleDateString(LOC,innerWidth<560?{year:'numeric',month:'short',day:'numeric',weekday:'short'}:{year:'numeric',month:'long',day:'numeric',weekday:'long'})} éjjel`;$('#t1').disabled=+this.day===+tonight();
    $('#tl2').hidden=!R.hz;$('#th').innerHTML=!D.hely.nev?'<span>Nincs megadva észlelési hely, ezért közép-európai éggel számolok.</span> <button class="lk" id="thb">Hely megadása</button>':R.hz?`<span translate="no">${esc(D.hely.nev||'')}</span> · <span>A saját horizontoddal számolok: 15° fölött minden szóba jön, ami nincs takarásban.</span>`:'<span>Nincs megadva horizont, ezért 30° alatt semmit nem ajánlok.</span> <button class="lk" id="thb">Horizont betöltése</button>';
    const tb=$('#thb');if(tb)tb.onclick=()=>beallitasok.nyit('hely');
    if(!R.dark.length){$('#ti').textContent='Ezen az éjszakán nem lesz elég sötét.';for(const i of['#tm','#tp','#tn'])$(i).innerHTML='';return}
    const a=R.dark[0].m,b=R.dark[R.dark.length-1].m+Egbolt.STEP,lo=a-30,hi=b+30,X=m=>(m-lo)/(hi-lo)*100;
    $('#ti').textContent=`Sötét: ${hm(a)}–${hm(b)}. Hold: ${moonText(R)}.`;
    let ax='';for(let m=Math.ceil(lo/120)*120;m<=hi;m+=120)ax+=`<span style="left:${X(m)}%">${hm(m)}</span>`;const axis=`<div class="ta num" aria-hidden="true">${ax}</div>`;
    $('#tm').innerHTML=R.terv.length?`<div class="tb" aria-hidden="true">${R.terv.map(q=>`<div style="left:${X(q.a)}%;width:${X(q.b)-X(q.a)}%"><b>${esc(R.good[q.j].nev)}</b></div>`).join('')}</div>${axis}<ol class="tl">${R.terv.map(q=>{const t=R.good[q.j],w=R.N.reduce((s,n,i)=>s+(n.m>=q.a&&n.m<q.b?t.P[i].w:0),0)*Egbolt.STEP/60;return`<li><b class="num">${hm(q.a)}–${hm(q.b)}</b> <span><a href="#/p/${t.p.slug}">${esc(t.nev)}</a>${t.szuro?`, ${esc(t.szuro)} szűrővel`:''} <span class="mut">${h1(w)} értékes óra${t.miss?`, a célhoz még ${h1(t.miss)} óra kell`:', a cél már megvan'}</span></span></li>`}).join('')}</ol>`:'<p class="mut">Ezen az éjszakán egyik projekted sem látszik jól sötétben. Nézd meg az új célpontokat.</p>';
    const pick=R.fresh.filter(o=>o.orak>.5&&(this.kind==='mind'||o.fajta.includes(this.kind))).slice(0,6);this.rows=[...R.own,...pick];
    $('#tp').innerHTML=R.own.length?axis+R.own.map((t,i)=>item(t,R,lo,hi,i,`${h1(t.orak)} értékes óra${t.miss?`, még ${h1(t.miss)} kell`:', cél megvan'}`)).join(''):'<p class="mut">Még nincs projekt.</p>';
    $('#tn').innerHTML=!this.list?'<p class="mut">Betöltés…</p>':pick.length?axis+pick.map((t,i)=>item(t,R,lo,hi,R.own.length+i,`${h1(t.orak)} értékes óra`)).join(''):'<p class="mut">Ebből a fajtából ma nincs jó célpont.</p>';
    /* rámutatva vagy nyilakkal: az adott időpont adatai */
    $$('.tc').forEach(c=>{const t=this.rows[+c.dataset.t],tip=c.nextElementSibling,rest=tip.innerHTML,cur=c.querySelector('.cur');let k=t.i;
      const show=i=>{k=Math.max(0,Math.min(R.N.length-1,i));const q=R.N[k],p=t.P[k];if(q.m<lo||q.m>hi)return;cur.setAttribute('d',`M${(q.m-lo)/(hi-lo)*W} 0V${H}`);tip.innerHTML=`${hm(q.m)}: <span>${p.a>0?p.tak?`${Math.round(p.a)}° magasan, takarásban`:`${Math.round(p.a)}° magasan`:'a látóhatár alatt'}</span>, <span>${q.holdMag>0?`a Hold ${Math.round(Egbolt.sep(t,q.hold))}°-ra`:'a Hold nincs fent'}</span>, <span>${p.w>.01?`az ideális ${Math.round(p.w*100)}%-a`:'nem éri meg'}</span>.`},hide=()=>{cur.setAttribute('d','');tip.innerHTML=rest};
      c.onpointermove=q=>{const r=c.getBoundingClientRect(),m=lo+(q.clientX-r.left)/r.width*(hi-lo);show(Math.round((m-R.N[0].m)/Egbolt.STEP))};c.onpointerleave=c.onblur=hide;c.onfocus=()=>{if(c.matches(':focus-visible'))show(k)};c.onkeydown=q=>{const d={ArrowLeft:-1,ArrowRight:1}[q.key];if(d){q.preventDefault();show(k+d)}}})}};
})();
