'use strict';
const assert = require('assert');
const fs = require('fs');
const vm = require('vm');
const html = fs.readFileSync(`${__dirname}/index.html`, 'utf8');
const source = html.match(/        async function prepareMapTextures\(map\) {[\s\S]*?\n        }/)[0];
async function run() {
    let active = 0, peak = 0, loads = 0, decodes = 0;
    const pending = [];
    const cache = new Map();
    const context = { preparedWallImages: cache, AstralShell: { status() {} },
        getWallTextureEntry: id => ({ path: id }), setTimeout, clearTimeout,
        Image: class {
            set src(path) {
                this.path = path; loads++; active++; peak = Math.max(peak, active);
                pending.push((fail = false) => {
                    active--;
                    if (fail) this.onerror(); else this.onload();
                });
            }
            async decode() { decodes++; }
        }
    };
    vm.createContext(context); vm.runInContext(source, context);
    const flush = async () => { for (let i = 0; i < 8; i++) await Promise.resolve(); };
    const map = { segments: ['a', 'b', 'c', 'd', 'a'].map(wallTextureId => ({ wallTextureId })) };
    const prepared = context.prepareMapTextures(map);
    assert.strictEqual(pending.length, 3);
    pending.shift()(); await flush();
    assert.strictEqual(loads, 4);
    while (pending.length) { pending.shift()(); await flush(); }
    await prepared;
    assert.strictEqual(peak, 3); assert.strictEqual(decodes, 4);
    await context.prepareMapTextures(map);
    assert.strictEqual(loads, 4, 'Cached textures must not reload/decode');
    cache.clear();
    let settled = false;
    const failed = context.prepareMapTextures(map).then(() => assert.fail('Expected failure'), e => {
        settled = true; assert.match(e.message, /Texture unavailable/);
    });
    pending.shift()(true); await flush();
    assert.strictEqual(settled, false, 'Failure must await the other active workers');
    assert.strictEqual(pending.length, 2, 'Failure must stop dequeuing new work');
    while (pending.length) { pending.shift()(); await flush(); }
    await failed;
    assert.strictEqual(active, 0);
    const retried = context.prepareMapTextures(map);
    while (pending.length) { pending.shift()(); await flush(); }
    await retried;
    assert.strictEqual(cache.size, 4);
    console.log('Texture preparation: concurrency limit, unique paths, reuse, settled failure and retry passed.');
}
run().catch(error => { console.error(error); process.exitCode = 1; });
