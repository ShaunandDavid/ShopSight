import { test } from 'node:test';
import assert from 'node:assert/strict';
import { createHash } from 'node:crypto';
import { relay } from './relay.mjs';
const w='a'.repeat(40),r='b'.repeat(40);
const pair=[w,r].map(k=>createHash('sha256').update(k).digest('hex').slice(0,32)).join('');
const body={admin:true,demo:false,cameras:[true,false],private:'PRIVATE',
  machines:['running','warning','done','red','offline'].map(state=>({
    state, camera:0, elapsed:0,age:1,target:15,finishes:1,box:[1,2,3,4],name:'PRIVATE'
  }))};
const invoke=(verb,key,data=body,now=1)=>relay(verb,'Bearer '+key,data,pair,cache,now);
const cache={async set(k,v,opts){assert.equal(opts.ttl,25);this[k]=v;},async get(k){return this[k];}};
test('No anonymous access or reversed roles',async()=>{
  assert.equal((await relay('GET','','',undefined,cache))[0],503);
  for(const [verb,k] of [['GET',w],['POST',r],['GET',''],['POST','']])
    assert.equal((await invoke(verb,k))[0],401);
  assert.equal((await invoke('PUT',w))[0],405);
});
test('Reject malformed states',async()=>{
  for(const input of [{},{...body,cameras:[true]},{...body,machines:Array(5).fill({})},
    {...body,machines:body.machines.map(m=>({...m,age:-1}))}])
    assert.equal((await invoke('POST',w,input))[0],400);
});
test('Only numbers, availability and states survive, expire at 20s and recover',async()=>{
  assert.deepEqual(await invoke('GET',r),[200,{offline:true}]);
  assert.equal((await invoke('POST',w))[0],200);
  const [status,snapshot]=await invoke('GET',r,body,20000);
  assert.equal(status,200);
  assert.equal(snapshot.machines[1].state,'warning');
  assert.equal(snapshot.admin,false);
  assert.equal(snapshot.ageMs,19999);
  assert.doesNotMatch(JSON.stringify(cache),/PRIVATE|box/);
  assert.deepEqual(await invoke('GET',r,body,20001),[200,{offline:true}]);
  await invoke('POST',w,{...body,demo:true},21000);
  assert.equal((await invoke('GET',r,body,21001))[1].demo,true);
});
