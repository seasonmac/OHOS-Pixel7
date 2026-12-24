"""Use only in the temporary full project copy created by ohbili-build.sh."""
import json
import os
from pathlib import Path
import shutil
import sys

root, clip = map(Path, sys.argv[1:])
if root.resolve().parent != Path('/private/tmp') or not root.name.startswith('ohbili-fit.'):
    raise ValueError('expected temporary project')
main = root/'entry/src/main'
app = root/'AppScope/app.json5'
data = json.loads(app.read_text())
if data['app']['bundleName'] != 'com.wathinst.ohbili.secondaryrender':
    raise ValueError('unexpected player')
data['app']['bundleName'] = 'org.panther.devprobe'
app.write_text(json.dumps(data))
module = main/'module.json5'
data = json.loads(module.read_text())
probe = Path(__file__).resolve().parents[1]/'devprobe/app/entry/src/main/module.json5'
data['module']['requestPermissions'] = json.loads(probe.read_text())['module']['requestPermissions']
loopback = os.environ.get('IJK_LOOPBACK') == '1'
if loopback:
    data['module']['requestPermissions'] = [{'name': 'ohos.permission.INTERNET'}]
module.write_text(json.dumps(data))
(main/'resources/rawfile').mkdir(exist_ok=True)
shutil.copyfile(clip, main/'resources/rawfile/avc.mp4')
(main/'resources/base/profile/main_pages.json').write_text('{"src":["pages/LocalVideo"]}')
(main/'ets/entryability/EntryAbility.ets').write_text("""import UIAbility from '@ohos.app.ability.UIAbility'
import window from '@ohos.window'
import fs from '@ohos.file.fs'

export default class EntryAbility extends UIAbility {
  async onWindowStageCreate(stage: window.WindowStage): Promise<void> {
    globalThis.windowStage = stage
    globalThis.appContext = this.context
    globalThis.resourceMana = this.context.resourceManager
    globalThis.filesDir = this.context.filesDir
    const bytes = await this.context.resourceManager.getRawFileContent('avc.mp4')
    const f = fs.openSync(this.context.filesDir + '/clip.mp4',
      fs.OpenMode.CREATE | fs.OpenMode.WRITE_ONLY | fs.OpenMode.TRUNC)
    try {
      if (fs.writeSync(f.fd, bytes.buffer) !== bytes.byteLength) {
        throw new Error('short clip')
      }
    } finally {
      fs.closeSync(f)
    }
    const w = stage.getMainWindowSync()
    await w.setWindowLayoutFullScreen(true)
    await w.setWindowKeepScreenOn(true)
    await stage.loadContent('pages/LocalVideo')
  }
}
""")
(main/'ets/pages/LocalVideo.ets').write_text("""import { PlayerView } from '../view/video/Player'
import window from '@ohos.window'
@Entry
@Component
struct LocalVideo {
  @StorageLink('isPortrait') isPortrait: boolean = true
  @State pageState: string = ''
  private timer: number = -1
  aboutToAppear() {
    this.timer = setTimeout(() => {
      this.isPortrait = false
      const stage = globalThis.windowStage as window.WindowStage
      stage.getMainWindowSync().setPreferredOrientation(window.Orientation.LANDSCAPE)
    }, 4000)
  }
  aboutToDisappear() {
    clearTimeout(this.timer)
    this.pageState = 'aboutToDisappear'
  }
  build() {
    Column() {
      PlayerView({ cid: 0, bvid: 'offline', pageState: $pageState })
    }.width('100%').height('100%').backgroundColor(Color.Black)
  }
}
""")
p = main/'ets/view/video/Player.ets'
s = p.read_text()
anchor = '              if (this.cid == 0) {'
a = s.index(anchor)
b = s.index('            });', a)
s = s[:a] + """              this.mPlayUrl = globalThis.filesDir + '/clip.mp4';
              this.initPlay(this.mPlayUrl);
""" + s[b:]
s = s.replace('        if (total > 0) {', """        console.info('LocalIJK position=' + current + ' total=' + total);
        if (total > 0) {""")
if os.getenv('IJK_CLOCK') == '1':
    import hashlib
    if loopback or hashlib.sha256(clip.read_bytes()).hexdigest() != 'f4b21846f7b5afd11901adea93df6b4a198c32aee39d467c6f81ffd5e7b83fde':
        raise ValueError('expected pinned local silent A/V clock clip')
    ijk = main/'ets/player/IjkPlayer.ets'
    js = "import systemDateTime from '@ohos.systemDateTime';\n" + ijk.read_text()
    if os.getenv('IJK_CLOCK_DEBUG') == '1':
        js = js.replace('mIjkMediaPlayer.setDebug(false);', 'mIjkMediaPlayer.setDebug(true);')
    anchor = '    let position: number = mIjkMediaPlayer.getCurrentPosition();'
    if js.count(anchor) != 1:
        raise ValueError('missing position callback')
    ijk.write_text(js.replace(anchor, """    const before = systemDateTime.getUptime(systemDateTime.TimeType.ACTIVE);
""" + anchor + """
    const after = systemDateTime.getUptime(systemDateTime.TimeType.ACTIVE);
    console.info('LocalIJK tick=' + before + ' end=' + after + ' ms=' + position +
      ' audio=' + mIjkMediaPlayer.getAudioCachedDuration() + ' packets=' +
      mIjkMediaPlayer.getAudioCachedPackets() + ' aac=' +
      JSON.stringify(mIjkMediaPlayer.getMediaInfo()).toLowerCase().includes('aac'));"""))
    s = s.replace('thisClass.mState = status;', "thisClass.mState = status; console.info('LocalIJK state=' + status);")
if loopback:
    s = s.replace("globalThis.filesDir + '/clip.mp4'", "'http://127.0.0.1:38137/clip.mp4'")
    if s.count('http://127.0.0.1:38137/clip.mp4') != 1:
        raise ValueError('loopback source not set')
if os.getenv("IJK_SEEK") == "1" and (loopback or os.getenv("IJK_CLOCK") == "1"):
    anchor = '      onTimeUpdate(current: number, total: number): void {'
    if s.count(anchor) != 1:
        raise ValueError('seek callback missing')
    s = s.replace(anchor, """      private requested: boolean = false
""" + anchor + """
        if (!this.requested && current >= 11000) {
          this.requested = true;
          console.info('LocalIJK seek=2000');
          thisClass.player.seekTo(2000);
        }""")
if loopback:
    ijk = main/'ets/player/IjkPlayer.ets'
    js = ijk.read_text()
    js = js.replace('      onInfo(what: number, extra: number) {', '''      onInfo(what: number, extra: number) {
        console.info('LocalIJK info=' + what);
''').replace('    let duration: number = mIjkMediaPlayer.getDuration();', '''    let duration: number = mIjkMediaPlayer.getDuration();
    console.info('LocalIJK clock=' + position + ' packets=' + mIjkMediaPlayer.getVideoCachedPackets() + ' cached=' + mIjkMediaPlayer.getVideoCachedDuration() + ' rx=' + mIjkMediaPlayer.getTrafficStatisticByteCount());''')
    ijk.write_text(js)
    s = s.replace('thisClass.mState = status;', "thisClass.mState = status; console.info('LocalIJK state=' + status);")
p.write_text(s)
# The bundled danmaku library requests network access even with no comments.
# Restrict the disposable copy to the normal DevProbe manifest.
dep = (root/'oh_modules/@ohos/danmakuflamemaster/src/main/module.json').resolve()
dep.relative_to(root.resolve())
data = json.loads(dep.read_text())
if data['module'].pop('requestPermissions', []) != [{'name': 'ohos.permission.INTERNET'}]:
    raise ValueError('unexpected danmaku permissions')
dep.write_text(json.dumps(data))
