import hilog from '@ohos.hilog'
import sensor from '@ohos.sensor'
import window from '@ohos.window'
import display from '@ohos.display'

@Component
export struct TouchPad {
  @Link visiblePad: boolean
  @State status: string = 'Spread, pinch or swipe with three fingers'
  @State gravity: string = 'Gravity inactive'
  @State automatic: boolean = false
  private subscribed: boolean = false
  private previous: number = 0
  private samples: number = 0
  private invalid: number = 0
  private fingers: number = 0
  private moves: number = 0
  private active: Set<number> = new Set<number>()
  private bad: number = 0
  private lastReport: number = 0

  private receive = (sample: sensor.GravityResponse): void => {
    const length = Math.hypot(sample.x, sample.y, sample.z)
    if (!Number.isFinite(length) || length < 8 || length > 12 || sample.timestamp <= this.previous) {
      this.invalid++
      return
    }
    this.previous = sample.timestamp
    this.samples++
    if (sample.timestamp - this.lastReport < 500000000) {
      return
    }
    this.lastReport = sample.timestamp
    const rotation = display.getDefaultDisplaySync().rotation
    this.gravity = sample.x.toFixed(2) + ', ' + sample.y.toFixed(2) + ', ' +
      sample.z.toFixed(2) + '  ·  R' + rotation
    hilog.info(0x1200, 'DevProbe', 'gravity %{public}s', this.gravity)
  }

  private async setAuto(enabled: boolean): Promise<void> {
    const context = this.getUIContext().getHostContext()
    if (!context) {
      return
    }
    try {
      const win = await window.getLastWindow(context)
      if (enabled && !this.subscribed) {
        this.samples = this.invalid = this.previous = this.lastReport = 0
        sensor.on(sensor.SensorId.GRAVITY, this.receive, { interval: 100000000 })
        this.subscribed = true
      }
      await win.setPreferredOrientation(enabled ? window.Orientation.AUTO_ROTATION : window.Orientation.PORTRAIT)
      this.automatic = enabled
      hilog.info(0x1200, 'DevProbe', 'auto rotation %{public}s', enabled ? 'on' : 'off')
    } catch (err) {
      hilog.error(0x1200, 'DevProbe', 'auto error %{public}s', JSON.stringify(err))
    }
    if (!this.automatic) {
      this.stop()
    }
  }

  private stop(): void {
    if (this.subscribed) {
      sensor.off(sensor.SensorId.GRAVITY, this.receive)
      this.subscribed = false
      this.gravity = 'Gravity inactive'
      hilog.info(0x1200, 'DevProbe', 'gravity stopped samples=%{public}d invalid=%{public}d',
        this.samples, this.invalid)
    }
  }

  aboutToDisappear(): void {
    this.stop()
  }

  private observe(event: TouchEvent): void {
    if (event.type === TouchType.Cancel) {
      hilog.warn(0x1200, 'DevProbe', 'pad cancelled')
      this.active.clear()
      return
    }
    if (event.type === TouchType.Down && this.active.size === 0) {
      this.moves = this.fingers = this.bad = 0
    }
    event.changedTouches.forEach((point: TouchObject) => {
      if (event.type === TouchType.Down) {
        if (this.active.has(point.id)) {
          this.bad++
        }
        this.active.add(point.id)
      } else if (event.type === TouchType.Up) {
        if (!this.active.delete(point.id)) {
          this.bad++
        }
      } else if (!this.active.has(point.id)) {
        this.bad++
      }
    })
    this.fingers = Math.max(this.fingers, this.active.size)
    if (event.type === TouchType.Move && this.active.size === this.fingers) {
      this.moves++
    }
    if (event.type === TouchType.Up && this.active.size === 0) {
      hilog.info(0x1200, 'DevProbe', 'pad fingers=%{public}d moves=%{public}d bad=%{public}d',
        this.fingers, this.moves, this.bad)
    }
  }

  build() {
    Column({ space: 10 }) {
      Row({ space: 14 }) {
        Button(this.automatic ? 'Portrait' : 'Auto rotate').id('probeAuto')
          .onClick(() => { this.setAuto(!this.automatic) })
        Button('Done').id('probeDone').onClick(async () => {
          if (this.automatic) {
            await this.setAuto(false)
          }
          this.visiblePad = false
        })
      }
      Text(this.gravity).fontSize(16).fontColor('#7AEBCD')
      Column() {
        Text(this.status).fontColor('#F2FAFF').fontSize(17).textAlign(TextAlign.Center)
      }.id('probePad').width('100%').layoutWeight(1).justifyContent(FlexAlign.Center)
        .backgroundColor('#1C435D').borderRadius(22)
        .onTouch((event: TouchEvent) => { this.observe(event) })
        .gesture(GestureGroup(GestureMode.Exclusive,
          PinchGesture({ fingers: 2, distance: 8 }).onActionEnd((event: GestureEvent) => {
            this.status = 'Pinch × ' + event.scale.toFixed(2)
            hilog.info(0x1200, 'DevProbe', 'pinch scale=%{public}s', event.scale.toFixed(3))
          }),
          PanGesture({ fingers: 3, direction: PanDirection.Vertical, distance: 12 })
            .onActionEnd((event: GestureEvent) => {
              this.status = 'Three fingers · ' + event.offsetY.toFixed(0) + ' vp'
              hilog.info(0x1200, 'DevProbe', 'pan3 dy=%{public}s', event.offsetY.toFixed(1))
            })
        ))
    }.width('100%').height('100%').padding(18).backgroundColor('#102638')
      .onAreaChange((_old: Area, area: Area) => {
        hilog.info(0x1200, 'DevProbe', 'pad area %{public}d x %{public}d', Number(area.width), Number(area.height))
      })
  }
}
