import UIAbility from '@ohos.app.ability.UIAbility'
import Want from '@ohos.app.ability.Want'
import window from '@ohos.window'
import hilog from '@ohos.hilog'

export default class EntryAbility extends UIAbility {
  private page: string = 'pages/Index'

  onCreate(want: Want): void {
    if (want.parameters?.probe === 'kitStream') {
      AppStorage.setOrCreate<boolean>('kitStream', true)
    } else if (want.parameters?.probe === 'kitLive') {
      AppStorage.setOrCreate<boolean>('kitLive', true)
    } else if (want.parameters?.probe === 'kitDisplay') {
      AppStorage.setOrCreate<boolean>('kitDisplay', true)
    } else if (want.parameters?.probe === 'speakerPause') {
      AppStorage.setOrCreate<boolean>('pauseBeforeStop', true)
    } else if (want.parameters?.probe === 'cpu') {
      AppStorage.setOrCreate<boolean>('cpuProbe', true)
    } else if (want.parameters?.probe === 'pausedCpu') {
      AppStorage.setOrCreate<boolean>('pausedCpu', true)
    } else if (want.parameters?.probe === 'optical' || want.parameters?.probe === 'strips' ||
      want.parameters?.probe === 'mask' || want.parameters?.probe === 'edges' ||
      want.parameters?.probe === 'bias' || want.parameters?.probe === 'rgb' ||
      want.parameters?.probe === 'mix' || want.parameters?.probe === 'scene') {
      AppStorage.setOrCreate<string>('lightPattern', String(want.parameters?.probe))
      AppStorage.setOrCreate<string>('lightLevel', String(want.parameters?.level))
      this.page = 'pages/Optical'
    } else if (want.parameters?.probe === 'present') {
      const format = want.parameters?.pixelFormat
      AppStorage.setOrCreate<string>('vkFormat', typeof format === 'string' ? format : '37')
      this.page = 'pages/Present'
    } else if (want.parameters?.probe === 'video') {
      this.page = 'pages/Playback'
    }
  }

  private trace(event: string): void {
    if (this.page === 'pages/Playback') {
      hilog.info(0x1200, 'DevLife', '%{public}s', event)
    }
  }

  onNewWant(want: Want): void {
    this.trace('want')
  }

  onForeground(): void {
    this.trace('foreground')
  }

  onBackground(): void {
    this.trace('background')
  }

  onWindowStageCreate(stage: window.WindowStage): void {
    if (this.page === 'pages/Playback') {
      stage.on('windowStageEvent', (event: window.WindowStageEventType) => {
        this.trace('stage=' + event.toString())
      })
    }
    stage.loadContent(this.page, (err) => {
      hilog.info(0x1200, 'DevProbe', 'load status=%{public}d', err.code || 0)
    })
  }
}
