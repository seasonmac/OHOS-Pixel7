import vibrator from '@ohos.vibrator'
import hilog from '@ohos.hilog'

@Entry
@Component
struct Index {
  @State label: string = 'Checking touch presets'
  private active: boolean = false

  onPageShow(): void {
    this.active = true
    this.run()
  }

  onPageHide(): void {
    this.active = false
  }

  private async run(): Promise<void> {
    const names: string[] = ['soft', 'hard', 'sharp', 'panther_unknown']
    for (let i = 0; i < names.length; ++i) {
      if (!this.active) {
        return
      }
      const name = names[i]
      const id = 'haptic.effect.' + name
      try {
        const supported = await vibrator.isSupportEffect(id)
        const info = vibrator.getEffectInfoSync(id)
        hilog.info(0x1200, 'DevPreset', '%{public}s support=%{public}s info=%{public}s',
          name, String(supported), String(info.isEffectSupported))
        if (i < 3 && supported && info.isEffectSupported && this.active) {
          this.label = name
          await vibrator.startVibration({ type: 'preset', effectId: id, count: 1, intensity: 100 }, { usage: 'touch' })
          hilog.info(0x1200, 'DevPreset', '%{public}s accepted', name)
          await new Promise<void>((resolve) => { setTimeout(resolve, 450) })
        }
      } catch (error) {
        hilog.error(0x1200, 'DevPreset', '%{public}s failed %{public}s', name, JSON.stringify(error))
      }
    }
    this.label = 'Preset checks finished'
    hilog.info(0x1200, 'DevPreset', 'finished')
  }

  build() {
    Column() {
      Text(this.label).fontSize(24).fontColor(Color.White)
    }.width('100%').height('100%').backgroundColor('#162535').justifyContent(FlexAlign.Center)
  }
}
