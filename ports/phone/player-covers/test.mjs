import assert from 'node:assert/strict';
import {readFile} from 'node:fs/promises';

let calls = 0, destroyed = 0, options;
globalThis.requireNapi = name => {
  if (name === 'url') return {URL};
  if (name === 'hilog') return {info() {}};
  assert.equal(name, 'net.http');
  return {createHttp: () => ({
    async request(url, opts) {
      calls++;
      options = opts;
      return {responseCode: 200, header: {}, result: new ArrayBuffer(18)};
    },
    destroy() { destroyed++; },
  })};
};
const src = await readFile(new URL('./rcp.js', import.meta.url));
const {default: rcp} = await import('data:text/javascript;base64,' + src.toString('base64'));
const session = rcp.createSession({});
const url = 'https://example.com/image';
for (const body of [null, undefined]) {
  const reply = await session.fetch(new rcp.Request(url, 'GET', {}, body));
  assert.equal(reply.body.byteLength, 18);
  assert.equal(options.method, 'GET');
  assert.equal('extraData' in options, false);
}
for (const content of ['', new ArrayBuffer(12), {a: 0}]) {
  await session.fetch(new rcp.Request(url, 'POST', {}, content));
  assert.equal(options.extraData, content.a === 0 ? '{"a":0}' : content);
}
await assert.rejects(session.fetch(new rcp.Request(url, 'GET', {}, null, undefined,
  undefined, {security: {}})), {code: 801});
assert.equal(calls, 5);
assert.equal(destroyed, 5);
session.close();
console.log('GET null/undefined, POST string/binary/JSON, rejection and cleanup passed');
