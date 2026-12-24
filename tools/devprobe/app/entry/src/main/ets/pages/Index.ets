import { TouchPad } from './TouchPad'
import window from '@ohos.window'
import vibrator from '@ohos.vibrator'
import type webview from '@ohos.web.webview'
import sensor from '@ohos.sensor'
import hilog from '@ohos.hilog'

// Bounded, repeatable ArkTS work for the optional main-thread CPU profile.
function profileBatch(seed: number, count: number): number {
  let value = seed
  for (let i = 0; i < count; i++) {
    value = (value * 17 + i) % 1000003
  }
  return value
}

async function profileSlices(protocol: boolean): Promise<void> {
  try {
    const module = await import('@ohos.hidebug')
    let value = 1
    if (!protocol) { module.default.startJsCpuProfiling('devprobe') }
    try {
      for (let i = 0; i < (protocol ? 8 : 32); i++) {
        value = profileBatch(value, protocol ? 20000 : 200000)
        await new Promise<void>((resolve) => { setTimeout(resolve, 8) })
      }
    } finally {
      if (!protocol) { module.default.stopJsCpuProfiling() }
    }
    hilog.info(0x1200, 'DevProbe', 'cpu done %{public}d', value)
  } catch (err) {
    hilog.error(0x1200, 'DevProbe', 'cpu failed %{public}s', JSON.stringify(err))
  }
}

@Entry
@Component
struct Index {
  private browser?: webview.WebviewController
  @State opening: boolean = false
  @State pad: boolean = false
  @State web: boolean = false
  @State wide: boolean = false
  private turn: number = 0
  @State taps: number = 0

  @State phase: number = 0
  @State running: boolean = false

  @State gyroStatus: string = 'Gyroscope · 6 s'
  @State sampling: boolean = false
  private timer: number = -1
  private count: number = 0
  private errors: number = 0
  private first: number = 0
  private last: number = 0
  private low: number = Infinity
  private high: number = -Infinity

  private receive = (data: sensor.GyroscopeResponse): void => {
    if (!Number.isFinite(data.x) || !Number.isFinite(data.y) || !Number.isFinite(data.z) ||
      data.timestamp <= this.last) {
      this.errors++
      return
    }
    if (this.count === 0) {
      this.first = data.timestamp
    }
    this.count++
    this.last = data.timestamp
    this.low = Math.min(this.low, data.x)
    this.high = Math.max(this.high, data.x)
  }

  private stopGyro(): void {
    if (!this.sampling) {
      return
    }
    clearTimeout(this.timer)
    try {
      sensor.off(sensor.SensorId.GYROSCOPE, this.receive)
      const span = (this.last - this.first) / 1000000
      const range = this.high - this.low
      this.gyroStatus = 'Gyro · ' + this.count + ' samples'
      hilog.info(0x1200, 'DevProbe', 'gyro stopped count=%{public}d errors=%{public}d spanMs=%{public}s rangeX=%{public}s',
        this.count, this.errors, span.toFixed(2), range.toFixed(6))
      this.sampling = false
    } catch (err) {
      this.gyroStatus = 'Stop failed · retry'
      hilog.error(0x1200, 'DevProbe', 'gyro stop failed')
    }
  }

  aboutToDisappear(): void {
    this.stopGyro()
  }

  onPageHide(): void {
    this.stopGyro()
  }

  private gyro(): void {
    if (this.sampling) {
      this.stopGyro()
      return
    }
    this.count = this.errors = this.first = this.last = 0
    this.low = Infinity
    this.high = -Infinity
    try {
      sensor.on(sensor.SensorId.GYROSCOPE, this.receive, { interval: 50000000 })
      this.gyroStatus = 'Sampling · stop'
      this.sampling = true
      this.timer = setTimeout(() => this.stopGyro(), 6000)
      hilog.info(0x1200, 'DevProbe', 'gyro start')
    } catch (err) {
      this.gyroStatus = 'Subscribe failed · retry'
      hilog.error(0x1200, 'DevProbe', 'gyro subscribe failed')
    }
  }

  private async cancelPulse(): Promise<void> {
    hilog.info(0x1200, 'DevProbe', 'pulse request 800 ms')
    try {
      await vibrator.startVibration({ type: 'time', duration: 800 }, { usage: 'touch' })
      setTimeout(async () => {
        try {
          await vibrator.stopVibration()
          hilog.info(0x1200, 'DevProbe', 'pulse cancelled')
        } catch (err) {
          hilog.error(0x1200, 'DevProbe', 'pulse stop error %{public}s', JSON.stringify(err))
        }
      }, 160)
    } catch (err) {
      hilog.error(0x1200, 'DevProbe', 'pulse error %{public}s', JSON.stringify(err))
    }
  }

  private async pulse(): Promise<void> {
    hilog.info(0x1200, 'DevProbe', 'pulse request 160 ms')
    try {
      await vibrator.startVibration({ type: 'time', duration: 160 }, { usage: 'touch' })
      hilog.info(0x1200, 'DevProbe', 'pulse accepted')
    } catch (err) {
      hilog.error(0x1200, 'DevProbe', 'pulse error %{public}s', JSON.stringify(err))
    }
  }

  private async rotateWindow(): Promise<void> {
    const modes: window.Orientation[] = [window.Orientation.LANDSCAPE, window.Orientation.PORTRAIT_INVERTED,
      window.Orientation.LANDSCAPE_INVERTED, window.Orientation.PORTRAIT]
    const context = this.getUIContext().getHostContext()
    if (!context) {
      return
    }
    try {
      const win = await window.getLastWindow(context)
      await win.setPreferredOrientation(modes[this.turn])
      hilog.info(0x1200, 'DevProbe', 'requested orientation=%{public}d', modes[this.turn])
      this.turn = (this.turn + 1) % modes.length
    } catch (err) {
      hilog.error(0x1200, 'DevProbe', 'rotation error %{public}s', JSON.stringify(err))
    }
  }

  private sweep(): void {
    if (this.running) {
      return
    }
    this.running = true
    hilog.info(0x1200, 'DevProbe', 'sweep start')
    this.getUIContext().animateTo({
      duration: 10000,
      curve: Curve.Linear,
      onFinish: () => {
        this.running = false
        hilog.info(0x1200, 'DevProbe', 'sweep complete')
      }
    }, () => {
      this.phase = this.phase === 0 ? 3600 : 0
    })
  }

  private async toggleWeb(): Promise<void> {
    if (this.opening) {
      return
    }
    if (this.browser) {
      this.web = !this.web
      return
    }
    this.opening = true
    try {
      const module = await import('@ohos.web.webview')
      this.browser = new module.default.WebviewController()
      this.web = true
    } catch (err) {
      hilog.error(0x1200, 'DevProbe', 'WebGL controller failed')
    } finally {
      this.opening = false
    }
  }

  build() {
    if (this.pad) {
      TouchPad({ visiblePad: $pad })
    } else {
      this.mainPage()
    }
  }

  @Builder
  mainPage() {
    Column({ space: this.wide ? 12 : 26 }) {
      Row({ space: 16 }) {
        Text('DevProbe · Vibrate').fontSize(21).fontColor('#F2FAFF')
          .id('probePulse').onClick(() => { this.pulse() })
        Text('Cancel test').fontSize(18).fontColor('#7AEBCD')
          .id('probeCancel').onClick(() => { this.cancelPulse() })
      }.height(29).visibility(this.wide ? Visibility.None : Visibility.Visible)
      if (this.web && this.browser) {
        Web({ src: $rawfile('webgl.html'), controller: this.browser })
          .width('100%').height(128)
          .onConsole((event) => {
            const msg = event?.message.getMessage() ?? ''
            if (msg.startsWith('DevProbeGL ')) {
              hilog.info(0x1200, 'DevProbe', '%{public}s', msg)
            }
            return false
          })
      } else {
        Stack() {
          Row() {
            Circle().width(18).height(18).fill('#7AEBCD')
          }.width(128).height(128).rotate({ angle: this.phase })
          if (!this.running) {
            Text('Touch pad').fontSize(16).fontColor('#F2FAFF').id('probeOpenPad')
              .onClick(() => { this.pad = true })
          }
        }.width(128).height(128)
      }
      Stack() {
        Button(this.web ? 'Close WebGL' : 'WebGL').id('probeWeb')
          .enabled(!this.running && !this.opening).onClick(() => { this.toggleWeb() })
        Button('Rotate').id('probeRotate').fontSize(14).width(84)
          .align(Alignment.Center).position({ right: 8, y: 0 })
          .enabled(!this.running).onClick(() => { this.rotateWindow() })
      }.width('100%').height(40)
      Button('10 s · Motion test').id('probeMotion')
        .visibility(this.wide ? Visibility.None : Visibility.Visible)
        .enabled(!this.running && !this.web && !this.opening).onClick(() => this.sweep())
      Button('Input test · ' + this.taps).id('probeTap').backgroundColor('#7AEBCD')
        .fontColor('#102638').onClick(() => {
          this.taps++
          if (this.taps === 2 && AppStorage.get<boolean>('cpuProbe') === true) {
            profileSlices(false)
          } else if (this.taps === 1 && AppStorage.get<boolean>('pausedCpu') === true) {
            profileSlices(true)
          }
          if (this.web && this.browser) {
            this.browser.runJavaScript('window.verifyResume(' + this.taps + ')').catch(() => {
              hilog.error(0x1200, 'DevProbe', 'resume script failed')
            })
          }
          hilog.info(0x1200, 'DevProbe', 'tap=%{public}d', this.taps)
        })
      Button(this.gyroStatus).id('probeGyro')
        .visibility(this.wide ? Visibility.None : Visibility.Visible).onClick(() => this.gyro())
    }.width('100%').height('100%').justifyContent(FlexAlign.Center)
      .backgroundColor('#102638')
      .onAreaChange((_old: Area, area: Area) => {
        this.wide = Number(area.width) > Number(area.height)
        hilog.info(0x1200, 'DevProbe', 'area %{public}d x %{public}d', Number(area.width), Number(area.height))
      })
      .onAppear(() => hilog.info(0x1200, 'DevProbe', 'page ready'))
  }
}
