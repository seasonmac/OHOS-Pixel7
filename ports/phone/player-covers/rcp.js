// OpenHarmony Ark runtime module. All network IO is owned by the calling app.
let sequence = 0;
let dnsNoted = false;
// Execution trace for this compat layer: method, status, size, duration only. No URL or header is logged.
// hilog domain must be within 0x0000-0xFFFF. The trace itself must never throw into caller code.
let trace = () => {};
try {
  const hilog = requireNapi('hilog');
  trace = (msg) => { try { hilog.info(0x7C00, 'RCPCompat', '%{public}s', String(msg)); } catch (_) {} };
} catch (_) {}
function unsupported(name) {
  throw Object.assign(new Error('Unsupported RCP option: ' + name), {code: 801});
}
function check(obj, names) {
  for (const key of Object.keys(obj || {})) {
    if (obj[key] !== undefined && !names.includes(key)) unsupported(key);
  }
}
function asUrl(value, base) {
  const URL = requireNapi('url').URL;
  const result = base ? new URL(String(value), String(base)) : new URL(String(value));
  if (!['http:', 'https:'].includes(result.protocol)) unsupported('protocol');
  return result;
}
function bad(name) {
  throw Object.assign(new Error('Parameter error: ' + name), {code: 401});
}
// Official: integer in [1, 2147483647].
function limit(value, name, fallback) {
  if (value === undefined) return fallback;
  if (!Number.isInteger(value) || value < 1 || value > 2147483647) bad(name);
  return value;
}
// Validates one requestConfiguration level (session-level, then request-level) and returns the net.http options
// it maps to. Called from createSession and again before every request, so parameter errors surface like the
// official API does instead of being deferred to the first fetch.
function validateRequestConfiguration(c, session, sessionLevel) {
  const opts = {};
  if (c === undefined) return opts;
  check(c, ['transfer','tracing','dns']);
  const transfer = c.transfer;
  if (transfer !== undefined && (typeof transfer !== 'object')) bad('transfer');
  check(transfer, ['timeout','autoRedirect','assumesHTTP3Capable','maxAutoRedirects','httpVersionSelectCallback']);
  // autoRedirect (official): boolean, default true. true is honoured natively (net.http follows redirects).
  // false cannot be honoured: net.http only offers maxRedirects, and maxRedirects=0 was measured to fail with
  // "Maximum (0) redirects followed" instead of returning the 3xx response. Fail explicitly rather than pretend.
  if (transfer?.autoRedirect === false) unsupported('transfer.autoRedirect=false');
  // assumesHTTP3Capable (official): true = the request may try to upgrade to HTTP/3 and the system decides;
  // false = no upgrade. net.http negotiates the HTTP version itself (HTTP/2 and HTTP/3 were both observed on
  // this device) and only exposes pinning to a single protocol, so the request is sent unpinned either way.
  if (transfer?.assumesHTTP3Capable !== undefined && typeof transfer.assumesHTTP3Capable !== 'boolean')
    bad('transfer.assumesHTTP3Capable');
  if (transfer?.maxAutoRedirects !== undefined)
    opts.maxRedirects = limit(transfer.maxAutoRedirects, 'transfer.maxAutoRedirects', 50);
  // httpVersionSelectCallback (official): (url: URL) => '1.0' | '1.1' | '2' | '3' | 'unknown'. It needs the final
  // URL, so it is only validated here and invoked in send(); the request-level callback overrides the session one.
  if (transfer?.httpVersionSelectCallback !== undefined && typeof transfer.httpVersionSelectCallback !== 'function')
    bad('transfer.httpVersionSelectCallback');
  session[sessionLevel ? 'sessionVersionSelect' : 'requestVersionSelect'] = transfer?.httpVersionSelectCallback;

  const t = transfer?.timeout;
  check(t, ['connectMs','transferMs']);
  if (t?.connectMs !== undefined) opts.connectTimeout = t.connectMs;
  if (t?.transferMs !== undefined) opts.readTimeout = t.transferMs;
  if (c.tracing !== undefined) {
    const tr = c.tracing;
    if (!tr || typeof tr !== 'object') bad('tracing');
    check(tr, ['verbose','infoToCollect','collectTimeInfo','httpEventsHandler','plaintextInException']);
    for (const k of ['verbose','collectTimeInfo','plaintextInException']) {
      if (tr[k] !== undefined && typeof tr[k] !== 'boolean') bad('tracing.' + k);
    }
    if (tr.infoToCollect !== undefined) {
      const i = tr.infoToCollect;
      if (!i || typeof i !== 'object') bad('tracing.infoToCollect');
      check(i, ['textual','incomingHeader','outgoingHeader','incomingData','outgoingData','incomingSslData','outgoingSslData','srcAddr','dstAddr']);
      for (const k of Object.keys(i)) {
        if (i[k] !== undefined && typeof i[k] !== 'boolean') bad('tracing.infoToCollect.' + k);
      }
    }
    if (tr.httpEventsHandler !== undefined) {
      const h = tr.httpEventsHandler;
      if (!h || typeof h !== 'object') bad('tracing.httpEventsHandler');
      check(h, ['onDataReceive','onUploadProgress','onDownloadProgress','onHeaderReceive','onDataEnd','onCanceled','onTimeInfo','onStatusCodeReceive']);
      for (const k of Object.keys(h)) {
        if (h[k] !== undefined && typeof h[k] !== 'function') bad('tracing.httpEventsHandler.' + k);
      }
      session.handler = Object.assign({}, session.handler, h);
    }
    // verbose / infoToCollect / collectTimeInfo select which DebugInfo / TimeInfo the official stack attaches to
    // the Response. net.http returns neither, so there is nothing to select.
  }
  if (c.dns !== undefined) {
    const dn = c.dns;
    if (!dn || typeof dn !== 'object') bad('dns');
    check(dn, ['dnsRules','dnsOverHttps','happyEyeballOnDnsRule']);
    if (dn.happyEyeballOnDnsRule !== undefined && typeof dn.happyEyeballOnDnsRule !== 'boolean') bad('dns.happyEyeballOnDnsRule');
    if (dn.dnsRules !== undefined && typeof dn.dnsRules !== 'function' && !Array.isArray(dn.dnsRules)) bad('dns.dnsRules');
    if (!dnsNoted && (dn.dnsRules !== undefined || dn.dnsOverHttps !== undefined)) {
      dnsNoted = true;
      trace('dns configuration is accepted but NOT applied: net.http exposes no custom DNS rules');
    }
  }
  return opts;
}
class Request {
  constructor(url, method='GET', headers, content, cookies, transferRange, configuration) {
    this.id = 'request-' + (++sequence);
    this.url = /^https?:\/\//i.test(String(url)) ? asUrl(url) : url;
    Object.assign(this, {method, headers, content, cookies, transferRange, configuration});
  }
}
function mergeHeaders(...sources) {
  const headers = {};
  for (const src of sources) {
    for (const key of Object.keys(src || {})) {
      const val = src[key];
      if (val === undefined) continue;
      const name = key.toLowerCase();
      const value = Array.isArray(val) ? val.join(name === 'cookie' ? '; ' : ', ') : String(val);
      if (!/^[a-z0-9_-]+$/.test(name) || name==='__proto__' || /[\r\n]/.test(value)) throw new Error('Invalid header');
      headers[name] = value;
    }
  }
  return headers;
}
function rangeText(r) {
  const start=r.from, end=r.to;
  if ((start===undefined && end===undefined) || [start,end].some(v=>v!==undefined && (!Number.isSafeInteger(v)||v<0)) || start>end)
    throw new Error('Invalid range');
  return (start ?? '') + '-' + (end ?? '');
}
function response(req, res, streamed) {
  const body = streamed ? undefined : res.result;
  return {
    request:req, statusCode:res.responseCode, headers:res.header, body,
    toString() {
      if (!body) return null;
      if (typeof body === 'string') return body;
      const util = requireNapi('util');
      try { return util.TextDecoder.create('utf-8',{fatal:true}).decodeToString(new Uint8Array(body)); } catch (_) { return null; }
    },
    toJSON(options) {
      if (options) unsupported('JSON options');
      const text=this.toString();
      try { return text ? JSON.parse(text) : null; } catch (_) { return null; }
    }
  };
}
class Session {
  constructor(config) {
    check(config, ['baseAddress','headers','requestConfiguration','interceptors','sessionListener','connectionConfiguration']);
    this.id = 'session-' + (++sequence);
    // Official SessionListener: optional onCanceled() and onClosed(), both without arguments.
    const listener=config?.sessionListener;
    if (listener!==undefined) {
      if (!listener || typeof listener!=='object') throw Object.assign(new Error('Parameter error: sessionListener'),{code:401});
      for (const key of Object.keys(listener)) {
        const value=listener[key];
        if (value===undefined) continue;
        if (!['onCanceled','onClosed'].includes(key)) unsupported('sessionListener.'+key);
        if (typeof value!=='function') throw Object.assign(new Error('Parameter error: sessionListener.'+key),{code:401});
      }
    }
    this.listener=listener || {};
    trace('createSession keys=' + Object.keys(config || {}).join(',') + ' ' + this.id);
    this.configuration = config;
    this.active = new Set();
    this.closed = false;
    this.handler = {};
    // Official ConnectionConfiguration: per-host and total concurrent connection caps (defaults 6 / 64).
    // Each request here owns its connection, so the caps are enforced on in-flight requests per session.
    this.maxPerHost = 6;
    this.maxTotal = 64;
    this.waiting = [];
    const cc = config && config.connectionConfiguration;
    if (cc !== undefined) {
      if (!cc || typeof cc !== 'object') bad('connectionConfiguration');
      check(cc, ['maxConnectionsPerHost', 'maxTotalConnections']);
      this.maxPerHost = limit(cc.maxConnectionsPerHost, 'connectionConfiguration.maxConnectionsPerHost', 6);
      this.maxTotal = limit(cc.maxTotalConnections, 'connectionConfiguration.maxTotalConnections', 64);
      trace('connection limits perHost=' + this.maxPerHost + ' total=' + this.maxTotal + ' ' + this.id);
    }
    validateRequestConfiguration(config && config.requestConfiguration, this, true);
  }
  async fetch(request) {
    if (this.closed) throw Object.assign(new Error('Session closed'),{code:1007900993});
    const cfg=this.configuration || {};
    const chain=cfg.interceptors || [];
    const next=i=>({handle: async ctx => i===chain.length ? this.send(ctx.request) : chain[i].intercept(ctx,next(i+1))});
    return next(0).handle({request,session:this});
  }
  async send(req) {
    if (this.closed) throw Object.assign(new Error('Session closed'),{code:1007900993});
    if (req.cookies || req.destination || req.cacheControl || req.connectOnly) unsupported('request extensions');
    const cfg=this.configuration || {};
    const addr=asUrl(req.url,cfg.baseAddress);
    const header=mergeHeaders(cfg.headers,req.headers);
    const opts={method:req.method,header,expectDataType:2,usingCache:false};
    this.requestVersionSelect=undefined;
    if (!['GET','HEAD','POST','PUT','DELETE','PATCH','OPTIONS'].includes(req.method)) unsupported(req.method);
    for (const c of [cfg.requestConfiguration,req.configuration]) {
      Object.assign(opts, validateRequestConfiguration(c, this, true));
    }
    if (req.transferRange) {
      const ranges=Array.isArray(req.transferRange)?req.transferRange:[req.transferRange];
      if (!ranges.length) throw new Error('Empty range');
      header.range='bytes='+ranges.map(rangeText).join(',');
    }
    if (req.content!==undefined && req.content!==null) {
      const c=req.content;
      if (typeof c==='string'||c instanceof ArrayBuffer) opts.extraData=c;
      else if (Array.isArray(c)||Object.getPrototypeOf(c)===Object.prototype) {
        opts.extraData=JSON.stringify(c);
        if (!header['content-type']) header['content-type']='application/json';
      } else unsupported('content');
    }
    const task=requireNapi('net.http').createHttp();
    let rejectCancel;
    const cancellation=new Promise((_,reject)=>{rejectCancel=reject;});
    const item={request:req,cancel:()=>rejectCancel(Object.assign(new Error('Cancelled'),{code:1007900992}))};
    this.active.add(item);
    let timer;
    if (opts.readTimeout>0) {
      timer=setTimeout(()=>rejectCancel(Object.assign(new Error('Transfer timeout'),{code:1007900028})),opts.readTimeout);
    }
    const versionSelect = this.requestVersionSelect !== undefined ? this.requestVersionSelect : this.sessionVersionSelect;
    if (versionSelect !== undefined) {
      const version = versionSelect(addr);
      // net.http can pin HTTP/1.1 and HTTP/2 only; HTTP/3, HTTP/1.0 and 'unknown' cannot be honoured.
      if (version === '2') opts.usingProtocol = requireNapi('net.http').HttpProtocol.HTTP2;
      else if (version === '1.1') opts.usingProtocol = requireNapi('net.http').HttpProtocol.HTTP1_1;
      else unsupported('transfer.httpVersionSelectCallback -> ' + version);
    }
    const started=Date.now();
    item.host=addr.hostname;
    let held=false;
    try {
      await Promise.race([this.enter(item), cancellation]);
      held=true;
      const res=await Promise.race([task.request(addr.href,opts),cancellation]);
      const raw=res.result;
      const bytes=typeof raw==='string'?raw.length:(raw&&raw.byteLength!==undefined?raw.byteLength:-1);
      trace('done '+req.method+' status='+res.responseCode+' bytes='+bytes+' ms='+(Date.now()-started)+' '+this.id);
      this.emitEvents(this.handler, req, res);
      return response(req, res, typeof this.handler.onDataReceive === 'function');
    } catch (err) {
      trace('fail '+req.method+' code='+(err&&err.code)+' ms='+(Date.now()-started)+' '+this.id);
      if (err.code===2300028) throw Object.assign(new Error('Timeout'),{code:1007900028});
      throw err;
    } finally {
      if (timer!==undefined) clearTimeout(timer);
      if (held) this.leave(item);
      this.active.delete(item);
      this.pump();
      task.destroy();
    }
  }
  get(url,destination) {return this.call('GET',url,undefined,destination);}
  post(url,content,destination) {return this.call('POST',url,content,destination);}
  put(url,content,destination) {return this.call('PUT',url,content,destination);}
  delete(url) {return this.call('DELETE',url);}
  head(url) {return this.call('HEAD',url);}
  async call(method,url,body,destination) {
    if (destination!==undefined) unsupported('destination');
    return this.fetch(new Request(url,method,undefined,body));
  }
  emitEvents(h, req, res) {
    const call = (name, args) => {
      if (typeof h[name] !== 'function') return;
      try { h[name](...args, req); } catch (e) { trace('event ' + name + ' threw ' + (e && e.message)); }
    };
    // Official ordering: status code, headers, body parts, end. net.http delivers the whole buffered response
    // at once, so body parts arrive as one chunk (not incremental; bodies over 50M are not supported here).
    // onUploadProgress / onDownloadProgress / onTimeInfo get no data from net.http and are therefore never called.
    call('onStatusCodeReceive', [res.responseCode]);
    call('onHeaderReceive', [res.header]);
    const raw = res.result;
    if (typeof h.onDataReceive === 'function') {
      if (raw instanceof ArrayBuffer) call('onDataReceive', [raw.slice(0)]);
      else if (raw !== undefined && raw !== null) trace('onDataReceive skipped: unexpected body type ' + typeof raw);
    }
    call('onDataEnd', []);
  }
  notify(name) {
    const cb=this.listener && this.listener[name];
    if (typeof cb!=='function') return;
    try { cb(); } catch (e) { trace('listener '+name+' threw '+(e && e.message)); }
  }
  cancel(req) {
    let cancelled=0;
    for (const t of this.active) {
      if (!req || req===t.request || (Array.isArray(req)&&req.includes(t.request))) {
        cancelled++;
        const cb = this.handler && this.handler.onCanceled;
        if (!this.closed && typeof cb === 'function') {
          try { cb(t.request); } catch (e) { trace('event onCanceled threw ' + (e && e.message)); }
        }
        t.cancel();
      }
    }
    if (cancelled>0) this.notify('onCanceled');
  }
  close() {this.closed=true;this.cancel();this.notify('onClosed');}
  enter(item) {
    this.waiting.push(item);
    return new Promise((resolve) => { item.enterResolve = resolve; this.pump(); });
  }
  pump() {
    // Official semantics: a request may start when its host is under maxConnectionsPerHost and the session is
    // under maxTotalConnections. A request blocked by its own host's cap must not block requests to other hosts.
    const stillWaiting = [];
    for (const w of this.waiting) {
      if (!this.active.has(w)) continue;
      let total = 0, perHost = 0;
      for (const t of this.active) {
        if (!t.held) continue;
        total++;
        if (t.host === w.host) perHost++;
      }
      if (total >= this.maxTotal || perHost >= this.maxPerHost) { stillWaiting.push(w); continue; }
      w.held = true;
      w.enterResolve();
    }
    this.waiting = stillWaiting;
  }
  leave(item) { item.held = false; }
}
export default {Request,createSession:config=>new Session(config)};
