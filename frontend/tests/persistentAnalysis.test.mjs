import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {test,beforeEach,after} from 'node:test';
import ts from 'typescript';
const originalFetch=globalThis.fetch,originalStorage=globalThis.sessionStorage;
const load=source=>`data:text/javascript;base64,${Buffer.from(ts.transpileModule(source,{compilerOptions:{module:ts.ModuleKind.ESNext,target:ts.ScriptTarget.ES2023}}).outputText).toString('base64')}`;
const validator=load(readFileSync(new URL('../src/utils/windowSearch.ts',import.meta.url),'utf8'));
const code=readFileSync(new URL('../src/utils/persistentAnalysis.ts',import.meta.url),'utf8').replace("from './windowSearch'",`from '${validator}'`);
const {persistentAnalysis,cancelPersistentAnalysis}=await import(load(code));
const parameters={target_lat:0,target_lon:0,target_alt:420,inclination:51.6,search_hours:1};
const reply=(value,status=200)=>new Response(status===204?null:JSON.stringify(value),{status,headers:{'Content-Type':'application/json'}});
const result={search_hours:1,candidates_checked:1,windows:[],diagnostics:{status:'complete',returned_windows:0,verification_step_seconds:5,checked_launch_samples:1,clear_launch_samples:0,obstructed_launch_samples:1}};
beforeEach(()=>{const map=new Map();globalThis.sessionStorage={getItem:k=>map.get(k)||null,setItem:(k,v)=>map.set(k,v),removeItem:k=>map.delete(k)};});
after(()=>{globalThis.fetch=originalFetch;globalThis.sessionStorage=originalStorage;});
test('submission keeps a private capability, validates completion and clears the saved job',async()=>{
 const calls=[];globalThis.fetch=async(url,options)=>{calls.push({url,...options});return options.method==='POST'?reply({job_id:'a'}):reply({status:'complete',result});};
 assert.deepEqual(await persistentAnalysis('http://test',parameters,new AbortController().signal,()=>{}),result);
 assert.equal(calls.length,2);assert.match(calls[0].headers.Authorization,/^Bearer [a-f0-9]{64}$/);
 assert.equal(sessionStorage.getItem('opas.analysis.v1'),null);
});
test('a network-lost submission retries with the same capability',async()=>{
 let first;globalThis.fetch=async(_url,options)=>{first=options.headers.Authorization;throw new Error('offline');};
 await assert.rejects(persistentAnalysis('http://test',parameters,new AbortController().signal,()=>{}),/offline/);
 globalThis.fetch=async(_url,options)=>{assert.equal(options.headers.Authorization,first);return options.method==='POST'?reply({job_id:'a'}):reply({status:'complete',result});};
 await persistentAnalysis('http://test',parameters,new AbortController().signal,()=>{});
});
test('reload recovery polls the existing job instead of creating another',async()=>{
 sessionStorage.setItem('opas.analysis.v1',JSON.stringify({base:'http://test',parameters,token:'a'.repeat(64),job_id:'existing'}));
 globalThis.fetch=async(url,options)=>{assert.equal(options.method,undefined);assert.ok(url.endsWith('/existing'));return reply({status:'complete',result});};
 await persistentAnalysis('http://test',parameters,new AbortController().signal,()=>{});
});
test('unverified results never become selectable and remain available for diagnosis',async()=>{
 globalThis.fetch=async(_url,options)=>options.method==='POST'?reply({job_id:'a'}):reply({status:'complete',result:{...result,diagnostics:{}}});
 await assert.rejects(persistentAnalysis('http://test',parameters,new AbortController().signal,()=>{}));
 assert.ok(sessionStorage.getItem('opas.analysis.v1'));
});
test('cancellation failure retains the recovery token until server confirmation',async()=>{
 sessionStorage.setItem('opas.analysis.v1',JSON.stringify({base:'http://test',parameters,token:'a'.repeat(64),job_id:'existing'}));
 globalThis.fetch=async()=>reply({},503);await assert.rejects(cancelPersistentAnalysis('http://test'));
 assert.ok(sessionStorage.getItem('opas.analysis.v1'));
 globalThis.fetch=async()=>reply(null,204);await cancelPersistentAnalysis('http://test');
 assert.equal(sessionStorage.getItem('opas.analysis.v1'),null);
});
