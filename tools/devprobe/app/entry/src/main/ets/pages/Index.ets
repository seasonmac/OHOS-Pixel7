import hilog from '@ohos.hilog'

@Entry
@Component
struct Index {
  @State taps: number = 0

  @State phase: number = 0
  @State running: boolean = false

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
      Text('Pixel 7 · DevProbe').fontSize(25).fontColor('#F2FAFF')
      Row() {
        Circle().width(18).height(18).fill('#7AEBCD')
      }.width(128).height(128).rotate({ angle: this.phase })
      Button('10 s · Motion test').id('probeMotion')
        .enabled(!this.running).onClick(() => this.sweep())
      Button('Input test · ' + this.taps).id('probeTap').backgroundColor('#7AEBCD')
        .fontColor('#102638').onClick(() => {
          this.taps++
          hilog.info(0x1200, 'DevProbe', 'tap=%{public}d', this.taps)
        })
    }.width('100%').height('100%').justifyContent(FlexAlign.Center)
      .backgroundColor('#102638')
      .onAppear(() => hilog.info(0x1200, 'DevProbe', 'page ready'))
  }
}
