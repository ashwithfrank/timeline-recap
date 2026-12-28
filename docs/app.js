'use strict';
const W=720,H=1280,FPS=30,DRAW=690,ZOOM=75,TOTAL=840;
const TILE=(z,x,y)=>`https://tiles.maps.eox.at/wmts/1.0.0/s2cloudless_3857/default/g/${z}/${y}/${x}.jpg`;
const $=id=>document.getElementById(id),ctx=$('cv').getContext('2d');
const tiles=new Map();
let data,trip,run=0;
const say=t=>$('status').textContent=t;
const latlng=s=>s.replace(/°/g,'').split(',').map(Number);
const merc=([la,lo])=>{const s=Math.sin(la*Math.PI/180);return[(lo+180)/360,.5-Math.log((1+s)/(1-s))/(4*Math.PI)]};
function dist(a,b){const r=Math.PI/180,h=Math.sin((b[0]-a[0])*r/2)**2+Math.cos(a[0]*r)*Math.cos(b[0]*r)*Math.sin((b[1]-a[1])*r/2)**2;return 12742*Math.asin(Math.sqrt(h))}
// drop GPS spikes that make a route far longer than Google's own distance
function clean(p,km){
  let len=0;for(let i=1;i<p.length;i++)len+=dist(p[i-1],p[i]);
  while(p.length>2&&len>km*1.3+2){
    let worst=1,gain=-1;
    for(let i=1;i<p.length-1;i++){const g=dist(p[i-1],p[i])+dist(p[i],p[i+1])-dist(p[i-1],p[i+1]);if(g>gain){gain=g;worst=i}}
    p.splice(worst,1);len-=gain;
  }
  return p;
}
function fit(list,pad){
  let a=1,b=1,c=0,d=0;
  for(const j of list)for(const[x,y]of j.xy){a=Math.min(a,x);b=Math.min(b,y);c=Math.max(c,x);d=Math.max(d,y)}
  return[(a+c)/2,(b+d)/2,Math.max((c-a)*pad,(d-b)*pad*W/H,.00075)];
}
function build(year){
  const seg=data.semanticSegments;
  const pts=[];for(const s of seg)for(const p of s.timelinePath||[])pts.push([Date.parse(p.time),latlng(p.point)]);
  pts.sort((a,b)=>a[0]-b[0]);
  const after=t=>{let l=0,r=pts.length;while(l<r){const m=l+r>>1;pts[m][0]<t?l=m+1:r=m}return l};
  const acts=[],homes=[];
  for(const s of seg){
    if(!s.startTime.startsWith(year))continue;
    const v=s.visit?.topCandidate;
    if(/^(INFERRED_)?HOME$/.test(v?.semanticType))homes.push(latlng(v.placeLocation.latLng));
    const a=s.activity;if(!a?.start||!a.end)continue;
    const t=Date.parse(s.startTime),end=latlng(a.end.latLng),km=(+a.distanceMeters||0)/1000;
    const p=[latlng(a.start.latLng)];
    for(let i=after(t),e=Date.parse(s.endTime);i<pts.length&&pts[i][0]<=e;i++)p.push(pts[i][1]);
    p.push(end);
    acts.push({t,date:s.startTime,end,km,xy:clean(p,km).map(merc)});
  }
  if(!acts.length)throw Error('No journeys in that year');
  acts.sort((a,b)=>a.t-b.t);
  const med=k=>homes.map(h=>h[k]).sort((a,b)=>a-b)[homes.length>>1];
  const home=homes.length?[med(0),med(1)]:null;
  let n=-1,away=false,day;
  for(const a of acts){
    const d=a.date.slice(0,10);
    if(home?!away:d!==day)n++;
    day=d;if(home)away=dist(a.end,home)>.5;
    a.col=`hsl(${(n*222.5)%360} 100% 62%)`;
    const f=[0];for(let i=1;i<a.xy.length;i++)f.push(f[i-1]+Math.hypot(a.xy[i][0]-a.xy[i-1][0],a.xy[i][1]-a.xy[i-1][1]));
    const L=f.at(-1);a.frac=f.map((v,i)=>L?v/L:i/(f.length-1));
  }
  // plan every frame first, so all map tiles can load before playback
  const w=acts.map(a=>.6+Math.sqrt(a.km)*.5),sum=w.reduce((x,y)=>x+y);
  const edge=[0],cum=[0];acts.forEach((a,i)=>{edge.push(edge[i]+w[i]/sum);cum.push(cum[i]+a.km)});
  const all=fit(acts,1.18),frames=[];
  const month=a=>new Date(a.date.slice(0,10)).toLocaleString('en',{month:'short',timeZone:'UTC'});
  let cam,i=0,j=0,k=0;
  for(let f=0;f<DRAW;f++){
    const p=(f+1)/DRAW;
    while(i<acts.length-1&&edge[i+1]<=p)i++;
    while(j<acts.length&&edge[j]<p-.012)j++;
    while(k<acts.length&&edge[k]<p+.025)k++;
    const a=acts[i],u=Math.min(1,(p-edge[i])/(edge[i+1]-edge[i]));
    let n=a.frac.findIndex(v=>v>u);if(n<0)n=a.xy.length-1;
    const q=a.xy[n-1],r=a.xy[n],m=Math.min(1,(u-a.frac[n-1])/(a.frac[n]-a.frac[n-1]||1));
    const head=[q[0]+(r[0]-q[0])*m,q[1]+(r[1]-q[1])*m];
    const to=fit(acts.slice(Math.max(0,j-1),Math.max(k,i+1)),1.5);
    cam=cam?[cam[0]+(to[0]-cam[0])*.09,cam[1]+(to[1]-cam[1])*.09,cam[2]*(to[2]/cam[2])**.07]:[...to];
    cam[2]=Math.max(cam[2],Math.abs(head[0]-cam[0])/.42,Math.abs(head[1]-cam[1])/.32*W/H);
    frames.push({cam:[...cam],done:i,part:{col:a.col,xy:[...a.xy.slice(0,n),head]},km:cum[i]+a.km*u,sub:`${month(a)} ${year}`});
  }
  const from=frames.at(-1).cam,sub=`${n+1} trips · ${month(acts[0])} – ${month(acts.at(-1))} ${year}`;
  for(let f=0;f<TOTAL-DRAW;f++){
    const u=Math.min(1,f/ZOOM),e=u*u*(3-2*u),s=from[2]*(all[2]/from[2])**e;
    const r=Math.abs(all[2]-from[2])<1e-12?e:(s-from[2])/(all[2]-from[2]);
    frames.push({cam:[from[0]+(all[0]-from[0])*r,from[1]+(all[1]-from[1])*r,s],done:acts.length,km:cum.at(-1),sub});
  }
  return{acts,frames,year};
}
function view([cx,cy,w]){
  const z=Math.max(3,Math.min(14,Math.ceil(Math.log2(W/(w*256))))),n=2**z;
  const x0=cx-w/2,y0=cy-w*H/W/2,list=[];
  for(let x=Math.floor(x0*n);x<=(x0+w)*n;x++)for(let y=Math.floor(y0*n);y<=(y0+w*H/W)*n;y++)
    list.push({url:TILE(z,(x%n+n)%n,y),px:(x/n-x0)*W/w,py:(y/n-y0)*W/w,size:W/w/n});
  return{x0,y0,list};
}
async function preload(){
  const urls=[...new Set(trip.frames.flatMap(f=>view(f.cam).list.map(t=>t.url)))].filter(u=>!tiles.has(u));
  let done=0,failed=0,next=0;
  await Promise.all(Array.from({length:8},async()=>{
    while(next<urls.length){
      const url=urls[next++],img=new Image();img.crossOrigin='anonymous';img.src=url;
      try{await img.decode();tiles.set(url,img)}catch{failed++}
      say(`Loading map ${++done}/${urls.length}`);
    }
  }));
  if(failed)throw Error(`${failed} map tiles failed. Check your connection and try again.`);
}
function text(s,x,y,size,align='center'){
  ctx.font=`800 ${size}px system-ui,sans-serif`;ctx.textAlign=align;ctx.textBaseline='middle';
  ctx.lineWidth=4;ctx.strokeStyle='#000';ctx.strokeText(s,x,y);ctx.fillStyle='#fff';ctx.fillText(s,x,y);
}
function draw(f){
  const{x0,y0,list}=view(f.cam),k=W/f.cam[2];
  ctx.fillStyle='#0c1b2e';ctx.fillRect(0,0,W,H);
  for(const t of list){const i=tiles.get(t.url);if(i)ctx.drawImage(i,t.px,t.py,t.size+1,t.size+1)}
  ctx.fillStyle='#0003';ctx.fillRect(0,0,W,H);
  ctx.lineJoin=ctx.lineCap='round';
  const line=(a,width,col)=>{ctx.beginPath();for(const[x,y]of a.xy)ctx.lineTo((x-x0)*k,(y-y0)*k);ctx.lineWidth=width;ctx.strokeStyle=col;ctx.stroke()};
  const routes=trip.acts.slice(0,f.done);if(f.part)routes.push(f.part);
  for(const a of routes)line(a,6,'#0005');
  for(const a of routes)line(a,3,a.col);
  if(f.part){const[x,y]=f.part.xy.at(-1);ctx.beginPath();ctx.arc((x-x0)*k,(y-y0)*k,9,0,7);ctx.fillStyle='#fff';ctx.fill();ctx.lineWidth=3;ctx.strokeStyle='#000';ctx.stroke()}
  text(`${Math.round(f.km).toLocaleString('en-IN')} km`,W/2,120,76);
  text(f.sub,W/2,178,24);text(`My Travel Timeline ${trip.year}`,W/2,224,31);
  text('Sentinel-2 cloudless (s2maps.eu) by EOX · contains modified',W/2,H-36,14);
  text('Copernicus Sentinel data 2016 & 2017',W/2,H-18,14);
}
const lock=v=>['file','year','play','rec'].forEach(i=>$(i).disabled=v);
async function play(record){
  lock(true);const id=++run;let rec;
  try{
    trip=build($('year').value);await preload();draw(trip.frames[0]);
    const chunks=[];
    if(record){
      const type=['video/mp4;codecs=avc1','video/webm;codecs=vp9','video/webm'].find(t=>window.MediaRecorder?.isTypeSupported(t));
      if(!type)throw Error('This browser cannot record video. Try Chrome.');
      rec=new MediaRecorder($('cv').captureStream(FPS),{mimeType:type,videoBitsPerSecond:8e6});
      rec.ondataavailable=e=>chunks.push(e.data);rec.start();
    }
    say(record?'Recording… keep this tab open':'Playing…');
    await new Promise(end=>{let start;const step=now=>{
      start??=now;const n=Math.floor((now-start)*FPS/1000);
      draw(trip.frames[Math.min(n,TOTAL-1)]);
      n<TOTAL&&id===run?requestAnimationFrame(step):end();
    };requestAnimationFrame(step)});
    if(rec){
      await new Promise(r=>{rec.onstop=r;rec.stop()});
      const a=document.createElement('a');a.href=URL.createObjectURL(new Blob(chunks,{type:rec.mimeType}));
      a.download=`travel_${trip.year}.${rec.mimeType.includes('mp4')?'mp4':'webm'}`;a.click();
      setTimeout(()=>URL.revokeObjectURL(a.href),60000);
    }
    say('Done.');
  }catch(e){say(e.message)}
  lock(false);
}
$('file').onchange=async e=>{
  const f=e.target.files[0];if(!f)return;
  try{
    data=JSON.parse(await f.text());
    const years=[...new Set(data.semanticSegments.filter(s=>s.activity).map(s=>s.startTime.slice(0,4)))].sort().reverse();
    if(!years.length)throw 0;
    $('year').replaceChildren(...years.map(y=>new Option(y)));
    lock(false);say('Ready.');
  }catch{lock(true);$('file').disabled=false;say('That is not a phone Timeline export with journeys.')}
};
$('play').onclick=()=>play(false);$('rec').onclick=()=>play(true);
