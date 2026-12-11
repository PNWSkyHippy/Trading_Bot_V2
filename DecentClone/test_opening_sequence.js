'use strict';
const assert = require('assert');
const createShell = require('./game_shell');
let time = 1000;
const nodes = new Map(), frames = [], shots = [];
function node(id) {
    if (!nodes.has(id)) nodes.set(id, { dataset: {}, addEventListener() {}, focus() {} });
    return nodes.get(id);
}
const shell = createShell({ performance: { now: () => time }, document: { getElementById: node,
    body: { classList: { toggle() {} } } }, addEventListener() {}, requestAnimationFrame: callback => frames.push(callback) });
let stopped = 0;
shell.attach({ preview: shot => shots.push(shot), stopPreview: () => stopped++, pause() {} });
shell.setReady();
for (let shot = 0; shot < 5; shot++) {
    time = 1000 + shot * 5000; frames.shift()();
    assert.strictEqual(shots.at(-1), shot);
    assert(node('shell-briefing').textContent.length > 30);
    assert.strictEqual(node('shell-guide').hidden, true);
}
assert.strictEqual(node('shell-shot').textContent, 'BEYOND THE BLOCKADE');
time = 26000; frames.shift()();
assert.strictEqual(shell.mode(), 'menu'); assert.strictEqual(stopped, 1);
assert.strictEqual(node('shell-guide').hidden, false); assert.strictEqual(shell.hasSession(), false);
assert.strictEqual(shell.isPaused(), true);
console.log('Opening sequence: five shots/briefings including space, 25-second menu handoff, guide visibility, cleanup and no live session passed.');
