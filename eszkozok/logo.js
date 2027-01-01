/* A logó képfájljai az SVG-kből: cd asztali && npx electron ../eszkozok/logo.js
   48 képpont alatt az egyszerűbb, vastagabb karú rajzot használja. */
const{app,BrowserWindow}=require('electron'),fs=require('fs'),path=require('path'),os=require('os'),{execFileSync}=require('child_process');
const ROOT=path.join(__dirname,'..'),IKON=path.join(ROOT,'asztali','ikon'),uri=f=>'data:image/svg+xml;base64,'+fs.readFileSync(f).toString('base64');
app.whenReady().then(async()=>{
  const w=new BrowserWindow({show:false});await w.loadURL('data:text/html,<canvas></canvas>');
  const big=uri(path.join(IKON,'logo.svg')),small=uri(path.join(ROOT,'fitsfighter','web','logo.svg'));
  /* keret: a Mac ikonjain a rajz a kép 824/1024 része */
  const png=async(n,frame=1)=>Buffer.from((await w.webContents.executeJavaScript(`new Promise((ok,no)=>{const i=new Image();i.onerror=no;i.onload=()=>{const c=document.createElement('canvas');c.width=c.height=${n};const g=c.getContext('2d'),s=${n*frame};g.imageSmoothingQuality='high';g.drawImage(i,(${n}-s)/2,(${n}-s)/2,s,s);ok(c.toDataURL('image/png').split(',')[1])};i.width=i.height=1024;i.src=${JSON.stringify(n<48?small:big)}})`)),'base64');
  fs.writeFileSync(path.join(IKON,'icon.png'),await png(1024));
  const S=[16,24,32,48,64,128,256],P=[];for(const n of S)P.push(await png(n));
  const head=Buffer.alloc(6+16*S.length);head.writeUInt16LE(1,2);head.writeUInt16LE(S.length,4);let at=head.length;
  S.forEach((n,i)=>{const o=6+16*i;head[o]=head[o+1]=n%256;head.writeUInt16LE(1,o+4);head.writeUInt16LE(32,o+6);head.writeUInt32LE(P[i].length,o+8);head.writeUInt32LE(at,o+12);at+=P[i].length});
  fs.writeFileSync(path.join(IKON,'icon.ico'),Buffer.concat([head,...P]));
  if(process.platform==='darwin'){const d=fs.mkdtempSync(path.join(os.tmpdir(),'logo-')),s=path.join(d,'icon.iconset');fs.mkdirSync(s);
    for(const n of[16,32,128,256,512])for(const k of[1,2])fs.writeFileSync(path.join(s,`icon_${n}x${n}${k>1?'@2x':''}.png`),await png(n*k,.8047));
    execFileSync('iconutil',['-c','icns',s,'-o',path.join(IKON,'icon.icns')]);fs.rmSync(d,{recursive:true})}
  app.quit()}).catch(e=>{console.error(e);app.exit(1)});
