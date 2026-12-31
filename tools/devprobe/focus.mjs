import {setTimeout as sleep} from 'node:timers/promises'

// The app can report page ready before WindowManager assigns input focus.
export async function waitForFocus(pid, dump, delay=sleep) {
 for(let attempt=1;attempt<=6;attempt++) {
  const windows=dump()
  const focus=windows.match(/^Focus window:[ \t]*(\d+)[ \t]*\r?$/m)?.[1]
  const row=windows.split('\n').find(s=>s.trim().split(/\s+/).slice(0,3).join(':')==='devprobe0:0:'+pid)
  const id=row?.trim().split(/\s+/)[3]
  if(focus && id===focus && /\[\s*0\s+0\s+1080\s+2400\s*\]/.test(row)) return
  console.log('focus check',attempt,focus,id)
  if(attempt<6) await delay(250)
 }
 throw new Error('DevProbe did not acquire fullscreen portrait focus')
}
