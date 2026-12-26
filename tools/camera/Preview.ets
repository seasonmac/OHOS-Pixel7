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
    const receiver = image.createImageReceiver({ width: 640, height: 480 }, image.ImageFormat.JPEG, 4)
    try {
      const id = await receiver.getReceivingSurfaceId()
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
      receiver.on('imageArrival', () => {
        receiver.readNextImage((err: BusinessError, frame: image.Image) => {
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
      this.report('start=' + side)
      await session.start()
      started = true
      for (let i = 0; i < 400 && this.visible && released < 8 && !bad; ++i) {
        await new Promise<void>((resolve) => { setTimeout(resolve, 20) })
      }
    } finally {
      try { if (session && started) { await session.stop() } } catch (e) { this.report('stop_error=' + (e as BusinessError).code); bad++ }
      try { await output?.release() } catch (e) { bad++ }
      try { await session?.release() } catch (e) { bad++ }
      try { if (input && opened) { await input.close() } } catch (e) { bad++ }
      await receiver.release()
      if (released !== frames) { bad++ }
      this.report('side=' + side + ' frames=' + frames + ' errors=' + bad)
    }
    return frames === 8 && bad === 0
  }

  build() {
    Column({ space: 18 }) {
      Text(this.status)
      Button('Test preview').enabled(!this.busy).onClick(() => { this.run() })
    }.width('100%').height('100%').justifyContent(FlexAlign.Center)
  }
}
