'use strict';
const assert = require('assert');
const createShell = require('./game_shell');
const nodes = new Map(), frames = [], notes = [];
let context, constructions = 0;
function node(id) {
    if (!nodes.has(id)) nodes.set(id, { value: '0', dataset: {}, handlers: {},
        addEventListener(type, action) { this.handlers[type] = action; }, setAttribute() {}, focus() {} });
    return nodes.get(id);
}
function gain() { return { gain: { value: 0, setValueAtTime(value) { this.value = value; },
    linearRampToValueAtTime() {}, exponentialRampToValueAtTime() {} }, connect() {}, disconnect() {} }; }
class AudioContext {
    constructor() { constructions++; context = this; this.currentTime = 0; this.state = 'suspended'; }
    async resume() { this.state = 'running'; }
    createGain() { return gain(); }
    createOscillator() {
        const oscillator = { frequency: { value: 0 }, connect() {}, disconnect() { this.disconnected = true; },
            start(time) { this.startTime = time; }, stop(time) { if (time === undefined) { this.stopped = true; this.onended?.(); } } };
        notes.push(oscillator); return oscillator;
    }
}
async function run() {
    createShell({ performance: { now: () => 0 }, document: { getElementById: node,
        body: { classList: { toggle() {} } } }, AudioContext,
        addEventListener() {}, requestAnimationFrame(callback) { frames.push(callback); } });
    assert.strictEqual(constructions, 0, 'audio must wait for user action');
    const click = node('shell-music').handlers.click;
    node('shell-volume').value = '25'; node('shell-volume').handlers.input();
    assert.strictEqual(constructions, 0, 'volume input cannot enable audio without a music gesture');
    node('shell-volume').value = '50'; node('shell-volume').handlers.input();
    await Promise.all([click(), click()]);
    assert.strictEqual(constructions, 1);
    assert.strictEqual(node('shell-music').textContent, 'Music: on', 'concurrent clicks do not reverse pending enable');
    assert.strictEqual(context.master.gain.value, 0.11, 'default volume preserves original loudness');
    for (const [value, expected] of [['0', 0], ['25', 0.055], ['100', 0.22], ['200', 0.22], ['-20', 0], ['invalid', 0.11]]) {
        node('shell-volume').value = value; node('shell-volume').handlers.input();
        assert.strictEqual(context.master.gain.value, expected);
    }
    const signatures = new Set();
    for (let theme = 0; theme < 5; theme++) {
        const previous = notes.slice();
        node('shell-theme').value = String(theme); node('shell-theme').handlers.change();
        assert(previous.every(note => note.stopped), 'theme changes stop old notes');
        const offset = notes.length;
        frames.shift()();
        context.currentTime += 0.55; frames.shift()();
        signatures.add(notes.slice(offset).map(note => `${note.type}:${note.frequency.value.toFixed(2)}`).join(','));
    }
    assert.strictEqual(signatures.size, 5, 'five arrangements produce distinct sequences');
    await click(); assert.strictEqual(context.master.gain.value, 0, 'mute immediately silences scheduled notes');
    node('shell-volume').value = '100'; node('shell-volume').handlers.input();
    assert.strictEqual(context.master.gain.value, 0, 'changing volume cannot unmute');
    const before = notes.length; frames.shift()(); assert.strictEqual(notes.length, before);
    await click(); context.currentTime += 600;
    frames.shift()(); assert(notes.length - before <= 2, 'long suspension cannot schedule a backlog');
    node('shell-theme').value = 'invalid'; node('shell-theme').handlers.change(); frames.shift()();
    console.log('Music: gesture gate, serialized enable, five distinct themes, active-note cleanup, immediate mute and bounded scheduling passed.');
}
run().catch(error => { console.error(error); process.exitCode = 1; });
