import assert from 'node:assert/strict';
import { readFile } from 'node:fs/promises';
async function load(name) {
    const src = await readFile(new URL(name + '.js', import.meta.url), 'utf8');
    return import('data:text/javascript,' + encodeURIComponent(src));
}
const {default: a} = await load('authentication');
const provider = new a.HuaweiIDProvider();
const controller = new a.AuthenticationController();
const unsupported = {name: 'BusinessError', code: 1001500004};
for (const type of ['LoginWithHuaweiIDRequest', 'AuthorizationWithHuaweiIDRequest', 'CancelAuthorizationRequest']) {
    const request = provider['create' + type]();
    assert.ok(request instanceof a[type]);
    request.state = 'local';
    assert.equal(provider['create' + type]().state, undefined);
    await assert.rejects(controller.executeRequest(request), unsupported);
    let called = 0;
    assert.equal(controller.executeRequest(request, (err, response) => {
        assert.equal(err.code, a.AuthenticationErrorCode.UNSUPPORTED);
        assert.equal(response, undefined);
        called++;
    }), undefined);
    assert.equal(called, 0);
    await Promise.resolve();
    assert.equal(called, 1);
}
await assert.rejects(provider.getHuaweiIDState({}), unsupported);
await assert.rejects(provider.getMobileNumberConsistency({}), unsupported);
const h = await load('hdsmaterial');
assert.equal(h.default.hdsMaterial, h.hdsMaterial);
assert.equal(h.hdsMaterial.MaterialLevel.ADAPTIVE, 10);
assert.equal(h.hdsMaterial.MaterialType[101], 'IMMERSIVE');
h.hdsMaterial.getSystemMaterialTypes().push(101);
assert.deepEqual(h.hdsMaterial.getSystemMaterialTypes(), [0]);
console.log('Account errors and HDS fallback passed');
