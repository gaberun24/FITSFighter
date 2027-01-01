/* Égi számítások az esti tervezőhöz: Nap, Hold, magasság, és hogy egy célpontra mennyit ér az adott időpont.
   Fok és óra mindenhol. Pontosság: a Nap kb. 0,02°, a Hold kb. 0,3°, tervezéshez bőven elég. */
const Egbolt=(()=>{
  const R=Math.PI/180,sin=x=>Math.sin(x*R),cos=x=>Math.cos(x*R),asin=x=>Math.asin(Math.max(-1,Math.min(1,x)))/R,jd=d=>d.getTime()/864e5+2440587.5;
  const equ=(l,b)=>{const e=23.4393,x=cos(b)*cos(l),y=cos(e)*cos(b)*sin(l)-sin(e)*sin(b),z=sin(e)*cos(b)*sin(l)+cos(e)*sin(b);return{ra:(Math.atan2(y,x)/R+360)%360,dec:asin(z)}};
  const sunLon=n=>{const g=357.528+.9856003*n;return 280.46+.9856474*n+1.915*sin(g)+.02*sin(2*g)};
  const sun=d=>equ(sunLon(jd(d)-2451545),0);
  const moon=d=>{const n=jd(d)-2451545,T=n/36525;
    const l=218.32+481267.881*T+6.29*sin(135+477198.87*T)-1.27*sin(259.3-413335.36*T)+.66*sin(235.7+890534.22*T)+.21*sin(269.9+954397.74*T)-.19*sin(357.5+35999.05*T)-.11*sin(186.5+966404.03*T);
    const b=5.13*sin(93.3+483202.02*T)+.28*sin(228.2+960400.89*T)-.28*sin(318.3+6003.15*T)-.17*sin(217.6-407332.21*T);
    const el=Math.acos(Math.max(-1,Math.min(1,cos(b)*cos(l-sunLon(n)))))/R;return{...equ(l,b),fazis:180-el,arany:(1-cos(el))/2}};
  const lst=(d,lon)=>(((280.46061837+360.98564736629*(jd(d)-2451545)+lon)%360)+360)%360;
  const alt=(o,d,lat,lon)=>asin(sin(lat)*sin(o.dec)+cos(lat)*cos(o.dec)*cos(lst(d,lon)-o.ra));
  /* irány északtól kelet felé */
  const az=(o,d,lat,lon)=>{const h=lst(d,lon)-o.ra;return(Math.atan2(-cos(o.dec)*sin(h),sin(o.dec)*cos(lat)-cos(o.dec)*cos(h)*sin(lat))/R+360)%360};
  const sep=(a,b)=>{const h=Math.sqrt(sin((a.dec-b.dec)/2)**2+cos(a.dec)*cos(b.dec)*sin((a.ra-b.ra)/2)**2);return 2*asin(h)};
  const air=a=>1/(sin(a)+.50572*(a+6.07995)**-1.6364);

  /* A Hold égfénye a célpont irányában, a sötét éghez képest (Krisciunas és Schaefer, 1991). K: a légkör elnyelése, EG: feltételezett égháttér */
  const K=.2,EG=20.5,B0=34.08*Math.exp(20.7233-.92104*EG),X=a=>1/Math.sqrt(1-.96*cos(a)**2);
  const glow=(a,ma,rho,ph)=>{if(ma<=0||a<=0)return 0;const I=10**(-.4*(3.84+.026*Math.abs(ph)+4e-9*ph**4)),f=10**5.36*(1.06+cos(rho)**2)+10**(6.15-rho/40);return f*I*10**(-.4*K*X(ma))*(1-10**(-.4*K*X(a)))/B0};

  const STEP=10,MIN=30,LOW=15,GAP=2;/* percenként ennyi; MIN alatt nem éri meg. Mért horizonttal LOW-ig enged le, mert tudja, hol szabad az ég; GAP: ráhagyás a horizont fölött */
  /* a mért horizont [[irány, magasság], …] magassága bármelyik irányban, a pontok között egyenesen; nincs horizont: null */
  const horizon=T=>{if(!T||T.length<3)return null;const P=T.map(([a,b])=>[((a%360)+360)%360,b]).sort((a,b)=>a[0]-b[0]),n=P.length;
    return a=>{a=((a%360)+360)%360;let j=P.findIndex(q=>q[0]>=a);if(j<0)j=0;const p=P[(j+n-1)%n],q=P[j],w=(q[0]-p[0]+360)%360;return w?p[1]+(q[1]-p[1])*((a-p[0]+360)%360)/w:q[1]}};
  /* horizontfájl: soronként irány és magasság fokban (N.I.N.A., Theodolite, saját jegyzet); a fejléc és a megjegyzések kimaradnak */
  const readHorizon=s=>{const out=[];for(const l of String(s).split(/\r?\n/)){const row=/;|\t/.test(l)?l.replace(/(\d),(\d)/g,'$1.$2'):l,m=row.match(/^\s*"?(-?\d+(?:\.\d+)?)"?°?\s*[\s,;]\s*"?(-?\d+(?:\.\d+)?)/);if(m&&+m[1]>=-180&&+m[1]<=360&&+m[2]>=-5&&+m[2]<=90)out.push([+m[1],+m[2]])}return out.length<3?null:out};
  /* az éjszaka délutántól reggelig; day: a kezdő nap éjfele */
  const night=(day,lat,lon)=>{const out=[];for(let m=15*60;m<=33*60;m+=STEP){const d=new Date(day.getFullYear(),day.getMonth(),day.getDate(),0,m),s=alt(sun(d),d,lat,lon),o=moon(d),ma=alt(o,d,lat,lon);
      out.push({m,d,nap:s,hold:o,holdMag:ma-.95*cos(ma),sotet:s<=-18?1:s>=-12?0:(-12-s)/6})}return out};
  /* mennyit ér az adott perc 0..1: 1 = sötét ég a zenitben. Keskenysávú szűrőnél a holdfény kevésbé árt */
  const worth=(o,q,lat,lon,line,hz)=>{const a=alt(o,q.d,lat,lon),h=hz&&a>-5?hz(az(o,q.d,lat,lon)):null,tak=h!==null&&a>0&&a<h+GAP;if(a<(hz?LOW:MIN)||tak||!q.sotet)return{a,h,tak,w:0,rho:null};const rho=sep(o,q.hold),near=q.holdMag>0&&rho<10+20*q.hold.arany,/* a Hold közvetlen közelében a szórt fény is tönkreteszi a képet */
      g=(near?.1:1)/(1+glow(a,q.holdMag,rho,q.hold.fazis));return{a,h,tak,w:q.sotet*air(a)**-1.5*(line?Math.sqrt(g):g),rho,g}};
  const track=(o,N,lat,lon,line,hz)=>{const P=N.map(q=>worth(o,q,lat,lon,line,hz)),best=Math.max(...P.map(p=>p.w)),orak=P.reduce((s,p)=>s+p.w,0)*STEP/60;
    /* a legjobb összefüggő időszak: ahol legalább a csúcs felét éri */
    let run=null,top=null;P.forEach((p,i)=>{if(best>0&&p.w>=best/2){run=run?[run[0],i]:[i,i];if(!top||P.slice(run[0],run[1]+1).reduce((s,q)=>s+q.w,0)>P.slice(top[0],top[1]+1).reduce((s,q)=>s+q.w,0))top=run}else run=null});
    const k=P.reduce((b,p,i)=>p.w>P[b].w?i:b,0);return{P,orak,csucs:best,ablak:top&&top.map(i=>N[i].m),i:k,mag:P[k].a,rho:P[k].rho,holdArt:P[k].g!=null?1-P[k].g:0}};
  /* a célpont a saját legjobb (delelési) magasságához mérve: az alacsonyan járók se maradjanak ki, amikor a legjobb helyen vannak */
  const norm=(o,lat,hz)=>air(Math.max(hz?LOW:MIN,90-Math.abs(lat-o.dec)))**.75;
  /* Menetrend félórás tömbökből. T: {P, van (eddigi óra), norma, fontos (0..1)}. A jel/zaj arány az összes idővel egyre lassabban javul,
     ezért ahol már sok óra van, ott a következő kevesebbet ér; a váltásnak ára van, hogy ne aprózza el az éjszakát. */
  const BLOCK=3,plan=(T,N)=>{const n=Math.floor(N.length/BLOCK),U=T.map(t=>[...Array(n)].map((_,b)=>{const w=[0,1,2].map(k=>t.P[b*BLOCK+k].w);return Math.min(...w)>0?w.reduce((s,v)=>s+v,0)*STEP/60*t.norma:0})),none=-1;
    const score=A=>{const u=T.map(()=>0);let sw=0;A.forEach((j,b)=>{if(j!==none){u[j]+=U[j][b];if(b&&A[b-1]!==j)sw++}});return T.reduce((s,t,j)=>s+t.fontos*Math.log(1+u[j]/(1+t.van)),0)-.13*sw};
    /* lépésenként a legtöbbet javító időszak kerül be; több kezdőhelyzetből, hogy ne ragadjon be egy gyengébb sorrendnél */
    let A=[],best=-1;for(let first=none;first<T.length;first++){let C=Array(n).fill(none);if(first!==none){const m=Math.max(...U[first]);C=C.map((q,b)=>m>0&&U[first][b]>.75*m?first:none)}let now=score(C);
    for(let round=0;round<40;round++){let top=null;for(let j=none;j<T.length;j++)for(let a=0;a<n;a++){if(j!==none&&!U[j][a])continue;for(let b=a;b<n;b++){if(j!==none&&!U[j][b])break;const B=C.slice();B.fill(j,a,b+1);const v=score(B);if(v>now+1e-9&&(!top||v>top.v))top={v,B}}}
      if(!top)break;now=top.v;C=top.B}
    if(now>best){best=now;A=C}}
    const out=[];A.forEach((j,b)=>{if(j===none)return;const m=N[b*BLOCK].m,l=out[out.length-1];if(l&&l.j===j&&l.b===m)l.b=m+BLOCK*STEP;else out.push({j,a:m,b:m+BLOCK*STEP})});return out};
  /* kelés és nyugvás perce az éjszakán belül, vagy null */
  const cross=(N,f)=>{const r={kel:null,nyugszik:null};for(let i=1;i<N.length;i++){const a=f(N[i-1]),b=f(N[i]);if(a<=0&&b>0&&r.kel==null)r.kel=Math.round(N[i-1].m+STEP*a/(a-b));if(a>0&&b<=0&&r.nyugszik==null)r.nyugszik=Math.round(N[i-1].m+STEP*a/(a-b))}return r};
  /* kilátszik-e elég magasan az adott pillanatban */
  const free=(o,d,lat,lon,hz)=>{const a=alt(o,d,lat,lon);return a>=(hz?LOW:MIN)&&(!hz||a>=hz(az(o,d,lat,lon))+GAP)};
  return{sun,moon,alt,az,horizon,readHorizon,free,LOW,sep,glow,night,worth,track,norm,plan,cross,STEP,MIN}})();
if(typeof module!=='undefined')module.exports=Egbolt;
