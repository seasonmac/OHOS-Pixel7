import audio from '@ohos.multimedia.audio'
import hilog from '@ohos.hilog'
import abilityAccessCtrl from '@ohos.abilityAccessCtrl'
import common from '@ohos.app.ability.common'
import { BusinessError } from '@ohos.base'

@Entry
@Component
struct Microphone {
  @State allowed: boolean = false
  @State busy: boolean = false
  @State status: string = '未开始'
  private visible: boolean = false
  private cancel: (() => void) | undefined = undefined
  private interrupted: boolean = false
  private index: number = 0

  private check(): boolean {
    try {
      const ctx = this.getUIContext().getHostContext() as common.UIAbilityContext
      const code = abilityAccessCtrl.createAtManager().checkAccessTokenSync(
        ctx.applicationInfo.accessTokenId, 'ohos.permission.MICROPHONE')
      hilog.info(0x1200, 'DevProbe', 'MIC permission=%{public}d', code)
      this.allowed = code === 0
      return this.allowed
    } catch (e) {
      this.allowed = false
      hilog.error(0x1200, 'DevProbe', 'MIC permission error=%{public}d', (e as BusinessError).code)
      return false
    }
  }

  onPageShow(): void {
    this.visible = true
    this.check()
  }

  onPageHide(): void {
    this.visible = false
    this.abort()
  }

  private abort(): void {
    this.interrupted = true
    if (this.cancel) { this.cancel() }
  }

  private async grant(): Promise<void> {
    if (this.busy || !this.visible) { return }
    this.busy = true
    try {
      const ctx = this.getUIContext().getHostContext() as common.UIAbilityContext
      await abilityAccessCtrl.createAtManager().requestPermissionsFromUser(ctx, ['ohos.permission.MICROPHONE'])
      this.status = this.check() ? '已授权，等待手动开始' : '未授权'
    } catch (e) {
      this.status = '授权失败'
      hilog.error(0x1200, 'DevProbe', 'MIC permission error=%{public}d', (e as BusinessError).code)
    } finally {
      this.busy = false
    }
  }

  private async capture(): Promise<void> {
    if (this.busy || !this.visible || !this.check()) { return }
    this.busy = true
    this.interrupted = false
    this.index++
    this.status = '准备中'
    let stream: audio.AudioCapturer | undefined = undefined
    let started = false
    let listening = false
    let calls = 0
    let frames = 0
    let varying = 0
    let peak = 0
    let malformed = 0
    let elapsed = 0
    let failure = false
    const read = (buffer: ArrayBuffer): void => {
      if (!this.visible || this.interrupted) { return }
      if (!buffer.byteLength || buffer.byteLength % 4 !== 0) { malformed++; return }
      const pcm = new Int16Array(buffer)
      calls++
      frames += pcm.length / 2
      let changes = false
      for (let i = 0; i < pcm.length; i++) {
        peak = Math.max(peak, Math.abs(pcm[i]))
        if (i >= 2 && pcm[i] !== pcm[i-2]) { changes = true }
      }
      if (changes) { varying++ }
    }
    try {
      const options: audio.AudioCapturerOptions = {
        streamInfo: {
          samplingRate: audio.AudioSamplingRate.SAMPLE_RATE_48000,
          channels: audio.AudioChannel.CHANNEL_2,
          sampleFormat: audio.AudioSampleFormat.SAMPLE_FORMAT_S16LE,
          encodingType: audio.AudioEncodingType.ENCODING_TYPE_RAW
        },
        capturerInfo: { source: audio.SourceType.SOURCE_TYPE_MIC, capturerFlags: 0 }
      }
      stream = await audio.createAudioCapturer(options)
      if (this.interrupted || !this.visible) { return }
      stream.on('readData', read)
      listening = true
      await stream.start()
      started = true
      if (this.interrupted || !this.visible) { return }
      this.status = '采集中，3 秒后停止'
      hilog.info(0x1200, 'DevProbe', 'MIC start=%{public}d', this.index)
      const begin = Date.now()
      await new Promise<void>((resolve) => {
        const timer = setTimeout(resolve, 3000)
        this.cancel = () => {
          clearTimeout(timer)
          resolve()
        }
      })
      elapsed = Date.now() - begin
    } catch (e) {
      failure = true
      hilog.error(0x1200, 'DevProbe', 'MIC stream error=%{public}d', (e as BusinessError).code)
    } finally {
      this.cancel = undefined
      if (stream) {
        try {
          if (listening) { stream.off('readData', read) }
        } catch (e) { failure = true }
        try {
          if (started) { await stream.stop() }
        } catch (e) { failure = true }
        try {
          await stream.release()
        } catch (e) { failure = true }
      }
      const result = failure ? 'error' : (this.interrupted ? 'cancel' : 'done')
      this.status = failure ? '操作失败' : (this.interrupted ? '已取消' : '已停止，帧数 ' + frames + '，峰值 ' + peak)
      hilog.info(0x1200, 'DevProbe', 'MIC %{public}s id=%{public}d ms=%{public}d calls=%{public}d frames=%{public}d varying=%{public}d peak=%{public}d bad=%{public}d',
        result, this.index, elapsed, calls, frames, varying, peak, malformed)
      this.busy = false
    }
  }

  build() {
    Column({ space: 24 }) {
      Text('Pixel 7 麦克风测试').fontSize(24)
      Text('仅统计帧数和电平，不保存或上传声音。').fontSize(15)
      Text(this.status).fontSize(18)
      Button('申请麦克风权限').enabled(!this.allowed && !this.busy).onClick(() => { this.grant() })
      Button('开始采集 3 秒').enabled(this.allowed && !this.busy).onClick(() => { this.capture() })
      Button('立即停止').enabled(this.busy).onClick(() => { this.abort() })
    }.width('100%').height('100%').justifyContent(FlexAlign.Center)
  }
}
