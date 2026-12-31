import assert from 'node:assert/strict';
import { readFile } from 'node:fs/promises';
const source = await readFile(new URL('hdsbasecomponent.js', import.meta.url), 'utf8');
const calls = [];
globalThis.Tabs = class {
    static create(options) { calls.push(options.index); }
    static onChange(fn) { fn(2); }
    static pop() { calls.push('pop'); }
};
try {
    const mod = await import('data:text/javascript,' + encodeURIComponent(source));
    const tabs = mod.default.HdsTabs;
    assert.equal(tabs, mod.HdsTabs);
    assert.notEqual(tabs, globalThis.Tabs);
    tabs.create({index: 1});
    tabs.onChange(index => calls.push(index));
    tabs.barFloatingStyle({});
    tabs.pop();
    assert.deepEqual(calls, [1, 2, 'pop']);
    assert.equal(globalThis.Tabs.barFloatingStyle, undefined);
} finally {
    delete globalThis.Tabs;
}
console.log('ArkUI tab delegation passed');
