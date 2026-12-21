'use strict';
const $ = id => document.getElementById(id);
const labels = {
  done: 'Cycle complete', red: 'Door open / alarm', running: 'Running',
  warning: 'Running + alarm', offline: 'Camera offline', unknown: 'Light unclear',
  setup: 'Needs setup'
};
const time = n => String(Math.floor(n / 60)).padStart(2,'0') + ':' + String(n % 60).padStart(2,'0');
const cloud = document.documentElement?.dataset?.cloud==='yes';
let key = location.hash.slice(1) || sessionStorage.getItem('key') || '';
if (location.hash) {
  sessionStorage.setItem('key', key);
  history.replaceState(null,'',location.pathname);
}
let data, audio, lastGood = 0, latest, received, timer;
function login(msg='') {
  disconnected(msg);
  $('login').hidden=false;
  $('access').value='';
}
$('enter').onclick=()=>{
  const value=$('access').value.trim();
  if(!/^[a-f0-9]{40}$/.test(value)) return login('Check the 40-character viewer code.');
  key=value;
  sessionStorage.setItem('key',key);
  $('login').hidden=true;
  $('error').textContent='Connecting…';
  poll();
};
$('access').onkeydown=e=>{if(e.key==='Enter') $('enter').click();};
const previous = new Map();
async function request(path, body) {
  const r = await fetch(path, {
    method:body ? 'POST' : 'GET', headers:{Authorization:'Bearer '+key,'Content-Type':'application/json'},
    body:body ? JSON.stringify(body) : undefined, cache:'no-store', signal:AbortSignal.timeout(3000)
  });
  if (!r.ok) throw new Error(r.status===401 ? 'Open the access link from your Pi.' :
    r.status===503 ? 'Camera offline. Check the connection and retry.' :
    r.status===400 ? 'Check the name, cycle and rectangle size.' : 'Check your connection or access key.');
  return r;
}
function ping() {
  if (!audio || $('sound').getAttribute('aria-pressed')!=='true') return;
  const tone = audio.createOscillator(), gain = audio.createGain();
  tone.connect(gain).connect(audio.destination);
  tone.frequency.value = 830;
  gain.gain.value = .09;
  gain.gain.exponentialRampToValueAtTime(.001,audio.currentTime+.35);
  tone.start();
  tone.stop(audio.currentTime+.4);
}
$('sound').onclick = async () => {
  audio ??= new AudioContext();
  await audio.resume();
  const on = $('sound').getAttribute('aria-pressed') !== 'true';
  $('sound').setAttribute('aria-pressed',String(on));
  $('sound').textContent = on ? 'Chime on' : 'Chime off';
  ping();
};
function drawRow(m, i) {
  const el = document.createElement('article');
  el.className = 'station ' + m.state;
  el.innerHTML = '<div class="lamp" aria-hidden="true"><i></i><i></i><i></i></div>' +
    '<div class="identity"><b class="name"></b><div class="label"></div></div>' +
    '<div class="clock"><b></b><div class="detail"></div></div><div class="track"></div>';
  const put = (sel, value) => el.querySelector(sel).textContent = value;
  put('.name',m.name);
  put('.label',labels[m.state]);
  let value='—', detail='Camera '+(m.camera ? 'B' : 'A');
  if (m.state==='running' || m.state==='warning') {
    if (m.elapsed===null) detail='Start unseen';
    else if (!m.target) { value=time(m.elapsed); detail='Elapsed'; }
    else {
      const left = m.target - m.elapsed;
      value = left>0 ? time(left) : '+'+time(-left);
      detail = left>0 ? 'Est. remaining' : 'Past estimate';
      el.querySelector('.track').style.width = Math.min(100,m.elapsed/m.target*100)+'%';
      if (left<=30) el.classList.add('soon');
      if (left<=20) el.classList.add('urgent');
      if (left<=10 && left>0) detail = 'Due soon · est.';
    }
  } else if (m.state==='done' || m.state==='red') {
    value=time(m.age);
    detail=m.state==='done' ? 'Waiting' : 'Since red';
  }
  if (m.state==='done' && previous.has(i) && m.finishes>previous.get(i)) ping();
  previous.set(i,m.finishes);
  put('.clock b',value);
  put('.detail',detail);
  return el;
}
function render() {
  $('dash').hidden=$('sound').hidden=false;
  $('settings').hidden=!data.admin;
  $('error').hidden=true;
  $('mode').textContent=data.demo ? 'Demo · simulated' : cloud ? 'Remote monitor' : 'Local monitor';
  $('feeds').textContent=data.cameras.filter(Boolean).length+'/2 cameras online';
  const counts=[0,0,0,0];
  for (const row of data.machines) {
    const s=row.state;
    counts[['running','warning'].includes(s) ? 0 : s==='done' ? 1 : s==='red' ? 2 : 3]++;
  }
  $('summary').replaceChildren(...['Running','Done','Red','Unclear'].map((label,i)=>{
    const part=document.createElement('span'), count=document.createElement('b');
    count.textContent=counts[i];
    count.style.color=['#53e6ad','#ffb854','#ff828c','#abbace'][i];
    part.append(count,label); return part;
  }));
  $('list').replaceChildren(...data.machines.map(drawRow));
}
function disconnected(message) {
  $('dash').hidden=$('sound').hidden=$('settings').hidden=true;
  $('error').hidden=false;
  $('error').textContent=message;
  previous.clear();
}
function advance(){
  if(!latest) return;
  const ms=Date.now()-received+latest.ageMs;
  if(ms<0 || ms>=20000) {
    latest=null;
    return disconnected('Pi offline · Waiting for a fresh update…');
  }
  const offset=Math.floor(ms/1000);
  data={...latest,machines:latest.machines.map(m=>({...m,
    elapsed:m.elapsed===null?null:m.elapsed+offset,age:m.age===null?null:m.age+offset}))};
  $('freshness').hidden=false;
  $('freshness').textContent='Last Pi update · '+offset+'s ago';
  render();
}
async function poll() {
  if(cloud && !key) return login();
  try {
    const started=Date.now();
    const report=await (await request(cloud?'/api/status':'/status')).json();
    lastGood=Date.now();
    if(cloud){
      latest=report.offline?null:report;
      received=started;
      if(latest) advance();
      else disconnected('Pi offline · Waiting for a fresh update…');
    } else { data=report; render(); }
  } catch(e) {
    latest=null;
    if(cloud && e.message.startsWith('Open the')) {
      key='';
      sessionStorage.removeItem('key');
      return login('Viewer code not recognized.');
    }
    disconnected(cloud ? 'Cloud unavailable. Check pairing or connectivity. Retrying…' :
      e.message.startsWith('Open the') ? e.message : 'Pi disconnected. Retrying…');
  }
  timer=setTimeout(poll,cloud?4000:500);
}
setInterval(()=>{
  if(cloud) advance();
  else if (lastGood && Date.now()-lastGood>3500) disconnected('Pi disconnected. Retrying…');
},500);
document.addEventListener('visibilitychange',()=>{
  if(document.hidden && $('login').hidden) {
    latest=null;
    disconnected('Checking connection…');
  }
});
poll();

// Admin preview is one on-demand still. Keep all coordinates normalized.
const canvas=$('map'), ctx=canvas.getContext('2d');
let snapshot, rect, first, serial=0;
function paint() {
  ctx.clearRect(0,0,canvas.width,canvas.height);
  $('save').disabled=!snapshot || !rect;
  if (!snapshot) return;
  ctx.drawImage(snapshot,0,0);
  ctx.strokeStyle='#5efffe';
  ctx.lineWidth=2;
  if (rect) {
    const [x,y,r,b]=rect, w=(r-x)*canvas.width, h=(b-y)*canvas.height;
    ctx.strokeRect(x*canvas.width,y*canvas.height,w,h);
    for (let i=1;i<=2;i++) ctx.fillStyle='#5efffe',ctx.fillRect(x*canvas.width,y*canvas.height+h*i/3,w,1);
  } else if (first) {
    ctx.strokeRect(first[0]*canvas.width-5,first[1]*canvas.height-5,10,10);
  }
}
function resetImage() {
  serial++;
  snapshot?.close();
  snapshot=first=null;
  paint();
}
async function preview() {
  resetImage();
  const id=serial;
  $('hint').textContent='Loading still…';
  try {
    const image=await createImageBitmap(await (await request('/frame/'+$('camera').value)).blob());
    if (id!==serial) { image.close(); return; }
    snapshot=image;
    paint();
    $('hint').textContent=rect ? 'Check that each band lines up with a lens.' : 'Tap the first corner.';
  } catch(e) { if(id===serial) $('hint').textContent=e.message; }
}
function loadMachine() {
  const m=data.machines[+$('station').value];
  $('camera').value=m.camera;
  $('name').value=m.name;
  $('duration').value=m.seconds ? time(m.seconds) : '';
  rect=m.box;
  preview();
}
$('settings').onclick=()=>{
  $('station').replaceChildren(...data.machines.map((m,i)=>new Option((i+1)+' · '+m.name,i)));
  $('editor').showModal();
  loadMachine();
};
$('station').onchange=loadMachine;
$('camera').onchange=()=>{rect=null; preview();};
$('close').onclick=()=>$('editor').close();
$('editor').onclose=resetImage;
$('refresh').onclick=preview;
$('reset').onclick=()=>{first=rect=null; paint(); $('hint').textContent='Tap the first corner.';};
$('zoom').onclick=()=>{
  const zoom=canvas.style.width!=='300%';
  canvas.style.width=zoom?'300%':'100%';
  $('zoom').textContent=zoom?'Fit':'Zoom 3×';
};
canvas.onclick=e=>{
  if (!snapshot) return;
  const b=canvas.getBoundingClientRect(), x=(e.clientX-b.left)/b.width, y=(e.clientY-b.top)/b.height;
  if (!first) {
    rect=null; first=[x,y]; $('hint').textContent='Tap the opposite corner.';
  } else {
    rect=[Math.min(first[0],x),Math.min(first[1],y),Math.max(first[0],x),Math.max(first[1],y)];
    first=null; $('hint').textContent='Check that the bands line up with red, orange and green.';
  }
  paint();
};
$('save').onclick=async()=>{
  const d=$('duration').value.trim();
  if (d && !/^\d{1,4}:[0-5]\d$/.test(d)) {
    $('hint').textContent='Use minutes and seconds, e.g. 08:30.'; return;
  }
  const [minutes,seconds]=d ? d.split(':').map(Number) : [0,0];
  try {
    await request('/calibrate',{index:+$('station').value,name:$('name').value,
      seconds:60*minutes+seconds,camera:+$('camera').value,box:rect});
    $('editor').close();
  } catch(e) { $('hint').textContent=e.message; }
};
