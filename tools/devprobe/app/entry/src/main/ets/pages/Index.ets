import vibrator from '@ohos.vibrator'
import webview from '@ohos.web.webview'
import sensor from '@ohos.sensor'
import hilog from '@ohos.hilog'

@Entry
@Component
struct Index {
  private browser: webview.WebviewController = new webview.WebviewController()
  @State web: boolean = false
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

  build() {
    Column({ space: 26 }) {
      Row({ space: 16 }) {
        Text('DevProbe · Vibrate').fontSize(21).fontColor('#F2FAFF')
          .id('probePulse').onClick(() => { this.pulse() })
        Text('Cancel test').fontSize(18).fontColor('#7AEBCD')
          .id('probeCancel').onClick(() => { this.cancelPulse() })
      }.height(29)
      if (this.web) {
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
        Row() {
          Circle().width(18).height(18).fill('#7AEBCD')
        }.width(128).height(128).rotate({ angle: this.phase })
      }
      Button(this.web ? 'Close WebGL' : 'WebGL').id('probeWeb')
        .enabled(!this.running).onClick(() => { this.web = !this.web })
      Button('10 s · Motion test').id('probeMotion')
        .enabled(!this.running && !this.web).onClick(() => this.sweep())
      Button('Input test · ' + this.taps).id('probeTap').backgroundColor('#7AEBCD')
        .fontColor('#102638').onClick(() => {
          this.taps++
          hilog.info(0x1200, 'DevProbe', 'tap=%{public}d', this.taps)
        })
      Button(this.gyroStatus).id('probeGyro').onClick(() => this.gyro())
    }.width('100%').height('100%').justifyContent(FlexAlign.Center)
      .backgroundColor('#102638')
      .onAppear(() => hilog.info(0x1200, 'DevProbe', 'page ready'))
  }
}
