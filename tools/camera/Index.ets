import camera from '@ohos.multimedia.camera'
import hilog from '@ohos.hilog'
import { BusinessError } from '@ohos.base'

@Entry
@Component
struct CameraList {
  @State result: string = 'Enumerating cameras'

  aboutToAppear(): void {
    try {
      const ctx = this.getUIContext().getHostContext()
      if (!ctx) {
        this.result = 'Missing application context'
        return
      }
      const devices = camera.getCameraManager(ctx).getSupportedCameras()
      let front = 0
      let back = 0
      for (const device of devices) {
        if (device.cameraPosition === camera.CameraPosition.CAMERA_POSITION_FRONT) {
          front++
        } else if (device.cameraPosition === camera.CameraPosition.CAMERA_POSITION_BACK) {
          back++
        }
      }
      this.result = 'Front ' + front + ' / Back ' + back
      hilog.info(0x1200, 'DevProbe', 'Camera count=%{public}d front=%{public}d back=%{public}d',
        devices.length, front, back)
    } catch (err) {
      this.result = 'Enumeration failed'
      hilog.error(0x1200, 'DevProbe', 'Camera error=%{public}d', (err as BusinessError).code)
    }
  }

  build() {
    Column() {
      Text(this.result).fontSize(24)
    }.width('100%').height('100%').justifyContent(FlexAlign.Center)
  }
}
