import hilog from '@ohos.hilog'
import { BusinessError } from '@ohos.base'
import controller from '@ohos.nfc.controller'
import geo from '@ohos.geoLocationManager'
import sim from '@ohos.telephony.sim'
import radio from '@ohos.telephony.radio'
import auth from '@ohos.userIAM.userAuth'
import usb from '@ohos.usbManager'

@Entry
@Component
struct PeripheralStatus {
  @State result: string = ''

  private report(key: string, value: string): void {
    this.result += key + '=' + value + '\n'
    hilog.info(0x1200, 'DevPeripheral', '%{public}s=%{public}s', key, value)
  }

  private async check(key: string, read: () => Promise<string>): Promise<void> {
    try {
      this.report(key, await read())
    } catch (err) {
      this.report(key, 'error:' + String((err as BusinessError).code))
    }
  }

  private async inspect(): Promise<void> {
    this.report('nfcCap', String(canIUse('SystemCapability.Communication.NFC.Core')))
    this.report('locationCap', String(canIUse('SystemCapability.Location.Location.Core')))
    this.report('authCap', String(canIUse('SystemCapability.UserIAM.UserAuth.Core')))
    this.report('usbCap', String(canIUse('SystemCapability.USB.USBManager')))
    this.report('phoneCap', String(canIUse('SystemCapability.Telephony.CoreService')))
    await this.check('nfcOpen', async () => String(controller.isNfcOpen()))
    await this.check('locationEnabled', async () => String(geo.isLocationEnabled()))
    await this.check('fingerprint', async () => {
      auth.getAvailableStatus(auth.UserAuthType.FINGERPRINT, auth.AuthTrustLevel.ATL1)
      return 'available'
    })
    await this.check('usbCount', async () => String(usb.getDevices().length))
    await this.check('slots', async () => String(sim.getMaxSimCount()))
    await this.check('simState0', async () => String(await sim.getSimState(0)))
    await this.check('radio0', async () => String(await radio.isRadioOn(0)))
    this.report('complete', 'true')
  }

  aboutToAppear(): void {
    this.inspect()
  }

  build() {
    Column() {
      Text(this.result).fontSize(18)
    }.width('100%').height('100%').justifyContent(FlexAlign.Center)
  }
}
