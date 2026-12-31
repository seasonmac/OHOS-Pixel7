import assert from 'node:assert/strict';
import {readFile} from 'node:fs/promises';
let destroyed=0;
let capture;
globalThis.requireNapi=(name)=>{
 if(name==='url')return {URL};
 if(name==='util')return {TextDecoder:{create:(enc,opts)=>({decodeToString:b=>new TextDecoder(enc,opts).decode(b)})}};
 assert.equal(name,'net.http');
 return {createHttp:()=>({
  request(url,opts) {
   capture={url,opts};
   if(url.endsWith('/wait'))return new Promise(()=>{});
   return Promise.resolve({responseCode:200,header:{},result:new TextEncoder().encode('{"result":42}').buffer});
  },
  destroy(){destroyed++}
 })};
};
const source=await readFile(new URL('./rcp.js',import.meta.url));
const {default:rcp}=await import('data:text/javascript;base64,'+source.toString('base64'));
const s=rcp.createSession({baseAddress:'https://example.com/',headers:{Accept:'a'}});
const r=new rcp.Request('part','GET',{accept:'b'},undefined,undefined,[{from:0,to:1},{from:7}]);
assert.equal((await s.fetch(r)).toJSON().result,42);
assert.equal(capture.url,'https://example.com/part');
assert.equal(capture.opts.header.accept,'b');
assert.equal(capture.opts.header.range,'bytes=0-1,7-');
await assert.rejects(s.get('file:///test'),{code:801});
await assert.rejects(s.fetch(new rcp.Request('part','GET',{a:'bad\r\nvalue'})),/Invalid header/);
await assert.rejects(s.fetch(new rcp.Request('part','GET',{},undefined,undefined,{from:5,to:2})),/Invalid range/);
await assert.rejects(s.fetch(new rcp.Request('part','GET',{},undefined,undefined,undefined,{security:{}})),{code:801});
assert.equal(destroyed,1);
const req=new rcp.Request('wait');
const delayed=s.fetch(req);
s.cancel(req);
await assert.rejects(delayed,{code:1007900992});
assert.equal(destroyed,2);
s.close();
await assert.rejects(s.get('part'),{code:1007900993});
console.log('OK: headers, range, JSON, invalid URL/headers/range, unsupported security, cancel, cleanup, close');
