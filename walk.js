'use strict';
const $=id=>document.getElementById(id);
const key=location.hash.slice(1)||sessionStorage.getItem('walk')||'';
if(location.hash){
  sessionStorage.setItem('walk',key);
  history.replaceState(null,'',location.pathname);
}
const names={running:'Green',done:'Orange',red:'Red',warning:'Green + red',unknown:'Dark / unclear'};
for(const state of Object.keys(names)){
  for(const id of ['demoColor','expected']) $(id).add(new Option(names[state],state));
}
const readings={...names,unknown:'Unclear',offline:'Waiting for two reads'};
let data=null, busy=false, notice='', cropURL, lastRows='', reading=false;
function api(path,body){
  const ctrl=new AbortController(), id=setTimeout(()=>ctrl.abort(),4500);
  return fetch(path,{method:body?'POST':'GET',cache:'no-store',signal:ctrl.signal,
    headers:{Authorization:'Bearer '+key,'Content-Type':'application/json'},
    body:body?JSON.stringify(body):undefined
  }).then(async r=>{
    if(r.status===401) throw new Error('Scan the private QR from the current test.');
    if(r.status===400) throw new Error((await r.json()).error||'Check the selection.');
    if(!r.ok) throw new Error('No fresh picture. Check camera power and Wi-Fi.');
    if(r.status===204) return;
    if(path==='/status') return await r.json();
    return await r.blob();
  }).finally(()=>clearTimeout(id));
}
function message(s){notice=s;$('msg').textContent=s;}
function resetCrop(){
  $('lamp').hidden=true;
  if(cropURL) URL.revokeObjectURL(cropURL);
  cropURL=null;
}
function score(r){
  return r.matches+'/'+r.reads+' matches'+(r.percent===null?'':' · '+r.percent+'%');
}
function results(rows){
  const newRows=JSON.stringify(rows);
  if(lastRows===newRows) return;
  lastRows=newRows;
  $('log').hidden=!rows.length;
  $('rows').textContent='';
  const latest=rows[0];
  if(latest){
    const checks={};
    for(const row of rows){
      if(row.ft===latest.ft && !(row.expected in checks)) checks[row.expected]=row.result;
    }
    const remaining=Object.keys(names).filter(k=>checks[k]!=='Pass');
    $('coverage').textContent=latest.ft+' ft · '+(5-remaining.length)+'/5 states passed. '+
      (remaining.length?'Still to verify: '+remaining.map(k=>names[k]).join(', ')+'.':'Check each transition and repeat.');
  }
  for(const r of rows){
    const box=document.createElement('div');
    box.className='row';
    const h=document.createElement('b');
    h.className='verdict'+(r.result==='Pass'?' pass':'');
    h.textContent=r.ft+' ft · '+names[r.expected]+' · '+r.result;
    const p=document.createElement('p');
    p.textContent=score(r)+' · '+r.pixels+' px';
    const detail=document.createElement('small');
    detail.textContent=r.stable_wrong+' wrong confirmed · '+r.false_done_reads+' false orange · '+r.max_gap_s+'s max gap';
    box.append(h,p,detail);
    $('rows').appendChild(box);
  }
}
function view(d){
  data=d;
  $('tag').textContent=d.mode==='demo'?'DEMO':d.mode==='stream1'?'MAIN':'LOW';
  $('sim').hidden=d.mode!=='demo';
  if(document.activeElement!==$('demoColor')) $('demoColor').value=d.demo_color;
  $('signal').textContent=d.online?'LIVE · '+d.sample_age+'s ago':'OFFLINE';
  $('read').className=d.online?d.stable:'';
  $('state').textContent=!d.online?'Camera offline':!d.rect?'Choose a light':readings[d.stable];
  $('raw').textContent=!d.online?'Retrying · Check the camera IP and account':d.raw?'Latest frame · '+readings[d.raw]:'';
  $('size').textContent=d.rect?(d.rect[2]-d.rect[0])+' × '+(d.rect[3]-d.rect[1])+' px at detector':'';
  $('aim').textContent=d.rect?'Re-aim after moving':'Aim at light';
  $('aim').disabled=!d.online||!!d.trial||!$('pick').hidden;
  $('controls').hidden=!d.rect||!$('pick').hidden;
  $('run').disabled=!d.online||d.stable==='offline';
  $('testing').hidden=!d.trial;
  $('ft').disabled=$('demoColor').disabled=$('expected').disabled=$('run').hidden=!!d.trial;
  if(d.trial){
    $('bar').value=d.trial.seconds;
    $('live').textContent=d.trial.ft+' ft · '+names[d.trial.expected]+' · '+score(d.trial)+' · '+Math.ceil(20-d.trial.seconds)+'s left';
  }
  results(d.history);
  if(!d.online||!d.rect) resetCrop();
}
let rev=0;
async function poll(){
  if(busy||reading) return;
  const request=rev;
  reading=true;
  try{
    const d=await api('/status');
    if(request!==rev) return;
    $('msg').textContent=notice;
    view(d);
    if(d.online && d.rect && $('pick').hidden){
      const blob=await api('/crop');
      if(request!==rev) return;
      resetCrop();
      cropURL=URL.createObjectURL(blob);
      $('lamp').src=cropURL;
      $('lamp').hidden=false;
    }
  }catch(e){
    if(request===rev){
      resetCrop();
      $('msg').textContent=e.message;
      $('signal').textContent='DISCONNECTED';
      $('read').className='';
      $('state').textContent='No current reading';
      $('raw').textContent='';
      $('run').disabled=$('aim').disabled=true;
    }
  }finally{reading=false;}
}
async function act(body){
  if(busy) return;
  busy=true; rev++;
  message('');
  try{
    await api('/action',body);
    if(body.op==='aim') closePhoto();
  }catch(e){message(e.message);}
  finally{busy=false;poll();}
}
$('run').onclick=()=>act({op:'start',ft:Number($('ft').value),expected:$('expected').value});
$('cancel').onclick=()=>act({op:'cancel'});
$('demoColor').onchange=()=>act({op:'demo',color:$('demoColor').value});
$('csv').onclick=async()=>{
  try{
    const a=document.createElement('a');
    a.href=URL.createObjectURL(await api('/results.csv'));
    a.download='ShopSight-'+data.mode+'-'+Date.now()+'.csv';
    document.body.appendChild(a); a.click(); a.remove();
    setTimeout(()=>URL.revokeObjectURL(a.href),10000);
  }catch(e){message(e.message);}
};

const canvas=$('photo'), ctx=canvas.getContext('2d');
let img=null, crop=null, corners=[], fine=false;
function closePhoto(){
  img=null; crop=null; corners=[]; fine=false;
  ctx.clearRect(0,0,canvas.width,canvas.height);
  $('pick').hidden=true;
  if(data) view(data);
}
function bounds(){
  const [[x,y],[r,b]]=corners;
  return [Math.min(x,r),Math.min(y,b),Math.max(x,r),Math.max(y,b)];
}
function paint(){
  const [x,y,w,h]=crop||[0,0,img.width,img.height];
  canvas.height=Math.round(canvas.width*h/w);
  const dx=canvas.width/w,dy=canvas.height/h;
  ctx.imageSmoothingEnabled=!crop;
  ctx.drawImage(img,x,y,w,h,0,0,canvas.width,canvas.height);
  $('apply').disabled=true;
  $('undo').disabled=!corners.length;
  $('finer').disabled=!crop||w<=50||fine;
  $('wide').disabled=!crop;
  $('hint').textContent=!crop?'Tap the tower to magnify this still.':fine?'Tap the light again to zoom in.':
    !corners.length?'Tap the top left of the entire stack, including dark lenses.':'Tap the bottom right. Leave out the stem.';
  ctx.strokeStyle='#7bfcff';ctx.lineWidth=3;
  if(corners.length===1){
    const [u,v]=corners[0];
    ctx.strokeRect((u-x)*dx-8,(v-y)*dy-8,16,16);
  }else if(corners.length===2){
    const [l,t,r,b]=bounds(), a=r-l,c=b-t;
    ctx.strokeRect((l-x)*dx,(t-y)*dy,a*dx,c*dy);
    ctx.fillStyle='#7bfcff';
    for(let i=1;i<=2;i++) ctx.fillRect((l-x)*dx,(t-y+i*c/3)*dy,a*dx,2);
    const enough=a>=3&&c>=9;
    $('apply').disabled=!enough;
    $('hint').textContent=a+' × '+c+' px · '+(enough?'Check both dividers line up with the lenses.':'Below the 3 × 9 minimum. Redraw or move closer.');
  }
}
canvas.onclick=e=>{
  if(!img) return;
  const b=canvas.getBoundingClientRect();
  const [l,t,w,h]=crop||[0,0,img.width,img.height];
  const x=l+Math.round((e.clientX-b.left)*w/b.width),y=t+Math.round((e.clientY-b.top)*h/b.height);
  if(!crop||fine){
    const s=fine?50:220;
    crop=[Math.max(0,Math.min(img.width-s,x-s/2)),Math.max(0,Math.min(img.height-s,y-s/2)),s,s];
    corners=[];fine=false;
  }else{
    if(corners.length===2) corners=[];
    corners.push([x,y]);
  }
  paint();
};
$('aim').onclick=async()=>{
  if(busy) return;
  busy=true;rev++;
  message('Getting a still…');
  try{
    const url=URL.createObjectURL(await api('/still'));
    try{
      img=new Image();
      await new Promise((ok,bad)=>{img.onload=ok;img.onerror=()=>bad(new Error('Retry the still.'));img.src=url;});
    }finally{URL.revokeObjectURL(url);}
    crop=null;corners=[];fine=false;
    $('pick').hidden=false;
    $('controls').hidden=true;
    $('aim').disabled=true;
    message('');paint();
    $('pick').scrollIntoView();
  }catch(e){message(e.message);}
  finally{busy=false;}
};
$('again').onclick=()=>{crop=null;corners=[];fine=false;paint();};
$('wide').onclick=()=>{crop=[0,0,img.width,img.height];corners=[];fine=false;paint();};
$('finer').onclick=()=>{fine=true;corners=[];paint();};
$('undo').onclick=()=>{corners.pop();paint();};
$('apply').onclick=()=>act({op:'aim',rect:bounds()});
$('back').onclick=closePhoto;
poll();
setInterval(poll,500);
