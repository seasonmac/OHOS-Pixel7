import ble from '@ohos.bluetooth.ble'
import access from '@ohos.bluetooth.access'
import hilog from '@ohos.hilog'
import abilityAccessCtrl from '@ohos.abilityAccessCtrl'
import common from '@ohos.app.ability.common'
import { BusinessError } from '@ohos.base'

@Entry
@Component
struct Scan {
  @State status: string = 'Ready'
  @State busy: boolean = false
  private running: boolean = false
  private received: number = 0
  private valid: number = 0
  private late: number = 0

  aboutToAppear(): void {
    try {
      const ctx = this.getUIContext().getHostContext() as common.UIAbilityContext
      const token = ctx.applicationInfo.accessTokenId
      const state = abilityAccessCtrl.createAtManager().checkAccessTokenSync(token, 'ohos.permission.ACCESS_BLUETOOTH')
      hilog.info(0x1200, 'DevProbe', 'BLE initial permission=%{public}d', state)
    } catch (err) {
      hilog.error(0x1200, 'DevProbe', 'BLE check error=%{public}d', (err as BusinessError).code)
    }
  }

  private report = (report: ble.ScanReport): void => {
    for (const result of report.scanResult) {
      if (!this.running) {
        this.late++
        continue
      }
      this.received++
      if (result.data.byteLength > 0 && result.rssi >= -127 && result.rssi <= 20) {
        this.valid++
      }
    }
  }

  private delay(ms: number): Promise<void> {
    return new Promise<void>((resolve) => { setTimeout(resolve, ms) })
  }

  private async run(): Promise<void> {
    if (this.busy) {
      return
    }
    this.busy = true
    try {
      const ctx = this.getUIContext().getHostContext() as common.UIAbilityContext
      const grant = await abilityAccessCtrl.createAtManager().requestPermissionsFromUser(ctx,
        ['ohos.permission.ACCESS_BLUETOOTH'])
      if (grant.authResults.length !== 1 || grant.authResults[0] !== 0) {
        this.status = 'Permission denied'
        hilog.warn(0x1200, 'DevProbe', 'BLE denied')
        return
      }
      const scanner = ble.createBleScanner()
      scanner.on('BLEDeviceFind', this.report)
      try {
        for (let i = 1; i <= 3; i++) {
          this.status = 'Scan ' + i
          this.received = 0
          this.valid = 0
          this.late = 0
          const state = access.getState()
          await scanner.startScan([{}])
          this.running = true
          const start = Date.now()
          await this.delay(5000)
          await scanner.stopScan()
          this.running = false
          const elapsed = Date.now() - start
          await this.delay(1200)
          hilog.info(0x1200, 'DevProbe',
            'BLE round=%{public}d state=%{public}d ms=%{public}d reports=%{public}d valid=%{public}d late=%{public}d',
            i, state, elapsed, this.received, this.valid, this.late)
        }
      } finally {
        if (this.running) {
          await scanner.stopScan()
          this.running = false
        }
        scanner.off('BLEDeviceFind', this.report)
      }
      this.status = 'Finished'
      hilog.info(0x1200, 'DevProbe', 'BLE done')
    } catch (err) {
      this.status = 'Scan failed'
      hilog.error(0x1200, 'DevProbe', 'BLE error=%{public}d', (err as BusinessError).code)
    } finally {
      this.busy = false
    }
  }

  build() {
    Column({ space: 24 }) {
      Text(this.status).fontSize(22)
      Button('Scan BLE').enabled(!this.busy).onClick(() => { this.run() })
    }.width('100%').height('100%').justifyContent(FlexAlign.Center)
  }
}
