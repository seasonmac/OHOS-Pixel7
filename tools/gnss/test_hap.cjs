// Run the real ArkTS page methods, stripping UI markup and types only.
const assert = require('node:assert/strict')
const { stripTypeScriptTypes } = require('node:module')
const source = require('node:fs').readFileSync(__dirname + '/Gnss.ets', 'utf8')
const logic = source.slice(source.indexOf('struct Gnss'), source.indexOf('  build()'))
  .replace('struct Gnss', 'class Gnss').replaceAll('@State ', '') + '}'
const timers = new Map()
let nextId = 0, now = 1000, failedEvent = '', fails = 0, syncDisable = false
const callbacks = new Map()
const forbidden = new Proxy({}, { get() { throw Error('read stale payload') } })
const reports = []
const geo = {
  LocationSourceType: { GNSS: 1 },
  LocationRequestPriority: { ACCURACY: 1 },
  isLocationEnabled: () => true,
  on(event, ...args) {
    assert(!callbacks.has(event))
    if (failedEvent === event) throw { code: 801 }
    callbacks.set(event, args.at(-1))
    if (event === 'locationEnabledChange' && syncDisable) callbacks.get(event)(false)
  },
  off(event, callback) {
    assert.equal(callbacks.get(event), callback)
    if (event !== 'locationEnabledChange') callback(forbidden)
    if (event === 'locationChange' && fails > 0) {
      fails--
      throw { code: 201 }
    }
    callbacks.delete(event)
  }
}
const page = require('node:vm').runInNewContext(stripTypeScriptTypes(logic) + '\nnew Gnss()', {
  geo, Date: { now: () => now }, canIUse: () => true,
  access: { createAtManager: () => ({checkAccessTokenSync: () => 0}) },
  hilog: { info(domain, tag, format, value) { reports.push(value) } },
  setTimeout(fn, ms) { timers.set(++nextId, {fn, ms}); return nextId },
  clearTimeout(id) { timers.delete(id) }
})
page.getUIContext = () => ({getHostContext: () => ({applicationInfo: {accessTokenId: 1}})})
function timer(ms) {
  assert.equal(timers.size, 1)
  const pending = timers.get(page.timer)
  assert.equal(pending.ms, ms)
  return pending.fn
}
function idle() {
  assert.equal(callbacks.size, 0)
  assert.equal(timers.size, 0)
  assert(!page.busy)
}
page.onPageShow()
idle()
for (failedEvent of ['locationEnabledChange', 'satelliteStatusChange', 'locationChange']) {
  page.start()
  idle()
}
failedEvent = ''
syncDisable = true
page.start()
idle()
syncDisable = false
page.start()
const first = new Map(callbacks)
assert.equal(first.size, 3)
const deadline = timer(30000)
fails = 2
page.stop('manual')
assert.deepEqual([...callbacks.keys()], ['locationChange'])
first.get('locationChange')(forbidden)
page.start()
assert.equal(callbacks.size, 1)
const retry = timer(250)
retry()
timer(500)()
idle()
page.start()
first.get('satelliteStatusChange')(forbidden)
first.get('locationChange')(forbidden)
first.get('locationEnabledChange')(false)
deadline()
retry()
assert.equal(callbacks.size, 3)
callbacks.get('satelliteStatusChange')({satellitesNumber: 0})
assert.equal(page.tables, 1)
callbacks.get('locationEnabledChange')(false)
idle()
assert(!page.locationOn)
page.start()
reports.length = 0
now += 8000
callbacks.get('satelliteStatusChange')({satellitesNumber: 4})
const fix = callbacks.get('locationChange')
fix({sourceType: 1, timeStamp: now - 9000})
fix({sourceType: 2, timeStamp: now})
now += 500
fix({sourceType: 1, timeStamp: now})
now += 500
fix({sourceType: 1, timeStamp: now})
assert.deepEqual(reports, ['elapsed_ms=8000 satellites=4', 'first_gnss_ms=8500'])
now += 21000
fix(forbidden)
idle()
assert.equal(reports.at(-1), 'end=timeout reports=1 peak=4 gnss=2 other=2 released=true')
page.start()
now += 30001
callbacks.get('locationChange')(forbidden)
idle()
page.start()
fails = 3
timer(30000)()
timer(250)()
timer(500)()
assert(page.busy && timers.size === 0)
page.stop('manual')
idle()
page.start()
page.onPageHide()
idle()
page.onPageShow()
idle()
page.start()
page.aboutToDisappear()
idle()
