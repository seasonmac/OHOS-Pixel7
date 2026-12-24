import { MIX, colorBias } from './ColorBias'
import { RECTANGLES } from './LightBias'
import sensor from '@ohos.sensor'
import hilog from '@ohos.hilog'

// Single-channel ramps followed by four unseen mixtures and a final white/black check.
const SWATCHES: string[] = [
  '#000000', '#FFFFFF',
  '#400000', '#800000', '#C00000', '#FF0000',
  '#004000', '#008000', '#00C000', '#00FF00',
  '#000040', '#000080', '#0000C0', '#0000FF',
  '#808080', '#F38930', '#26BFDB', '#CA52D6',
  '#FFFFFF', '#000000'
]

@Entry
@Component
struct Optical {
  @State phase: number = 0
  private pattern: string = AppStorage.get<string>('lightPattern') ?? 'optical'
  private level: string = AppStorage.get<string>('lightLevel') ?? ''
  private strips: boolean = this.pattern !== 'optical'
  private timer: number = -1
  private active: boolean = false
  private start: number = 0

  private light = (data: sensor.LightResponse): void => {
    if (this.pattern === 'mix' && this.phase < 20) {
      const estimate = colorBias(this.level, MIX[this.phase])
      hilog.info(0x1200, 'DevProbe', 'opt mix %{public}s %{public}s %{public}s',
        data.timestamp.toString(), estimate.toFixed(5), (data.intensity - estimate).toFixed(5))
    }
    if (this.pattern === 'bias' && this.phase < 20) {
      let bias = this.phase === 1 || this.phase === 18 ? 89.5 : 0
      if (this.phase >= 2 && this.phase < 18) {
        bias = RECTANGLES[(this.phase - 2) % 8].bias(this.phase >= 10)
      }
      hilog.info(0x1200, 'DevProbe', 'opt bias %{public}s %{public}s %{public}s',
        data.timestamp.toString(), bias.toFixed(5), (data.intensity - bias).toFixed(5))
    }
    hilog.info(0x1200, 'DevProbe', 'opt light %{public}d %{public}d %{public}s %{public}s',
      this.phase, Date.now() - this.start, data.timestamp.toString(), data.intensity.toFixed(5))
  }

  private near = (data: sensor.ProximityResponse): void => {
    hilog.info(0x1200, 'DevProbe', 'opt proximity %{public}s %{public}s',
      data.timestamp.toString(), data.distance.toString())
  }

  aboutToAppear(): void {
    if (this.strips) {
      hilog.info(0x1200, 'DevProbe', 'opt pattern %{public}s', this.pattern)
    }
    if (this.pattern === 'rgb') {
      hilog.info(0x1200, 'DevProbe', 'opt colors %{public}s', SWATCHES.join(','))
    }
    if (this.pattern === 'mix') {
      hilog.info(0x1200, 'DevProbe', 'opt colors %{public}s', MIX.join(','))
    }
    this.active = true
    this.start = Date.now()
    try {
      sensor.on(sensor.SensorId.AMBIENT_LIGHT, this.light, { interval: 100000000 })
      sensor.on(sensor.SensorId.PROXIMITY, this.near, { interval: 100000000 })
      this.timer = setInterval(() => {
        this.phase++
        this.start = Date.now()
        if (this.phase === (this.strips ? 20 : 4)) {
          this.stop()
        }
      }, this.strips ? 2500 : 4000)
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

  private patchWidth(phase: number): number {
    return [25, 12.5, 6.25, 3.125][Math.floor((phase - 2) / 2) % 4]
  }

  private edgeWidth(phase: number): string {
    return [42, 45, 47, 48, 49, 50, 52, 55][phase - 2].toString() + '%'
  }

  build() {
    Stack() {
      if (this.pattern === 'scene') {
        if (this.phase >= 2 && this.phase < 18) {
          Column({ space: 8 }) {
            Row() {
              Text('Library').fontSize(19).fontWeight(FontWeight.Bold).fontColor(MIX[17 - this.phase % 16])
              Blank()
              Button('View ' + (this.phase - 1)).backgroundColor(MIX[(this.phase + 7) % 16 + 2])
            }.width('92%').height('9%')
            ForEach([0, 1, 2, 3, 4, 5], (i: number) => {
              Row({ space: 14 }) {
                Column().width('20%').height('76%').borderRadius(8).backgroundColor(MIX[i + 9])
                Text('Sample ' + (i + 1)).fontSize(18).fontColor('#101820')
              }.width('92%').height('12%').borderRadius(12).padding(6)
                .backgroundColor(MIX[(this.phase + i + 2) % 16 + 2])
            })
          }.width('100%').height('100%').backgroundColor(MIX[this.phase])
        }
      } else if (this.pattern === 'mix') {
        Column().width('100%').height('100%').backgroundColor(MIX[this.phase % 20])
      } else if (this.pattern === 'rgb') {
        Column().width('100%').height('100%').backgroundColor(SWATCHES[this.phase % 20])
      } else if (this.strips) {
        if (this.pattern === 'bias' && this.phase >= 2 && this.phase < 18) {
          Column().width(RECTANGLES[(this.phase - 2) % 8].width.toString() + '%')
            .height(RECTANGLES[(this.phase - 2) % 8].height.toString() + '%')
            .backgroundColor(this.phase < 10 ? Color.White : Color.Black)
            .position({ x: RECTANGLES[(this.phase - 2) % 8].x.toString() + '%',
              y: RECTANGLES[(this.phase - 2) % 8].y.toString() + '%' })
        } else if (this.pattern === 'edges' && this.phase >= 2 && this.phase < 10) {
          Column().width(this.edgeWidth(this.phase)).height('12.5%').backgroundColor(Color.White)
            .position({ x: 0, y: 0 })
        } else if (this.pattern === 'edges' && this.phase >= 10 && this.phase < 18) {
          Column().width('100%').height((this.phase - 9).toString() + '%').backgroundColor(Color.White)
            .position({ x: 0, y: 0 })
        } else if (this.pattern === 'mask' && this.phase >= 2 && this.phase < 18) {
          Column().width(this.patchWidth(this.phase).toString() + '%').height('12.5%')
            .backgroundColor(Color.Black)
            .position({ x: this.phase % 2 === 0 ?
              (49 - this.patchWidth(this.phase) / 2).toString() + '%' : '0%', y: 0 })
        } else if (this.phase >= 2 && this.phase < 10) {
          Column().width('12.5%').height('100%').backgroundColor(Color.White)
            .position({ x: ((this.phase - 2) * 12.5).toString() + '%', y: 0 })
        } else if (this.phase >= 10 && this.phase < 18) {
          Column().width('100%').height('12.5%').backgroundColor(Color.White)
            .position({ x: 0, y: ((this.phase - 10) * 12.5).toString() + '%' })
        }
      } else {
        Column() {
          Text(this.active && this.phase < 4 ? 'Optical ' + this.phase : 'Optical stopped')
            .fontSize(16).fontColor('#808080').margin({ bottom: 50 })
        }.width('100%').height('100%').justifyContent(FlexAlign.End)
        .backgroundColor(this.phase % 2 === 0 ? Color.Black : Color.White)
      }
    }.width('100%').height('100%')
    .onAreaChange((_old: Area, area: Area) => {
      if (this.pattern === 'scene') {
        hilog.info(0x1200, 'DevProbe', 'opt area %{public}d %{public}d %{public}d',
          Math.round(vp2px(Number(area.globalPosition.y))), Math.round(vp2px(Number(area.width))),
          Math.round(vp2px(Number(area.height))))
      }
    })
    .backgroundColor(this.phase === 1 || this.phase === 18 ||
      (this.pattern === 'bias' && this.phase >= 10 && this.phase < 18) ||
      (this.pattern === 'mask' && this.phase > 1 && this.phase < 18) ? Color.White : Color.Black)
  }
}
