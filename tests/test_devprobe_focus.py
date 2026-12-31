import shutil
import subprocess
import unittest


@unittest.skipUnless(shutil.which('node'), 'needs Node')
class DevProbeFocusTest(unittest.TestCase):
    def test_focus_transition_and_rejection(self):
        subprocess.run(['node', '--input-type=module', '-e', r"""
import assert from 'node:assert/strict'
import {waitForFocus} from './tools/devprobe/focus.mjs'
const ready='devprobe0 0 123 7 1 1 [ 0 0 1080 2400 ]\r\nFocus window: 7\r\n'
let attempts=0
const delay=async ms=>assert.equal(ms,250)
await waitForFocus('123',()=>++attempts===3 ? ready : '',delay)
assert.equal(attempts,3)
for(const bad of ['0 123','123','devprobe0','1080 2400','0 0 1080','window: 7']) {
 attempts=0
 await assert.rejects(waitForFocus('123',()=>{
  ++attempts
  return ready.replace(bad,'99')
 },delay), /fullscreen portrait/)
 assert.equal(attempts,6)
}
"""], check=True, stdout=subprocess.PIPE)
