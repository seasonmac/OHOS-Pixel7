// Run against a fresh DevProbe started with aa start -D and two HDC forwards.
import {createRequire, SourceMap} from 'node:module'
import {readFileSync} from 'node:fs'
import {execFileSync} from 'node:child_process'
import {join} from 'node:path'
import {setTimeout as sleep} from 'node:timers/promises'
import assert from 'node:assert/strict'
const studio = process.env.STUDIO || '/Applications/DevEco-Studio.app/Contents'
const WebSocket = createRequire(import.meta.url)(join(studio, 'tools/hvigor/hvigor/node_modules/ws'))
const [target,pid,dir] = process.argv.slice(2)
assert(/^\d+$/.test(pid) && dir, 'expected HDC target, PID and compiler debug directory')
const shell = cmd => execFileSync('hdc',['-t',target,'shell',cmd],{encoding:'utf8',timeout:6000}).trim()
const maps = JSON.parse(readFileSync(join(dir,'sourceMaps.json')))
const key = Object.keys(maps).find(k=>k.endsWith('/pages/Index.ts'))
const map = new SourceMap(maps[key])
const ts = readFileSync(join(dir,'entry/src/main/ets/pages/Index.ts'),'utf8').split('\n')
const line = ts.findIndex(s=>s.includes('this.taps++'))
const source = map.findEntry(line,ts[line].indexOf('this.taps'))
assert(source.originalSource.endsWith('Index.ets'))
const ets = readFileSync(new URL('app/entry/src/main/ets/pages/Index.ets',import.meta.url),'utf8')
assert(ets.split('\n')[source.originalLine].includes('this.taps++'))
console.log('Index.ets',source.originalLine+1,'Index.ts',line+1)
const profilePath=process.env.CPU_PROFILE
const sockets=[]
function connect(port) {
 return new Promise((resolve,reject)=>{
  const s=new WebSocket('ws://127.0.0.1:'+port)
  sockets.push(s)
  s.on('open',()=>resolve(s))
  s.on('error',reject)
 })
}
let next=0
const pending=new Map()
const alarm=setTimeout(()=>{console.error('Debugger timeout');process.exit(2)},24000)
async function run() {
 const control=await connect(19280)
 const instance=new Promise(resolve=>control.once('message',data=>resolve(JSON.parse(data))))
 control.send(JSON.stringify({type:'connected'}))
 const main=await instance
 assert(main.type==='addInstance' && main.instanceId===0 && main.tid===Number(pid))
 const debug=await connect(19281)
 function call(method,params={}) {
  return new Promise((resolve,reject)=>{
   const id=++next
   pending.set(id,{resolve,reject})
   debug.send(JSON.stringify({id,method,params}))
  })
 }
 let indexId, bound=false, clicked=false, failed=false
 let done,fail
 const hit=new Promise((resolve,reject)=>{done=resolve;fail=reject})
 debug.on('message',async data=>{
  try {
   const {id,result,error,method,params}=JSON.parse(data)
   if(id) {
    const task=pending.get(id)
    pending.delete(id)
    if(error) task.reject(new Error(JSON.stringify(error)))
    else task.resolve(result)
    return
   }
   if(method==='Debugger.scriptParsed' && params.url.endsWith('/pages/Index.ts')) {
    indexId=params.scriptId
    const result=await call('Debugger.setBreakpointByUrl',{url:params.url,lineNumber:line,columnNumber:0})
    console.log('bound',JSON.stringify(result))
    assert(result.locations?.some(loc=>loc.lineNumber===line))
    bound=true
   }
   if(method==='Debugger.paused') {
    const loc=params.callFrames[0].location
    console.log('paused',params.reason,JSON.stringify(loc),JSON.stringify(params.hitBreakpoints))
    if(clicked && loc.scriptId===indexId && loc.lineNumber===line) {
     assert(params.hitBreakpoints?.length)
     await call('Debugger.resume')
     done()
    } else await call('Debugger.resume')
   }
  } catch(e) {failed=true;fail(e)}
 })
 await call('Runtime.enable')
 await call('Debugger.enable')
 await call('Runtime.runIfWaitingForDebugger')
 function assertFocus() {
  const windows=shell('hidumper -s WindowManagerService -a "-a"')
  const focus=windows.match(/Focus window:\s*(\d+)/)?.[1]
  assert(focus && windows.split('\n').some(s=>s.includes('devprobe0') && s.trim().split(/\s+/).slice(2,4).join(':')===pid+':'+focus))
 }
 async function click() {
  for(let i=0; i<50 && !bound; ++i) await sleep(100)
  assert(bound,'no breakpoint')
  await sleep(1000)
  assertFocus()
  if(failed) return
  clicked=true
  shell('uitest uiInput click 540 1667')
  await hit
  await sleep(500)
  const log=shell('hilog -x -P '+pid+' -T DevProbe')
  assert(log.includes('tap=1'),'missing click after resume')
  console.log('resumed tap=1')
  if(profilePath) {
   await call('Debugger.disable')
   assertFocus()
   shell('uitest uiInput click 540 1667')
   for(let i=0;i<30;i++) {
    if(shell('hilog -x -P '+pid+' -T DevProbe').includes('cpu done 71743')) break
    await sleep(150)
   }
   const status=shell('hilog -x -P '+pid+' -T DevProbe')
   assert(status.includes('tap=2') && status.includes('cpu done 71743'),'missing workload')
   console.log('cpu done 71743')
   assert.equal(shell('pidof org.panther.devprobe'),pid)
  }
 }
 await Promise.all([click(),hit])
}
try {await run()} finally {clearTimeout(alarm);for(const socket of sockets) socket.close()}
