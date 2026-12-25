from pathlib import Path
import tempfile
import shutil
import subprocess
import unittest


@unittest.skipUnless(shutil.which('node'), 'needs Node')
class DevProbeDispatchTest(unittest.TestCase):
    def test_dispatch_identity(self):
        subprocess.run(['node','--input-type=module','-e',r"""
import assert from 'node:assert/strict'
import {dispatch} from './tools/devprobe/dispatch.mjs'
const request='12-25 13:14:42.164 42 55 I Ark: WsServer OnMessage: {"id":9,"method":"Profiler.enable","params":{}}'
const response='12-25 13:14:42.165 42 42 I Ark: [debugger] ProtocolHandler::SendResponse: success'
const check=log=>dispatch(log,'42',9,'Profiler.enable')
const log=request+'\n'+response
assert.deepEqual(check(log),{socket:'55',responder:'42'})
assert.deepEqual(check(log.replace('42 42','42 55')),{socket:'55',responder:'55'})
for(const bad of [request,response,log+ '\n'+log,
  request+'\n'+log.replace('"id":9','"id":10'),log.replace('success','failure'),
  log.replace('42 55','42 42'),log.replace('42 42','41 42'),log.replace('42 55','41 55'),
  log.replace('Profiler.enable','Profiler.start'), log.replace('"id":9','"id":7')]){
  assert.throws(()=>check(bad))
}
"""],check=True)

    def test_conflicting_modes(self):
        with tempfile.TemporaryDirectory() as tmp:
            Path(tmp,'sourceMaps.json').write_text('{}')
            for profile,paused in [('', '0'), ('unused', '1')]:
                result = subprocess.run(['bash','tools/devprobe/debug.sh','offline',tmp],
                                        env={'CPU_PROFILE':profile,'ARK_PAUSED_PROFILE':paused,
                                             'ARK_INTERRUPT_PROFILE':'1'})
                self.assertEqual(result.returncode,2)
