import assert from 'node:assert/strict';
import { readFile } from 'node:fs/promises';

async function moduleFrom(name) {
    const text = await readFile(new URL(name + '.js', import.meta.url), 'utf8');
    return await import('data:text/javascript,' + encodeURIComponent(text));
}

const map = (await moduleFrom('map')).default;
const common = (await moduleFrom('mapCommon')).default;
const component = await moduleFrom('MapComponent');
const a = { latitude: 0, longitude: 0 };
const b = { latitude: 0, longitude: 1 };
assert.equal(map.calculateDistance(a, a), 0);
assert.ok(Math.abs(map.calculateDistance(a, b) - 111195) < 1);
assert.equal(map.calculateDistance(a, b), map.calculateDistance(b, a));
assert.ok(map.calculateDistance({ ...a, longitude: 179.9 }, { ...a, longitude: -179.9 }) < 22300);
assert.equal(common.MapType.NONE, 1);
assert.equal(common.CoordinateType.WGS84, 0);
assert.throws(() => map.convertCoordinateSync(0, 1, a), { code: 801 });
await assert.rejects(map.convertCoordinate(0, 1, a), { code: 801 });
await assert.rejects(map.rectifyCoordinate(null, [a]), { code: 801 });
assert.equal(typeof component.MapComponent, 'function');
assert.deepEqual(Object.keys(component), ['MapComponent']);
assert.throws(() => new component.MapComponent(), { code: 801 });
assert.throws(() => component.MapComponent(), { code: 801 });
console.log('Local map calculations, unsupported operations and the map component stub passed');
