'use strict';
/* Nyelv és színváltozat. A forrásszöveg magyar, a nyelv/xx.json a kész mondatokat fordítja. A kulcsokban {0}, {1} áll a számok
   és nevek helyén; ami oda kerül, azt külön is megpróbálja lefordítani. Ami egy nyelven hiányzik, angolul jelenik meg. */
(()=>{
const NYELVEK={hu:'Magyar',en:'English',de:'Deutsch',fr:'Français',es:'Español'},LOCS={hu:'hu-HU',en:'en-GB',de:'de-DE',fr:'fr-FR',es:'es-ES'};
const keep=(k,v)=>{try{if(v===undefined)return localStorage.getItem(k);localStorage.setItem(k,v)}catch{return null}};
const root=document.documentElement;
let lang=keep('nyelv');if(!NYELVEK[lang])lang=root.dataset.asztali===undefined?'hu':(navigator.languages||[navigator.language||'']).map(l=>l.slice(0,2)).find(l=>NYELVEK[l])||'en';
root.lang=lang;window.LOC=LOCS[lang];
const szin=t=>{root.dataset.theme=['ej','na','pi'].includes(t)?t:'ej';keep('szin',root.dataset.theme);const m=document.querySelector('meta[name=color-scheme]');if(m)m.content=t==='na'?'light':'dark'};szin(keep('szin'));

let D={},P=[];const memo=new Map(),missing=new Set(),esc=s=>s.replace(/[.*+?^${}()|[\]\\]/g,'\\$&');
const build=()=>{P=Object.keys(D).filter(k=>/\{\d\}/.test(k)).map(k=>{const order=[];const re=new RegExp('^'+k.split(/(\{\d\})/).map(x=>/^\{\d\}$/.test(x)?(order.push(+x[1]),'(.+?)'):esc(x)).join('')+'$','s');return{k,re,order,n:k.replace(/\{\d\}/g,'').length}}).sort((a,b)=>b.n-a.n)};
const tr=s=>{if(lang==='hu'||!s)return s;const q=D[s];if(q!==undefined)return q;if(memo.has(s))return memo.get(s);let out=null;
  if(/[a-záéíóöőúüű]/i.test(s)){for(const p of P){const m=s.match(p.re);if(m){out=D[p.k].replace(/\{(\d)\}/g,(_,i)=>tr(m[p.order.indexOf(+i)+1]));break}}
    if(out===null&&/[a-záéíóöőúüű]{3}/i.test(s))missing.add(s)}
  if(memo.size>4000)memo.clear();memo.set(s,out??s);return out??s};
const t=(s,...a)=>{const q=lang==='hu'?s:D[s]??(missing.add(s),s);return q.replace(/\{(\d)\}/g,(_,i)=>a[i]??'')};

/* A kész oldal fordítása: minden szövegdarab és felirat, ahogy megjelenik */
const ATTR=['title','aria-label','placeholder','alt'],SKIP='script,style,textarea,[translate=no]',was=new WeakMap();
const text=n=>{const o=was.get(n);if(o&&n.data===o.out)return;const src=n.data,k=src.trim();if(!k)return;const key=k.replace(/\s+/g,' '),r=tr(key);if(r!==key){const out=src.replace(k,()=>r);was.set(n,{out});n.data=out}};
const attrs=e=>{for(const a of ATTR){const v=e.getAttribute(a);if(!v)continue;const m=was.get(e)||{};if(m[a]===v)continue;const r=tr(v);if(r!==v){m[a]=r;was.set(e,m);e.setAttribute(a,r)}}};
const walk=n=>{if(n.nodeType===3){if(n.parentElement&&!n.parentElement.closest(SKIP))text(n);return}if(n.nodeType!==1||n.closest(SKIP))return;attrs(n);const w=document.createTreeWalker(n,5,{acceptNode:x=>x.nodeType===1&&x.matches(SKIP)?2:1});let x;while(x=w.nextNode())x.nodeType===3?text(x):attrs(x)};
const start=()=>{if(lang==='hu')return;const ask=window.confirm.bind(window);window.confirm=s=>ask(tr(s));walk(document.body);new MutationObserver(L=>{for(const m of L){if(m.type==='childList')m.addedNodes.forEach(walk);else walk(m.type==='attributes'?m.target:m.target)}}).observe(document.body,{subtree:true,childList:true,characterData:true,attributes:true,attributeFilter:ATTR})};
const get=l=>fetch(`nyelv/${l}.json`).then(r=>r.ok?r.json():{}).catch(()=>({}));
const kesz=lang==='hu'?Promise.resolve():Promise.all([get('en'),lang==='en'?{}:get(lang)]).then(([a,b])=>{D={...a,...b};build()});
/* rajzolt képek felirataihoz: a vászon minden szövege átmegy a fordítón */
const vaszon=g=>{if(lang!=='hu'){const f=g.fillText.bind(g),s=g.strokeText.bind(g),m=g.measureText.bind(g);g.fillText=(x,...a)=>f(tr(String(x)),...a);g.strokeText=(x,...a)=>s(tr(String(x)),...a);g.measureText=x=>m(tr(String(x)))}return g};
window.Nyelv={vaszon,NYELVEK,lang,kesz,start,tr,t,missing,valt:l=>{keep('nyelv',l);location.reload()},szin,get tema(){return root.dataset.theme}};window.t=t;
})();
