'use strict';
const assert = require('assert');
const fs = require('fs');
const vm = require('vm');
const Sim = require('./space_sim');
let draws = 0, disposals = 0, combatTicks = 0, failDraw = false, last;
const document = { pointerLockElement: null, addEventListener() {}, body: { classList: { add() {}, remove() {} }, append() {} },
    createElement(tag) { return { tag, append() {}, remove() {}, addEventListener() {}, setAttribute() {} }; } };
const host = { document, innerWidth: 1280, innerHeight: 720,
    AstralSpaceSim: { ...Sim, tick() { combatTicks++; } },
    AstralShell: { isPaused: () => false, mode: () => 'opening', status() {}, menu() { host.AstralSpaceView.stop(); } },
    AstralSpaceRenderer: { create() { return { draw(state) { if (failDraw) throw Error('Lost context'); draws++; last = structuredClone(state.position); }, dispose() { disposals++; } }; } },
    addEventListener() {} };
vm.runInNewContext(fs.readFileSync(require.resolve('./space_view'), 'utf8'), { window: host, structuredClone });
host.AstralSpaceView.preview(); const first = { ...last };
for (let frame = 0; frame < 100; frame++) host.AstralSpaceView.tick(0.05);
assert(draws > 100); assert.notDeepStrictEqual(last, first); assert.strictEqual(combatTicks, 0);
assert.strictEqual(host.AstralSpaceView.snapshot(), null); assert.strictEqual(host.AstralSpaceView.progression(), null);
host.AstralSpaceView.stop(); assert.strictEqual(disposals, 1); assert.strictEqual(host.AstralSpaceView.isActive(), false);
host.AstralSpaceView.preview(); failDraw = true; host.AstralSpaceView.tick(0.05);
assert.strictEqual(host.AstralSpaceView.isActive(), false); assert.strictEqual(disposals, 2);
console.log('Space preview: scripted orbit draws without combat, no save/progression snapshot, cleanup and graphics-failure fallback passed.');
