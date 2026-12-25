// Run against a fresh DevProbe started with aa start -D and two HDC forwards.
import {dispatch} from './dispatch.mjs'
import {createRequire, SourceMap} from 'node:module'
import {readFileSync,writeFileSync} from 'node:fs'
import {execFileSync} from 'node:child_process'
import {join} from 'node:path'
import {setTimeout as sleep} from 'node:timers/promises'
import {waitForFocus} from './focus.mjs'
import assert from 'node:assert/strict'
const studio = process.env.STUDIO || '/Applications/DevEco-Studio.app/Contents'
const WebSocket = createRequire(import.meta.url)(join(studio, 'tools/hvigor/hvigor/node_modules/ws'))
const [target,pid,dir,tmp] = process.argv.slice(2)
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
const pausedProfile=profilePath && process.env.ARK_PAUSED_PROFILE==='1'
const interrupt=process.env.ARK_INTERRUPT_PROFILE==='1'
if(interrupt) assert(pausedProfile)
const checksum=pausedProfile ? 'cpu done 81796' : 'cpu done 71743'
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
 async function checkDispatch(method,requireOwner) {
  const ack=call(method)
  const id=next
  const result=await ack
  const log=shell('hilog -x -P '+pid+' |grep -E "WsServer OnMessage:|ProtocolHandler::SendResponse:"')
  const {socket,responder}=dispatch(log,pid,id,method)
  console.log(method,'id',id,'socket',socket,'response',responder)
  if(requireOwner) assert.equal(responder,pid,'VM thread did not take ownership')
  return result
 }
 let armed=false
 let indexId, bound=false, clicked=false, failed=false
 let done,fail
 let capture=false
 let stopped,stopFail
 const completed=new Promise((resolve,reject)=>{stopped=resolve;stopFail=reject})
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
    if(interrupt) { bound=true; return }
    indexId=params.scriptId
    const result=await call('Debugger.setBreakpointByUrl',{url:params.url,lineNumber:line,columnNumber:0})
    console.log('bound',JSON.stringify(result))
    assert(result.locations?.some(loc=>loc.lineNumber===line))
    bound=true
   }
   if(method==='Debugger.paused') {
    const loc=params.callFrames[0].location
    console.log('paused',params.reason,JSON.stringify(loc),JSON.stringify(params.hitBreakpoints))
    if(interrupt ? armed : clicked && loc.scriptId===indexId && loc.lineNumber===line) {
     armed=false
     if(interrupt) assert.equal(params.hitBreakpoints?.length,0,'unexpected source breakpoint')
     else assert(params.hitBreakpoints?.length)
     if(pausedProfile) {
      // Give WaitForDebugger time to enter its VM-thread command loop.
      await sleep(150)
      if(!capture) {
       if(interrupt) await checkDispatch('Profiler.enable',true)
       else await call('Profiler.enable')
       await call('Profiler.setSamplingInterval',{interval:500})
       if(interrupt) await checkDispatch('Profiler.start',true)
       else await call('Profiler.start')
       capture=true
      } else {
       if(interrupt) await checkDispatch('Profiler.enable',true)
       const {profile}=interrupt ? await checkDispatch('Profiler.stop',true) : await call('Profiler.stop')
       assert(profile?.nodes?.length && profile?.samples?.length,'no protocol samples')
       for(const {callFrame:f} of profile.nodes) {
        if(!f.url?.endsWith('/pages/Index.ts') || f.lineNumber<1) continue
        const entry=map.findEntry(f.lineNumber-1,Math.max(0,f.columnNumber-1))
        if(!entry.originalSource?.endsWith('/pages/Index.ets')) continue
        f.url='entry/src/main/ets/pages/Index.ets'
        f.lineNumber=entry.originalLine+1
        f.columnNumber=entry.originalColumn+1
       }
       console.log('protocol profile',profile.tid,profile.samples.length)
       writeFileSync(join(tmp,'devprobe.json'),JSON.stringify(profile),{flag:'wx',mode:0o600})
       await call('Debugger.resume')
       stopped()
       return
      }
     }
     await call('Debugger.resume')
     done()
    } else await call('Debugger.resume')
   }
  } catch(e) {failed=true;fail(e);if(capture) stopFail(e)}
 })
 await call('Runtime.enable')
 await call('Debugger.enable')
 await call('Runtime.runIfWaitingForDebugger')
 const assertFocus=()=>waitForFocus(pid,()=>shell('hidumper -s WindowManagerService -a "-a"'))
 async function click() {
  for(let i=0; i<50 && !bound; ++i) await sleep(100)
  assert(bound,interrupt ? 'Index script missing' : 'no breakpoint')
  await sleep(1000)
  await assertFocus()
  if(failed) return
  if(process.env.ARK_CHECK_DISPATCH==='1') {
   await checkDispatch('Profiler.enable',false)
  }
  if(interrupt) { armed=true; await call('Debugger.pause') }
  clicked=true
  shell('uitest uiInput click 540 1667')
  await hit
  await sleep(500)
  const log=shell('hilog -x -P '+pid+' -T DevProbe')
  assert(log.includes('tap=1'),'missing click after resume')
  console.log('resumed tap=1')
  if(profilePath) {
   if(!pausedProfile) {
    await call('Debugger.disable')
    await assertFocus()
    shell('uitest uiInput click 540 1667')
   }
   for(let i=0;i<30;i++) {
    if(shell('hilog -x -P '+pid+' -T DevProbe').includes(checksum)) break
    await sleep(150)
   }
   if(pausedProfile) {
    await assertFocus()
    if(interrupt) { armed=true; await call('Debugger.pause') }
    shell('uitest uiInput click 540 1667')
    await completed
    await sleep(400)
   }
   const status=shell('hilog -x -P '+pid+' -T DevProbe')
   assert(status.includes('tap=2') && status.includes(checksum),'missing workload')
   console.log(checksum)
   assert.equal(shell('pidof org.panther.devprobe'),pid)
  }
 }
 await Promise.all([click(),hit])
}
try {await run()} finally {clearTimeout(alarm);for(const socket of sockets) socket.close()}
