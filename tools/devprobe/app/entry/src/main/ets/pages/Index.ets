import hilog from '@ohos.hilog'

@Entry
@Component
struct Index {
  @State taps: number = 0

  build() {
    Column({ space: 26 }) {
      Text('Pixel 7 · DevProbe').fontSize(25).fontColor('#F2FAFF')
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
