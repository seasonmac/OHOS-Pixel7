import audio from '@ohos.multimedia.audio'
import hilog from '@ohos.hilog'
import { BusinessError } from '@ohos.base'

@Entry
@Component
struct Speaker {
  @State status: string = '静音播放测试'
  private started: boolean = false
  private frames: number = 0

  private wait(ms: number): Promise<void> {
    return new Promise<void>((resolve) => { setTimeout(resolve, ms) })
  }

  private report(stage: string, stream: audio.AudioRenderer, group: audio.AudioVolumeManager): void {
    const level = group.getVolumeByStream(audio.StreamUsage.STREAM_USAGE_MUSIC)
    const record = stage + ' state=' + stream.state + ' frames=' + this.frames +
      ' volume=' + stream.getVolume() + ' media=' + level + ' drops=' + stream.getUnderflowCountSync()
    hilog.info(0x1200, 'DevSpeaker', '%{public}s', record)
    this.status = record
  }

  private async run(): Promise<void> {
    const group = audio.getAudioManager().getVolumeManager()
    hilog.info(0x1200, 'DevSpeaker', 'before=%{public}d', group.getVolumeByStream(audio.StreamUsage.STREAM_USAGE_MUSIC))
    const stream = await audio.createAudioRenderer({
      streamInfo: {
        samplingRate: audio.AudioSamplingRate.SAMPLE_RATE_48000,
        channels: audio.AudioChannel.CHANNEL_2,
        sampleFormat: audio.AudioSampleFormat.SAMPLE_FORMAT_S16LE,
        encodingType: audio.AudioEncodingType.ENCODING_TYPE_RAW
      },
      rendererInfo: { usage: audio.StreamUsage.STREAM_USAGE_MUSIC, rendererFlags: 0 }
    })
    try {
      stream.on('writeData', (data: ArrayBuffer) => {
        new Uint8Array(data).fill(0)
        this.frames += data.byteLength / 4
      })
      await stream.setVolume(0.25)
      await stream.start()
      await this.wait(1600)
      const devices = stream.getCurrentOutputDevicesSync()
      hilog.info(0x1200, 'DevSpeaker', 'outputs=%{public}d type=%{public}d', devices.length, devices[0].deviceType)
      this.report('low', stream, group)
      await stream.setVolume(0)
      await this.wait(1200)
      this.report('mute', stream, group)
      await stream.pause()
      await this.wait(400)
      this.report('pause', stream, group)
      await this.wait(1100)
      this.report('held', stream, group)
      await stream.start()
      await this.wait(1200)
      this.report('resume', stream, group)
      await stream.setVolume(0.5)
      await this.wait(1600)
      this.report('half', stream, group)
      if (AppStorage.get<boolean>('pauseBeforeStop')) {
        await stream.pause()
        this.report('quiesce', stream, group)
      }
      await stream.stop()
      this.report('stop', stream, group)
    } finally {
      await stream.release()
    }
    hilog.info(0x1200, 'DevSpeaker', 'released media=%{public}d', group.getVolumeByStream(audio.StreamUsage.STREAM_USAGE_MUSIC))
    this.status = '已释放'
  }

  onPageShow(): void {
    if (this.started) return
    this.started = true
    this.run().catch((e: BusinessError) => {
      hilog.error(0x1200, 'DevSpeaker', 'error=%{public}d', e.code)
      this.status = '测试失败'
    })
  }

  build() {
    Column() {
      Text(this.status).fontSize(20)
    }.width('100%').height('100%').justifyContent(FlexAlign.Center)
  }
}
