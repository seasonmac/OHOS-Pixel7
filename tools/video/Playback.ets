import hilog from '@ohos.hilog'
import window from '@ohos.window'

@Entry
@Component
struct Playback {
  private player: VideoController = new VideoController()
  private previous: number = -1

  private main?: window.Window
  private visible: boolean = false

  private async keep(on: boolean): Promise<void> {
    this.visible = on
    try {
      if (!this.main && on) {
        const context = this.getUIContext().getHostContext()
        if (!context) {
          hilog.error(0x1200, 'DevVideo', 'keep failed missing context')
          return
        }
        this.main = await window.getLastWindow(context)
      }
      if (this.main && this.visible === on) {
        await this.main.setWindowKeepScreenOn(on)
        hilog.info(0x1200, 'DevVideo', 'keep=%{public}s', on.toString())
      }
    } catch (err) {
      hilog.error(0x1200, 'DevVideo', 'keep failed %{public}s', JSON.stringify(err))
    }
  }

  onPageShow(): void {
    hilog.info(0x1200, 'DevLife', 'show')
    this.keep(true)
    if (this.previous >= 0) {
      this.player.start()
    }
  }

  onPageHide(): void {
    hilog.info(0x1200, 'DevLife', 'hide')
    this.player.pause()
    this.keep(false)
  }

  build() {
    Column() {
      Video({ src: $rawfile('avc.mp4'), controller: this.player })
        .width('100%').height('100%').objectFit(ImageFit.Contain)
        .controls(false).muted(true).autoPlay(true).loop(true)
        .onPrepared((event) => hilog.info(0x1200, 'DevVideo', 'duration=%{public}d', event?.duration))
        .onStart(() => hilog.info(0x1200, 'DevVideo', 'started'))
        .onPause(() => hilog.info(0x1200, 'DevVideo', 'paused'))
        .onError(() => hilog.error(0x1200, 'DevVideo', 'playback failed'))
        .onUpdate((event) => {
          if (event && this.previous !== event.time) {
            this.previous = event.time
            hilog.info(0x1200, 'DevVideo', 'position=%{public}d', event.time)
          }
        })
    }.width('100%').height('100%').justifyContent(FlexAlign.Center).backgroundColor(Color.Black)
  }
}
