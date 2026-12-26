import hilog from '@ohos.hilog'
import { BusinessError } from '@ohos.base'
import auth from '@ohos.userIAM.userAuth'

@Entry
@Component
struct Availability {
  @State lines: string = ''

  private report(key: string, status: string): void {
    this.lines += key + '    ' + status + '\n'
    hilog.info(0x1200, 'PantherIAM', '%{public}s=%{public}s', key, status)
  }

  private check(type: auth.UserAuthType, level: auth.AuthTrustLevel): string {
    try {
      auth.getAvailableStatus(type, level)
      return 'available'
    } catch (error) {
      return String((error as BusinessError).code)
    }
  }

  aboutToAppear(): void {
    if (this.lines.length > 0) {
      return
    }
    this.report('core', String(canIUse('SystemCapability.UserIAM.UserAuth.Core')))
    const pin = this.check(auth.UserAuthType.PIN, auth.AuthTrustLevel.ATL1)
    // Report only that the PIN executor is recognized, never its setup state.
    const recognized = pin === 'available' || pin === '12500010' || pin === '12500013' || pin === '12500006'
    this.report('pinControl', recognized ? 'recognized' : pin)
    this.report('fpATL1', this.check(auth.UserAuthType.FINGERPRINT, auth.AuthTrustLevel.ATL1))
    this.report('fpATL2', this.check(auth.UserAuthType.FINGERPRINT, auth.AuthTrustLevel.ATL2))
    this.report('fpATL3', this.check(auth.UserAuthType.FINGERPRINT, auth.AuthTrustLevel.ATL3))
    this.report('fpATL4', this.check(auth.UserAuthType.FINGERPRINT, auth.AuthTrustLevel.ATL4))
    this.report('complete', 'true')
  }

  build() {
    Column({ space: 16 }) {
      Text('指纹可用性检查').fontSize(24).fontWeight(FontWeight.Bold)
      Text('仅查询系统支持情况，不启动认证。').fontSize(14)
      Text(this.lines).fontSize(17).lineHeight(30)
    }.width('100%').height('100%').justifyContent(FlexAlign.Center)
  }
}
