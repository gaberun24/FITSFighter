'use strict';
/* Hibajelentő ablak. A program semmit nem küld el: a felhasználó látja a teljes szöveget, és ő menti vagy másolja ki. */
window.hibajelento=(()=>{
const {$,esc}=window.kozos,tr=Nyelv.tr;
const p2=n=>String(n).padStart(2,'0'),most=()=>{const d=new Date();return`${d.getFullYear()}-${p2(d.getMonth()+1)}-${p2(d.getDate())} ${p2(d.getHours())}:${p2(d.getMinutes())}`};
const lap=()=>[['Nyelv',Nyelv.lang],['Megjelenés',Nyelv.tema],['Böngésző',navigator.userAgent],['Ablak',`${innerWidth} × ${innerHeight}, ${devicePixelRatio}×`],['Lap',location.hash||'#/']];
/* a szöveg, pontosan úgy, ahogy a fájlba kerül; a részek neve a program nyelvén, a napló eredetiben */
const szoveg=(leiras,R)=>{const out=[`FITSFighter, ${tr('hibajelentés')}, ${most()}`,'',`== ${tr('Mi történt?')}`,leiras.trim()||tr('(nincs kitöltve)')];
  const H=window.lapHibak||[];for(const[cim,sorok]of[...R,['Oldal',[...lap(),...(H.length?['',...H]:[])]]]){out.push('',`== ${tr(cim)}`);for(const s of sorok)out.push(Array.isArray(s)?`${tr(s[0])}: ${s[1]}`:s)}
  return out.join('\n').replace(/\n{3,}/g,'\n\n')+'\n'};
const letolt=(b,nev)=>{const a=document.createElement('a');a.href=URL.createObjectURL(b);a.download=nev;a.click();setTimeout(()=>URL.revokeObjectURL(a.href),4000)};
const masol=async(t,pre)=>{try{await navigator.clipboard.writeText(t);return}catch{}  /* https nélkül a helyi hálózaton, vagy ha a böngésző nem engedi: a régi mód */
  const r=document.createRange();r.selectNodeContents(pre);const s=getSelection();s.removeAllRanges();s.addRange(r);const ok=document.execCommand('copy');s.removeAllRanges();if(!ok)throw new Error('A másolás nem sikerült, mentsd inkább fájlba.')};
return{async nyit(slug){
  document.querySelector('.hibd')?.close();const L=state()?.projektek||[],d=document.createElement('dialog');let R=[],T='',sor=0;d.className='hibd';document.body.append(d);d.onclose=()=>d.remove();
  d.innerHTML=`<div class="sor2"><h2>Hiba jelentése</h2><button class="btn ic" data-x aria-label="Bezárás">×</button></div>
<label><b>Mi történt?</b> <span class="mut sm">Mit csináltál, mi lett belőle, és mit vártál?</span><textarea name="t" rows="4" maxlength="5000"></textarea></label>
<div class="hsor"><label>Melyik projekttel? <select name="p"><option value="">Egyikkel sem</option>${L.map(p=>`<option value="${p.slug}" translate="no" ${p.slug===slug?'selected':''}>${esc(p.nev)}, ${esc(p.szuro)}</option>`).join('')}</select></label><label class="kepl" hidden><input type="checkbox" name="k"> A kész képet is melléteszem</label></div>
<p class="sm mut">Ez kerül a fájlba. Az észlelési helyed, a mappáid és a képfájljaid neve, a távcső gyári száma és a felhasználóneved nincs benne.</p><pre translate="no" tabindex="0" aria-label="A jelentés szövege"></pre>
<p class="sm mut">A program nem küldi el sehova. Mentsd el, és add oda annak, akitől a programot kaptad.</p><div class="gombok"><span class="sm uz" role="status"></span><button class="btn" data-c>Másolás</button><button class="btn pri" data-m>Mentés fájlba</button></div>`;
  const uz=q=>{$('.uz',d).textContent=q},t=$('textarea',d),s=$('select',d),k=$('[name=k]',d),pre=$('pre',d),rajz=()=>{T=szoveg(t.value,R);pre.textContent=T};
  const hoz=async()=>{const n=++sor,p=L.find(q=>q.slug===s.value);$('.kepl',d).hidden=!p?.kep;if(!p?.kep)k.checked=false;try{const r=await api('api/hibajelentes'+(s.value?'?slug='+encodeURIComponent(s.value):''));if(n===sor){R=r;rajz()}}catch(e){if(n===sor){R=[['Program',[e.message]]];rajz()}}};
  t.oninput=rajz;s.onchange=hoz;$('[data-x]',d).onclick=()=>d.close();
  $('[data-c]',d).onclick=()=>masol(T,pre).then(()=>uz('A jelentés a vágólapon van.'),e=>uz(e.message));
  $('[data-m]',d).onclick=async()=>{const nev='FITSFighter-'+most().replace(/[ :]/g,'-');try{if(!k.checked)letolt(new Blob([T],{type:'text/plain;charset=utf-8'}),nev+'.txt');else{const r=await fetch('api/hibajelentes.zip',{method:'POST',headers:{'X-FF':'1','Content-Type':'application/json'},body:JSON.stringify({szoveg:T,slug:s.value})});if(!r.ok)throw new Error('A mentés nem sikerült.');letolt(await r.blob(),nev+'.zip')}uz('A jelentés elmentve.')}catch(e){uz(e.message)}};
  d.showModal();t.focus();await hoz()}}})();
