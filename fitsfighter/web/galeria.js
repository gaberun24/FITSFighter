'use strict';
/* Munkáim: minden projekt a saját képével, legfrissebb elöl */
window.galeria=(()=>{
const {$,$$,esc,hu,dur}=window.kozos;
const chip=p=>{const k={fut:['ke','feldolgozás alatt'],sor:['','sorban áll'],indithato:['ke','indításra vár'],ures:['','üres'],hiba:['hi','hiba'],figyelem:['ke','figyelmet kér'],csak_stack:['','kész stack']}[p.allapot]||(p.szerkesztve?['me','kidolgozva']:['','nyers kép kész']);return`<span class="chip ${k[0]}">${k[1]}</span>`};
const KUKA='<svg viewBox="0 0 16 16" width="16" height="16" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M2.500 4.500h11M6.500 4.500v-2h3v2M4 4.500l.6 9h6.800l.6-9M6.700 7v4M9.300 7v4"/></svg>';
const card=p=>`<div class="kepd"><a class="kepk" href="#/p/${p.slug}">${p.kep?`<img src="kep/${p.slug}/kicsi.jpg?v=${p.kep}" alt="">`:`<span class="nincs">${p.db?'még nincs kép':'üres projekt'}</span>`}<span><b translate="no">${esc(p.nev)}</b> <span class="mut">${esc(p.alias)}</span><br><span class="sm mut num">${p.jo_mp||p.mp?`<span>${dur(p.jo_mp||p.mp)}</span>`:''}${p.ejszakak?` · <span>${p.ejszakak} éjszaka</span>`:''}</span></span><span>${p.minta?'<span class="chip">minta</span> ':''}${chip(p)}${p.allapot==='fut'&&p.db?window.kozos.bar(window.kozos.pct(p.kesz,p.db),'Feldolgozott képek'):''}</span></a><button class="btn ic kuka" data-torol="${p.slug}" title="Projekt törlése" aria-label="Projekt törlése">${KUKA}</button></div>`;
return{
  open(){$('#app').innerHTML=`<div class="gh"><h1>Munkáim</h1><p class="mut" id="gs"></p><button class="btn pri" id="ujp">Új projekt</button></div><div id="gc"></div>`;$('#ujp').onclick=ujprojekt;this.sig='';this.draw()},
  draw(){
    const L=state().projektek,sig=JSON.stringify(L.map(p=>[p.slug,p.nev,p.kep,p.allapot,p.jo_mp,p.kesz,p.szerkesztve]));if(sig===this.sig||!$('#gc'))return;this.sig=sig;
    const all=L.reduce((a,p)=>a+(p.jo_mp||p.mp||0),0);$('#gs').innerHTML=L.length?`<span>${L.length} projekt</span> · <span>${dur(all)}</span> <span>fény</span>`:'';
    $('#gc').className=L.length?'gal':'';
    $('#gc').innerHTML=L.length?[...L].sort((a,b)=>(!b.kep-!a.kep)||b.kep-a.kep).map(card).join(''):`<div class="ures"><h2>Még nincs munkád</h2><p class="mut">Hozz létre egy projektet, és húzd bele a képeidet.</p><button class="btn pri nagy" id="ujp2">Új projekt</button><button class="lk" id="ujbem">Először kipróbálom egy mintaképen</button></div>`;
    $$('[data-torol]').forEach(b=>b.onclick=()=>torol(L.find(p=>p.slug===b.dataset.torol)));
    if($('#ujp2')){$('#ujp2').onclick=ujprojekt;$('#ujbem').onclick=()=>sugo.bemutato()}}};
/* Törlés két külön megerősítéssel. Az elsőn látszik, mi vész el és mi marad; a másodikon a gomb csak egy pillanat múlva él, hogy a dupla kattintás ne fusson át rajta. */
function torol(p){
  if(!p)return;const d=document.createElement('dialog'),kulso=p.allapot==='csak_stack';d.className='tord';document.body.append(d);d.onclose=()=>d.remove();
  const nev=`<b translate="no">${esc(p.nev)}</b>`,megse='<button class="btn" data-x>Mégsem</button>',lap=(h,g)=>{d.innerHTML=h+`<div class="gombok"><span class="sm uz" role="status"></span>${g}</div>`;$('[data-x]',d).onclick=()=>d.close();$('[data-x]',d).focus()};
  const vesz=[p.kep&&'a kész kép és az előnézetei',!kulso&&p.stackben&&'az összeadott mesterkép és a részeredmények',p.szerkesztve&&'a kidolgozás beállításai',!kulso&&p.db&&'az észlelések ki-be kapcsolásai és a képekről hozott döntéseid'].filter(Boolean);
  lap(`<h2><span>Törlöd ezt a projektet?</span> ${nev}</h2>${vesz.length?`<div><p><b>Ez elvész:</b></p><ul>${vesz.map(v=>`<li>${v}</li>`).join('')}</ul></div>`:'<p>Ebben a projektben még nincs semmi.</p>'}${p.db||kulso?`<p class="info"><b>${kulso?'A kész stack fájlod megmarad.':'A nyers képeid megmaradnak.'}</b> <span>${kulso?'A program nem nyúl hozzá, a helyén marad.':'A program nem nyúl hozzájuk, a helyükön maradnak. Később új projektbe is beteheted őket.'}</span></p>`:''}${p.allapot==='fut'?'<p class="info fi">Épp ezen a projekten dolgozom. A törléssel a feldolgozás is leáll.</p>':''}`,megse+'<button class="btn veszely" data-t1>Tovább a törléshez</button>');
  $('[data-t1]',d).onclick=()=>{
    lap(`<h2>Biztosan törlöd?</h2><p>${nev}: <span>ezt nem lehet visszavonni.</span></p>`,megse+'<button class="btn veszely" data-t2 disabled>Igen, végleg törlöm</button>');
    const b=$('[data-t2]',d);setTimeout(()=>b.disabled=false,900);
    b.onclick=async()=>{b.disabled=true;try{await api('api/projekt/'+p.slug,'DELETE');d.close();if(window.project?.slug===p.slug)project.slug=null;location.hash='#/';await load();say(kulso?'A projektet töröltem. A stack fájlod megmaradt.':'A projektet töröltem. A nyers képeid megmaradtak.')}catch(e){b.disabled=false;$('.uz',d).textContent=e.message}}};
  d.showModal();$('[data-x]',d).focus()}
window.torolProjekt=torol;
async function ujprojekt(){try{const r=await api('api/projektek','POST');await load();location.hash=`#/p/${r.slug}/kepek`}catch(e){say(e.message)}}
})();
