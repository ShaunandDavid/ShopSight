// A single, read-only cell. Never retain requests, camera links, labels or images.
import { createHash, timingSafeEqual } from 'node:crypto';
const states=['done','red','running','warning','setup','unknown','offline'];
const number=n=>Number.isSafeInteger(n)&&n>=0&&n<=2147483647;
const validMachine=m=>m && states.includes(m.state) && [0,1].includes(m.camera)
  && number(m.target) && number(m.finishes)
  && (m.elapsed===null||number(m.elapsed)) && (m.age===null||number(m.age));
function sanitize(body) {
  if(!body || typeof body.demo!=='boolean' || !Array.isArray(body.cameras) ||
     body.cameras.length!==2 || !body.cameras.every(x=>typeof x==='boolean') ||
     !Array.isArray(body.machines) || body.machines.length!==5 ||
     !body.machines.every(validMachine)) return null;
  return {admin:false,demo:body.demo,cameras:body.cameras,
    machines:body.machines.map(({camera,state,age,elapsed,target,finishes},i)=>
      ({name:'Machine '+(i+1),camera,state,age,elapsed,target,finishes}))};
}
export async function relay(method,auth,body,pair,cache,now=Date.now()) {
  if(!['GET','POST'].includes(method)) return [405,{}];
  if(!/^[a-f0-9]{64}$/.test(pair||'')) return [503,{error:'unpaired'}];
  const token=/^Bearer ([a-f0-9]{40})$/.exec(auth||'')?.[1];
  const expected=method==='POST'?pair.slice(0,32):pair.slice(32);
  if(!token||!timingSafeEqual(createHash('sha256').update(token).digest().subarray(0,16),
                             Buffer.from(expected,'hex'))) return [401,{}];
  const key='cell-v1-'+pair;
  if(method==='POST'){
    const clean=sanitize(body);
    if(!clean) return [400,{}];
    await cache.set(key, {at:now,clean}, {ttl:25});
    return [200,{ok:true}];
  }
  const record=await cache.get(key);
  const age=now-record?.at;
  if(!record || !Number.isFinite(age) || age<0 || age>=20000)
    return [200,{offline:true}];
  return [200,{...record.clean,ageMs:age}];
}
