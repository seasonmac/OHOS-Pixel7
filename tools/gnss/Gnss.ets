import fs from '@ohos.file.fs'
import geo from '@ohos.geoLocationManager'
import access from '@ohos.abilityAccessCtrl'
import common from '@ohos.app.ability.common'
import hilog from '@ohos.hilog'
import { BusinessError } from '@ohos.base'

@Entry
@Component
struct Gnss {
  @State locationOn: boolean = false
  @State allowed: boolean = false
  @State busy: boolean = false
  @State status: string = '待检查'
  @State tables: number = 0
  @State peak: number = 0
  @State fixes: number = 0
  @State other: number = 0
  private visible: boolean = false
  private timer: number = -1
  private generation: number = 0
  private retries: number = 0
  private onSat?: (info: geo.SatelliteStatusInfo) => void
  private onFix?: (fix: geo.Location) => void
  private onSwitch?: (enabled: boolean) => void
  private started: number = 0
  private firstReportMs: number = -1
  private firstFixMs: number = -1
  private elapsedMs: number = -1
  private resultPath: string = ''

  // Publish only one bounded summary. Never persist the raw callbacks.
  private saveResult(reason: string, released: boolean): boolean {
    try {
      const tmp = this.resultPath + '.tmp'
      const value = JSON.stringify({
        reason: reason, released: released, elapsedMs: this.elapsedMs,
        reports: this.tables, peak: this.peak, gnss: this.fixes, other: this.other,
        firstReportMs: this.firstReportMs, firstGnssMs: this.firstFixMs
      })
      const file = fs.openSync(tmp, fs.OpenMode.CREATE | fs.OpenMode.WRITE_ONLY | fs.OpenMode.TRUNC)
      try {
        if (fs.writeSync(file.fd, value) !== value.length) { throw new Error('short summary') }
        fs.fsyncSync(file.fd)
      } finally {
        fs.closeSync(file)
      }
      fs.renameSync(tmp, this.resultPath)
      return true
    } catch (err) {
      this.log('summary_error=' + (err as BusinessError).code)
      return false
    }
  }

  private log(value: string): void {
    hilog.info(0x1200, 'PantherGnss', '%{public}s', value)
  }

  private inspect(): boolean {
    try {
      const id = (this.getUIContext().getHostContext() as common.UIAbilityContext).applicationInfo.accessTokenId
      const manager = access.createAtManager()
      this.locationOn = geo.isLocationEnabled()
      this.allowed = manager.checkAccessTokenSync(id, 'ohos.permission.APPROXIMATELY_LOCATION') === 0 &&
        manager.checkAccessTokenSync(id, 'ohos.permission.LOCATION') === 0
      this.log('enabled=' + this.locationOn + ' allowed=' + this.allowed +
        ' capable=' + canIUse('SystemCapability.Location.Location.Core'))
      this.status = !this.locationOn ? '系统定位已关闭' : this.allowed ? '可以测试' : '需要前台定位权限'
      return this.allowed && this.locationOn
    } catch (err) {
      this.locationOn = false
      this.allowed = false
      this.status = '状态查询失败'
      this.log('inspect_error=' + (err as BusinessError).code)
      return false
    }
  }

  private async grant(): Promise<void> {
    if (this.busy || !this.visible) { return }
    this.busy = true
    try {
      const ctx = this.getUIContext().getHostContext() as common.UIAbilityContext
      await access.createAtManager().requestPermissionsFromUser(ctx,
        ['ohos.permission.APPROXIMATELY_LOCATION', 'ohos.permission.LOCATION'])
      this.inspect()
    } catch (err) {
      this.log('permission_error=' + (err as BusinessError).code)
    } finally {
      this.busy = false
    }
  }

  private pending(): boolean {
    return !!this.onFix || !!this.onSat || !!this.onSwitch
  }

  private stop(reason: string): void {
    if (!this.pending() && this.timer < 0) { return }
    // Invalidate queued callbacks before off(), even when a handle cannot be released.
    if (this.elapsedMs < 0) { this.elapsedMs = Date.now() - this.started }
    const cleanup = ++this.generation
    if (this.timer >= 0) { clearTimeout(this.timer); this.timer = -1 }
    if (this.onFix) {
      try {
        geo.off('locationChange', this.onFix)
        this.onFix = undefined
      } catch (err) {
        this.log('location_off_error=' + (err as BusinessError).code)
      }
    }
    if (this.onSat) {
      try {
        geo.off('satelliteStatusChange', this.onSat)
        this.onSat = undefined
      } catch (err) {
        this.log('satellite_off_error=' + (err as BusinessError).code)
      }
    }
    if (this.onSwitch) {
      try {
        geo.off('locationEnabledChange', this.onSwitch)
        this.onSwitch = undefined
      } catch (err) {
        this.log('switch_off_error=' + (err as BusinessError).code)
      }
    }
    this.busy = this.pending()
    if (this.busy && this.retries < 2) {
      this.retries++
      this.timer = setTimeout(() => {
        if (this.generation === cleanup) { this.stop(reason) }
      }, 250 * this.retries)
    }
    this.status = this.busy ? '取消订阅失败，请重试停止' : reason === 'error' ? '启动失败' :
      reason === 'disabled' ? '系统定位已关闭' : '已停止'
    if (!this.saveResult(reason, !this.busy) && !this.busy) { this.status = '已停止，结果保存失败' }
    this.log('end=' + reason + ' reports=' + this.tables + ' peak=' + this.peak +
      ' gnss=' + this.fixes + ' other=' + this.other + ' released=' + !this.busy)
  }

  private start(): void {
    if (!this.visible || this.busy || !this.inspect()) { return }
    this.busy = true
    this.tables = 0
    this.peak = 0
    this.fixes = 0
    this.other = 0
    this.firstReportMs = -1
    this.firstFixMs = -1
    this.elapsedMs = -1
    this.resultPath = (this.getUIContext().getHostContext() as common.UIAbilityContext).filesDir + '/gnss.json'
    if (!this.saveResult('pending', false)) {
      this.status = '无法保存结果，未启动'
      this.busy = false
      return
    }
    this.started = Date.now()
    this.retries = 0
    const session = ++this.generation
    const timeout = (): void => {
      if (session === this.generation) { this.stop('timeout') }
    }
    const live = (): boolean => {
      if (!this.visible || session !== this.generation) { return false }
      if (Date.now() - this.started >= 30000) { timeout(); return false }
      return true
    }
    this.timer = setTimeout(timeout, 30000)
    try {
      const onSwitch = (enabled: boolean): void => {
        if (!enabled && live()) {
          this.locationOn = false
          this.stop('disabled')
        }
      }
      geo.on('locationEnabledChange', onSwitch)
      this.onSwitch = onSwitch
      if (!live()) { this.stop('cancelled'); return }
      if (!geo.isLocationEnabled()) {
        this.locationOn = false
        this.stop('disabled')
        return
      }
      const onSat = (info: geo.SatelliteStatusInfo): void => {
        if (!live()) { return }
        if (this.tables === 0) { this.firstReportMs = Date.now() - this.started }
        this.tables++
        this.log('elapsed_ms=' + (Date.now() - this.started) + ' satellites=' + info.satellitesNumber)
        this.peak = Math.max(this.peak, info.satellitesNumber)
      }
      geo.on('satelliteStatusChange', onSat)
      this.onSat = onSat
      if (!live()) { this.stop('cancelled'); return }
      const request: geo.LocationRequest = { priority: geo.LocationRequestPriority.ACCURACY, timeInterval: 1 }
      const onFix = (fix: geo.Location): void => {
        if (!live()) { return }
        if (fix.sourceType === geo.LocationSourceType.GNSS && fix.timeStamp >= this.started) {
          this.fixes++
          if (this.fixes === 1) {
            this.firstFixMs = Date.now() - this.started
            this.log('first_gnss_ms=' + this.firstFixMs)
          }
        } else {
          this.other++
        }
      }
      geo.on('locationChange', request, onFix)
      this.onFix = onFix
      if (!live()) { this.stop('cancelled'); return }
      this.status = '前台测试中'
      this.log('subscribed=1')
    } catch (err) {
      this.log('subscribe_error=' + (err as BusinessError).code)
      this.stop('error')
    }
  }

  onPageShow(): void {
    this.visible = true
    if (this.pending() && this.timer < 0) { this.stop('retry') }
    if (!this.busy) { this.inspect() }
  }

  onPageHide(): void {
    this.visible = false
    this.stop('hidden')
  }

  aboutToDisappear(): void {
    this.visible = false
    this.stop('destroy')
  }

  build() {
    Column({ space: 16 }) {
      Text('GNSS · Pixel 7').fontSize(25)
      Text(this.status).fontSize(18)
      Text('框架星表 ' + this.tables + '   峰值 ' + this.peak + '   GNSS 回调 ' + this.fixes)
      Button('刷新状态').enabled(!this.busy).onClick(() => { this.inspect() })
      Button('申请前台定位权限').enabled(!this.busy && !this.allowed).onClick(() => { this.grant() })
      Button('开始 30 秒测试').enabled(this.allowed && this.locationOn && !this.busy).onClick(() => this.start())
      Button('停止').enabled(this.busy).onClick(() => this.stop('manual'))
    }.width('100%').height('100%').justifyContent(FlexAlign.Center)
  }
}
