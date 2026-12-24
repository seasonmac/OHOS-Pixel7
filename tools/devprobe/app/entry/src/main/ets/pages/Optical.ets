import sensor from '@ohos.sensor'
import hilog from '@ohos.hilog'

@Entry
@Component
struct Optical {
  @State phase: number = 0
  private timer: number = -1
  private active: boolean = false
  private start: number = 0

  private light = (data: sensor.LightResponse): void => {
    hilog.info(0x1200, 'DevProbe', 'opt light %{public}d %{public}d %{public}s %{public}s',
      this.phase, Date.now() - this.start, data.timestamp.toString(), data.intensity.toFixed(5))
  }

  private near = (data: sensor.ProximityResponse): void => {
    hilog.info(0x1200, 'DevProbe', 'opt proximity %{public}s %{public}s',
      data.timestamp.toString(), data.distance.toString())
  }

  aboutToAppear(): void {
    this.active = true
    this.start = Date.now()
    try {
      sensor.on(sensor.SensorId.AMBIENT_LIGHT, this.light, { interval: 100000000 })
      sensor.on(sensor.SensorId.PROXIMITY, this.near, { interval: 100000000 })
      this.timer = setInterval(() => {
        this.phase++
        this.start = Date.now()
        if (this.phase === 4) {
          this.stop()
        }
      }, 4000)
    } catch (err) {
      hilog.error(0x1200, 'DevProbe', 'opt subscription failed %{public}s', JSON.stringify(err))
      this.stop()
    }
  }

  private stop(): void {
    if (!this.active) {
      return
    }
    this.active = false
    clearInterval(this.timer)
    try {
      sensor.off(sensor.SensorId.AMBIENT_LIGHT, this.light)
    } finally {
      sensor.off(sensor.SensorId.PROXIMITY, this.near)
    }
    hilog.info(0x1200, 'DevProbe', 'opt stop %{public}d', this.phase)
  }

  onPageHide(): void {
    this.stop()
  }

  aboutToDisappear(): void {
    this.stop()
  }

  build() {
    Column() {
      Text(this.active && this.phase < 4 ? 'Optical ' + this.phase : 'Optical stopped')
        .fontSize(16).fontColor('#808080').margin({ bottom: 50 })
    }.width('100%').height('100%').justifyContent(FlexAlign.End)
    .backgroundColor(this.phase % 2 === 0 ? Color.Black : Color.White)
  }
}
