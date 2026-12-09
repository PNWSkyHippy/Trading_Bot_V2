'use strict';
const assert = require('assert');
const fs = require('fs');
const vm = require('vm');
const Sim = require('./space_sim');
const source = fs.readFileSync(require.resolve('./space_renderer.js'), 'utf8');
function harness(failure = '') {
    const live = new Set(), deleted = new Set();
    let buffers = 0, draws = 0;
    const allocate = kind => { const object = { kind }; live.add(object); return object; };
    const release = object => {
        assert(live.has(object), 'resource must be deleted exactly once');
        live.delete(object); deleted.add(object);
    };
    const gl = {
        VERTEX_SHADER: 1, FRAGMENT_SHADER: 2, COMPILE_STATUS: 3, LINK_STATUS: 4,
        createShader(type) { return failure === 'shader-null' ? null : Object.assign(allocate('shader'), { type }); },
        shaderSource() {}, compileShader() {},
        getShaderParameter(shader) { return !(failure === 'fragment' && shader.type === 2); },
        getShaderInfoLog() { return 'test compile failure'; }, deleteShader: release,
        createProgram() { return failure === 'program-null' ? null : allocate('program'); },
        attachShader() {}, linkProgram() {}, getProgramParameter() { return failure !== 'link'; },
        getProgramInfoLog() { return 'test link failure'; }, deleteProgram: release,
        getAttribLocation() { return 0; }, getUniformLocation() { return {}; },
        createBuffer() { buffers++; return failure === 'buffer-null' && buffers === 3 ? null : allocate('buffer'); },
        deleteBuffer: release, bindBuffer() {},
        bufferData() { if (failure === 'upload' && buffers === 2) throw new Error('test upload failure'); },
        isContextLost() { return failure === 'context-lost'; },
        viewport() {}, clearColor() {}, clear() {}, enable() {}, depthFunc() {}, useProgram() {},
        enableVertexAttribArray() {}, uniform3f() {}, uniform1f() {}, vertexAttribPointer() {},
        drawArrays() { draws++; }
    };
    const canvas = { width: 0, height: 0, getContext() { return failure === 'no-context' ? null : gl; } };
    const window = { AstralSpaceSim: Sim };
    vm.runInNewContext(source, { window });
    return { create: () => window.AstralSpaceRenderer.create(canvas, Sim.sector(1)), live, deleted, draws: () => draws };
}
for (const failure of ['no-context', 'shader-null', 'fragment', 'program-null', 'link', 'buffer-null', 'upload']) {
    const test = harness(failure);
    assert.throws(test.create, /WebGL|allocate|shader|program|upload/);
    assert.strictEqual(test.live.size, 0, `${failure} leaked graphics resources`);
}
const normal = harness(), renderer = normal.create();
const state = Sim.create(1, Sim.progression({}));
renderer.draw(state, 1280, 720);
assert.strictEqual(normal.draws(), 4);
assert.strictEqual(normal.live.size, 5, 'one program and four buffers');
renderer.dispose(); renderer.dispose();
assert.strictEqual(normal.live.size, 0);
assert.throws(() => renderer.draw(state, 1280, 720), /disposed/);
const lost = harness('context-lost'), lostRenderer = lost.create();
assert.throws(() => lostRenderer.draw(state, 1280, 720), /context was lost/);
lostRenderer.dispose(); assert.strictEqual(lost.live.size, 0);
console.log('Space renderer: initialization failures release owned resources; draw, context loss and repeated disposal passed. Actual GPU rendering remains a browser check.');
