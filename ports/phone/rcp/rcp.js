// OpenHarmony Ark runtime module. All network IO is owned by the calling app.
let sequence = 0;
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
function response(req, res) {
  const body = res.result;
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
    check(config, ['baseAddress','headers','requestConfiguration','interceptors']);
    this.id = 'session-' + (++sequence);
    this.configuration = config;
    this.active = new Set();
    this.closed = false;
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
    if (!['GET','HEAD','POST','PUT','DELETE','PATCH','OPTIONS'].includes(req.method)) unsupported(req.method);
    for (const c of [cfg.requestConfiguration,req.configuration]) {
      check(c,['transfer']);
      const transfer=c?.transfer;
      check(transfer,['timeout']);
      const t=transfer?.timeout;
      check(t,['connectMs','transferMs']);
      if (t?.connectMs!==undefined) opts.connectTimeout=t.connectMs;
      if (t?.transferMs!==undefined) opts.readTimeout=t.transferMs;
    }
    if (req.transferRange) {
      const ranges=Array.isArray(req.transferRange)?req.transferRange:[req.transferRange];
      if (!ranges.length) throw new Error('Empty range');
      header.range='bytes='+ranges.map(rangeText).join(',');
    }
    if (req.content!==undefined) {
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
    try {
      const res=await Promise.race([task.request(addr.href,opts),cancellation]);
      return response(req,res);
    } catch (err) {
      if (err.code===2300028) throw Object.assign(new Error('Timeout'),{code:1007900028});
      throw err;
    } finally {
      if (timer!==undefined) clearTimeout(timer);
      this.active.delete(item);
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
  cancel(req) {
    for (const t of this.active) {
      if (!req || req===t.request || (Array.isArray(req)&&req.includes(t.request))) t.cancel();
    }
  }
  close() {this.closed=true;this.cancel();}
}
export default {Request,createSession:config=>new Session(config)};
