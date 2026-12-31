import display from '@ohos.display'
import hilog from '@ohos.hilog'

@Entry
@Component
struct Present {
  @StorageProp('vkFormat') format: string = '37'

  aboutToAppear(): void {
    if (['64sdr', '64pq', '64hlg', '64hlgNext', '64hlgAcquire', '64hlg3', '64hlg5'].includes(this.format)) {
      try {
        const screen = display.getDefaultDisplaySync()
        hilog.info(0x1200, 'DevHDR', 'display formats=%{public}s spaces=%{public}s',
          JSON.stringify(screen.hdrFormats), JSON.stringify(screen.colorSpaces))
      } catch {
        hilog.warn(0x1200, 'DevHDR', 'display query failed')
      }
    }
  }

  build() {
    Column() {
      XComponent({ id: 'vkSurface' + this.format, type: XComponentType.SURFACE, libraryname: 'present' })
        .width('100%').height('100%')
    }.width('100%').height('100%').backgroundColor('#303030')
  }
}
