import { SurfaceCheck } from './SurfaceCheck'
import camera from '@ohos.multimedia.camera'
import image from '@ohos.multimedia.image'
import access from '@ohos.abilityAccessCtrl'
import common from '@ohos.app.ability.common'
import hilog from '@ohos.hilog'
import { BusinessError } from '@ohos.base'

@Entry
@Component
struct PreviewProbe {
  @State status: string = 'Ready'
  @State busy: boolean = false
  private stream: boolean = AppStorage.get<boolean>('kitStream') ?? false
  private live: boolean = AppStorage.get<boolean>('kitLive') ?? false
  private display: boolean = this.live || (AppStorage.get<boolean>('kitDisplay') ?? false)
  private controller: XComponentController = new XComponentController()
  private check: SurfaceCheck = new SurfaceCheck()
  private visible: boolean = false

  onPageShow(): void { this.visible = true }
  onPageHide(): void { this.visible = false }

  private report(text: string): void {
    this.status = text
    hilog.info(0x1200, 'KitProbe', '%{public}s', text)
  }

  private async run(): Promise<void> {
    if (this.busy || !this.visible) { return }
    this.busy = true
    try {
      const ctx = this.getUIContext().getHostContext() as common.UIAbilityContext
      const auth = await access.createAtManager().requestPermissionsFromUser(ctx, ['ohos.permission.CAMERA'])
      if (auth.authResults[0] !== 0 || !this.visible) { this.report('permission_denied'); return }
      const manager = camera.getCameraManager(ctx)
      const devices = manager.getSupportedCameras()
      if (devices.length !== 2) { this.report('count=' + devices.length); return }
      for (let side = 0; side < 2; ++side) {
        const pos = side === 0 ? camera.CameraPosition.CAMERA_POSITION_BACK : camera.CameraPosition.CAMERA_POSITION_FRONT
        const device = devices.find((item: camera.CameraDevice) => item.cameraPosition === pos)
        if (!device || !this.visible || !await this.preview(manager, device, side)) { return }
      }
      this.report('completed=2')
    } catch (err) {
      this.report('error=' + (err as BusinessError).code)
    } finally {
      this.busy = false
    }
  }

  private async preview(manager: camera.CameraManager, dev: camera.CameraDevice, side: number): Promise<boolean> {
    let input: camera.CameraInput | undefined
    let session: camera.PhotoSession | undefined
    let output: camera.PreviewOutput | undefined
    let started = false
    let opened = false
    let frames = 0
    let bad = 0
    let last = 0
    let released = 0
    this.report('receiver=' + side)
    let receiver: image.ImageReceiver | undefined
    let began = false
    let ended = false
    let matched = false
    if (!this.display) {
      receiver = image.createImageReceiver({ width: 640, height: 480 }, image.ImageFormat.JPEG, 4)
    }
    try {
      const id = receiver ? await receiver.getReceivingSurfaceId() : this.controller.getXComponentSurfaceId()
      this.report('input=' + side)
      input = manager.createCameraInput(dev)
      await input.open()
      opened = true
      this.report('opened=' + side)
      session = manager.createSession<camera.PhotoSession>(camera.SceneMode.NORMAL_PHOTO)
      session.beginConfig()
      session.addInput(input)
      const profile: camera.Profile = { format: camera.CameraFormat.CAMERA_FORMAT_YUV_420_SP,
        size: { width: 640, height: 480 } }
      output = manager.createPreviewOutput(profile, id)
      session.addOutput(output)
      this.report('commit=' + side)
      await session.commitConfig()
      if (this.stream) {
        output.on('frameEnd', (err: BusinessError) => {
          if (err || ended) { bad++ } else { ended = true }
        })
      }
      if (receiver) {
        const sink = receiver
        sink.on('imageArrival', () => {
          sink.readNextImage((err: BusinessError, frame: image.Image) => {
            if (err || !frame) { bad++; return }
            try {
              if (frame.size.width !== 640 || frame.size.height !== 480 || frame.timestamp <= last) { bad++ }
              last = frame.timestamp
              this.report('stamp=' + side + ' index=' + frames + ' ns=' + last)
              frames++
            } finally {
              frame.release().then(() => { released++ }).catch(() => { bad++ })
            }
          })
        })
      } else {
        if (this.live) {
          output.on('frameStart', (err: BusinessError) => {
            if (err || began || ended) { bad++ } else { began = true }
          })
          output.on('error', () => { bad++ })
        }
        output.on('frameEnd', (err: BusinessError) => {
          if (err || (this.live && (!began || ended))) { bad++ } else { ended = true }
        })
      }
      this.report('start=' + side)
      await session.start()
      started = true
      if (this.live) {
        // No window sampling on a hardware stream. Pair callback evidence
        // with the producer's buffer and timestamp records on the host.
        for (let i = 0; i < 400 && this.visible && !ended && !bad; ++i) {
          await new Promise<void>((resolve) => { setTimeout(resolve, 20) })
        }
        matched = this.visible && began && ended
        this.report('live=' + side + ' began=' + Number(began) + ' ended=' + Number(ended))
      } else if (this.display) {
        for (const frame of [1, 8]) {
          this.check.best = 0
          this.check.transform = -1
          matched = false
          for (let i = 0; i < 12 && this.visible && !bad && !matched; i++) {
            await new Promise<void>((resolve) => { setTimeout(resolve, 80) })
            if (this.visible && (frame === 1 || ended)) {
              matched = await this.check.check(this.getUIContext().getHostContext() as common.UIAbilityContext,
                side, frame)
            }
          }
          this.report('surface=' + side + ' frame=' + frame + ' score=' + this.check.best +
            ' transform=' + this.check.transform + ' ended=' + Number(ended) +
            ' x=' + this.check.x + ' y=' + this.check.y)
          if (!matched) { break }
        }
      }
      const target = this.stream ? 24 : 8
      for (let i = 0; !this.display && i < 400 && this.visible && released < target && !bad; ++i) {
        await new Promise<void>((resolve) => { setTimeout(resolve, 20) })
      }
      if (this.stream) {
        this.report('stopping=' + side + ' released=' + released)
        if (!this.visible || released < target) { bad++ }
      }
    } finally {
      try { if (session && started) { await session.stop() } } catch (e) { this.report('stop_error=' + (e as BusinessError).code); bad++ }
      if (this.stream && started) {
        // CancelCapture returns before an outstanding Shot reaches the queue.
        // Keep the receiver alive through frameEnd and queued JS completions.
        let quiet = 0
        for (let i = 0; i < 150 && quiet < 6; i++) {
          const before = frames
          await new Promise<void>((resolve) => { setTimeout(resolve, 10) })
          quiet = ended && before === frames && released === frames ? quiet + 1 : 0
        }
        this.report('drained=' + side + ' ended=' + Number(ended) + ' released=' + released)
        if (quiet < 6) { bad++ }
      }
      try { await output?.release() } catch (e) { bad++ }
      try { await session?.release() } catch (e) { bad++ }
      try { if (input && opened) { await input.close() } } catch (e) { bad++ }
      await receiver?.release()
      if (released !== frames) { bad++ }
      if (this.display) {
        this.report('display_side=' + side + ' errors=' + bad)
      } else {
        this.report('side=' + side + ' frames=' + frames + ' errors=' + bad)
      }
    }
    return (this.display ? matched : (this.stream ? frames >= 24 && frames < 120 : frames === 8)) && bad === 0
  }

  build() {
    Stack({ alignContent: Alignment.Center }) {
      if (this.display) {
        XComponent({ id: 'kitSurface', type: XComponentType.SURFACE, controller: this.controller })
          .width('960px').height('1280px')
          .onAreaChange((_old: Area, area: Area) => {
            this.check.x = Math.round(this.getUIContext().vp2px(Number(area.globalPosition.x)))
            this.check.y = Math.round(this.getUIContext().vp2px(Number(area.globalPosition.y)))
          })
      }
      Column({ space: 18 }) {
        Text(this.status)
        Button('Test preview').enabled(!this.busy).onClick(() => { this.run() })
      }.width('100%').height('100%').justifyContent(FlexAlign.Center)
       .opacity(this.display && this.busy ? 0 : 1)
    }.width('100%').height('100%')
  }
}
