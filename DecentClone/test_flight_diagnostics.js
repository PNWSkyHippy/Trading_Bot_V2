'use strict';
const assert = require('assert');
const create = require('./flight_diagnostics');
let now = 0, listener;
const output = { textContent: '' }, panel = { open: false, addEventListener(type, callback) { assert.strictEqual(type, 'toggle'); listener = callback; } };
const meter = create({ performance: { now: () => now }, document: { getElementById: id => id === 'flight-diagnostics' ? panel : output } });
const first = meter.start('load'); now = 10; const second = meter.start('load'); now = 20;
meter.finish(second); now = 50; meter.finish(first); meter.ready();
assert.deepStrictEqual(meter.snapshot().phases.load, { count: 2, totalMs: 60, lastMs: 50 });
assert.strictEqual(meter.snapshot().readyMs, 50);
meter.frame('tunnel');
for (let i = 0; i < 300; i++) { now += 20; meter.frame('tunnel'); }
const tunnel = meter.snapshot().modes.tunnel;
assert.deepStrictEqual(tunnel, { samples: 240, fps: 50, p95Ms: 20, maxMs: 20 });
assert.strictEqual(output.textContent, '', 'collapsed panel does no DOM updates');
now += 90000; meter.frame(null); now += 90000; meter.frame('tunnel');
assert.deepStrictEqual(meter.snapshot().modes.tunnel, tunnel, 'paused edge excluded');
now += 90000; meter.frame('tunnel', false); now += 90000; meter.frame('tunnel');
assert.deepStrictEqual(meter.snapshot().modes.tunnel, tunnel, 'hidden edge excluded');
now += 90000; meter.frame('space'); now += 40; meter.frame('space');
assert.deepStrictEqual(meter.snapshot().modes.space, { samples: 1, fps: 25, p95Ms: 40, maxMs: 40 });
const before = meter.snapshot(); now = NaN; meter.frame('space'); meter.finish({ label: 'bad', at: 1 });
assert.deepStrictEqual(meter.snapshot(), before);
now = 100; meter.finish({ label: 'backward', at: 101 }); assert(!meter.snapshot().phases.backward);
for (let i = 0; i < 50; i++) { const token = meter.start(`phase${i}`); now++; meter.finish(token); now++; meter.frame(`mode${i}`); }
assert.strictEqual(Object.keys(meter.snapshot().phases).length, 16);
assert.strictEqual(Object.keys(meter.snapshot().modes).length, 8);
panel.open = true; listener();
assert(output.textContent.includes('Navigation to ready: 50 ms'));
assert(output.textContent.includes('50.0 FPS'));
assert(output.textContent.includes('not CPU/GPU render timings'));
const headless = create({ performance: { now: () => 0 } }); headless.frame('tunnel'); headless.ready();
let cpuClock = 0;
const callbackMeter = create({ performance: { now: () => cpuClock } });
for (let i = 0; i < 300; i++) {
    cpuClock = i * 1000;
    const token = callbackMeter.frame('opening'); cpuClock += 4; callbackMeter.finishFrame(token);
}
const measured = callbackMeter.snapshot().modes.opening;
assert.strictEqual(measured.fps, 1);
assert.deepStrictEqual(measured.callback, { samples: 240, meanMs: 4, p95Ms: 4, maxMs: 4 });
assert.strictEqual(callbackMeter.frame(null), undefined); callbackMeter.finishFrame(null);
const html = require('fs').readFileSync(require.resolve('./index.html'), 'utf8');
assert(html.includes('finally { AstralShell.diagnostics?.finishFrame(diagnosticFrame); }'), 'callback timer closes on early return/error');
console.log('Flight diagnostics: bounded samples/phases/modes, independent overlapping timers, real clock, paused/hidden/mode edges, invalid clocks and expanded-only text rendering passed.');
