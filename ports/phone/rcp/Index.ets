import { rcp } from '@kit.RemoteCommunicationKit'
import hilog from '@ohos.hilog'
import { BusinessError } from '@kit.BasicServicesKit'
interface Payload { value: number }
class Mark implements rcp.Interceptor {
  count: number = 0
  intercept(context: rcp.RequestContext, next: rcp.RequestHandler): Promise<rcp.Response> {
    this.count++
    return next.handle(context)
  }
}
@Entry
@Component
struct Index {
  @State msg: string = 'RCP'
  aboutToAppear(): void {
    this.test().catch((e: BusinessError) => {
      this.msg = 'FAIL ' + e.message
      hilog.error(0x125,'PantherRCP','FAIL %{public}s %{public}s',String(e.code),e.message)
    })
  }
  check(label: string, ok: boolean): void {
    if (!ok) throw new Error(label)
    hilog.info(0x125, 'PantherRCP', 'PASS %{public}s',label)
  }
  async test(): Promise<void> {
    const base: string = 'http://127.0.0.1:18761/'
    const mark = new Mark()
    const config: rcp.SessionConfiguration = { interceptors: [mark], baseAddress: base, headers: { 'x-probe': 'pixel' } }
    const s = rcp.createSession(config)
    this.check('session', s.id.length > 0)
    hilog.info(0x125,'PantherRCP','cap=%{public}s',String(canIUse('SystemCapability.Collaboration.RemoteCommunication')))
    try {
      const j = await s.get('json')
      this.check('GET+headers+JSON', j.statusCode === 200 && (j.toJSON() as Payload).value === 42)
      const text = '测试-42'
      const p = await s.post(base+'echo', text)
      this.check('POST+UTF8', p.statusCode === 200 && p.toString() === text)
      const req = new rcp.Request(base+'segment','GET')
      req.transferRange = { from: 3, to: 7 }
      const seg = await s.fetch(req)
      const b = new Uint8Array(seg.body!)
      this.check('range206',seg.statusCode === 206 && b.length === 5 && b[0] === 3 && b[4] === 7)
      this.check('binaryJSON',seg.toJSON() === null)
      this.check('interceptor',mark.count === 3)
      const put = await s.put(base+'echo', 'abc')
      this.check('PUT',put.toString() === 'abc')
      this.check('HEAD',(await s.head(base+'json')).statusCode === 200)
      this.check('DELETE',(await s.delete(base+'json')).statusCode === 200)
      const timeoutReq = new rcp.Request(base+'slow')
      timeoutReq.configuration = {transfer:{timeout:{transferMs:120}}}
      let expired = false
      try {await s.fetch(timeoutReq)} catch (err) {expired=(err as BusinessError).code === 1007900028}
      this.check('timeout',expired)
      const missing = await s.get(base+'missing')
      this.check('404',missing.statusCode === 404)
      const slow = new rcp.Request(base+'slow')
      const pending = s.fetch(slow)
      setTimeout(() => s.cancel(slow),100)
      let cancelled: boolean = false
      try {await pending} catch (err) {cancelled = (err as BusinessError).code === 1007900992}
      this.check('cancel',cancelled)
      this.check('reuse',(await s.get(base+'json')).statusCode === 200)
    } finally {s.close()}
    let closed = false
    try {await s.get(base+'json')} catch (err) {closed=(err as BusinessError).code === 1007900993}
    this.check('close',closed)
    const tls = rcp.createSession({requestConfiguration:{transfer:{timeout:{connectMs:4000,transferMs:7000}}}})
    try {
      const result = await tls.get('https://example.com/')
      hilog.info(0x125,'PantherRCP','TLS status=%{public}d',result.statusCode)
    } catch(err) {
      hilog.warn(0x125,'PantherRCP','TLS error=%{public}s',String((err as BusinessError).code))
    } finally {tls.close()}
    this.msg = 'RCP PASS'
    hilog.info(0x125,'PantherRCP','DONE')
  }
  build() { Column() { Text(this.msg).fontSize(26) }.width('100%').height('100%').justifyContent(FlexAlign.Center) }
}
