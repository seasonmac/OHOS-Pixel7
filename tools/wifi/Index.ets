import window from '@ohos.window'
import connection from '@ohos.net.connection'
import http from '@ohos.net.http'
import hilog from '@ohos.hilog'
import systemDateTime from '@ohos.systemDateTime'
import { BusinessError } from '@ohos.base'

function nowMs(): number {
  return systemDateTime.getUptime(systemDateTime.TimeType.STARTUP)
}

@Entry
@Component
struct Index {
  @State status: string = 'Waiting for Wi-Fi'
  private timer: number = -1
  private online: boolean = false
  private generation: number = 0
  private request?: http.HttpRequest

  private async check(epoch: number): Promise<void> {
    for (let attempt = 1; attempt <= 3 && epoch === this.generation && this.online; attempt++) {
      const client = http.createHttp()
      this.request = client
      const start = nowMs()
      try {
        const response = await client.request('https://api.bilibili.com/', {
          method: http.RequestMethod.HEAD, usingCache: false, connectTimeout: 3500, readTimeout: 3500
        })
        if (epoch !== this.generation) {
          return
        }
        const time = response.performanceTiming
        this.status = 'HTTPS ' + response.responseCode
        hilog.info(0x1200, 'DevNet',
          'reply epoch=%{public}d attempt=%{public}d start=%{public}d end=%{public}d status=%{public}d dns=%{public}d tcp=%{public}d tls=%{public}d first=%{public}d',
          epoch, attempt, start, nowMs(), response.responseCode, time.dnsTiming, time.tcpTiming,
          time.tlsTiming, time.firstReceiveTiming)
        return
      } catch (err) {
        if (epoch !== this.generation) {
          return
        }
        const code = (err as BusinessError).code
        this.status = 'Request failed ' + code
        hilog.warn(0x1200, 'DevNet', 'error epoch=%{public}d attempt=%{public}d start=%{public}d end=%{public}d code=%{public}d',
          epoch, attempt, start, nowMs(), code)
      } finally {
        if (this.request === client) {
          this.request = undefined
          client.destroy()
        }
      }
      await new Promise<void>((resolve) => { setTimeout(resolve, 500) })
    }
  }

  private sample(): void {
    let wifi = false
    try {
      if (connection.hasDefaultNetSync()) {
        const net = connection.getDefaultNetSync()
        wifi = connection.getNetCapabilitiesSync(net).bearerTypes.includes(connection.NetBearType.BEARER_WIFI)
      }
    } catch (err) {
      hilog.warn(0x1200, 'DevNet', 'query error code=%{public}d', (err as BusinessError).code)
      return
    }
    if (wifi === this.online) {
      return
    }
    this.online = wifi
    this.generation++
    hilog.info(0x1200, 'DevNet', 'wifi=%{public}d epoch=%{public}d t=%{public}d', wifi ? 1 : 0, this.generation, nowMs())
    this.status = wifi ? 'Checking HTTPS' : 'Waiting for Wi-Fi'
    if (wifi) {
      this.check(this.generation)
    }
  }

  private main?: window.Window
  private visible: boolean = false

  private async keep(on: boolean): Promise<void> {
    this.visible = on
    try {
      if (!this.main && on) {
        const context = this.getUIContext().getHostContext()
        if (!context) {
          hilog.error(0x1200, 'DevNet', 'keep failed missing context')
          return
        }
        this.main = await window.getLastWindow(context)
      }
      if (this.main && this.visible === on) {
        await this.main.setWindowKeepScreenOn(on)
        hilog.info(0x1200, 'DevNet', 'keep=%{public}s', on.toString())
      }
    } catch (err) {
      hilog.error(0x1200, 'DevNet', 'keep failed %{public}d', (err as BusinessError).code)
    }
  }

  onPageShow(): void {
    this.keep(true)
    if (this.timer < 0) {
      this.timer = setInterval(() => { this.sample() }, 200)
      this.sample()
    }
  }

  onPageHide(): void {
    this.keep(false)
    clearInterval(this.timer)
    this.timer = -1
    this.generation++
    this.online = false
    this.request?.destroy()
    this.request = undefined
    hilog.info(0x1200, 'DevNet', 'hidden')
  }

  build() {
    Column() {
      Text(this.status).fontSize(22).fontColor(Color.White)
    }.width('100%').height('100%').justifyContent(FlexAlign.Center).backgroundColor('#101827')
  }
}
