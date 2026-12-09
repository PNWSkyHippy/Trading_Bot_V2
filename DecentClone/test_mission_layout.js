'use strict';
const assert = require('assert');
const { resolve } = require('./mission_layout');
const { parseEditor } = require('./mission_layout');
for (const count of [1, 2, 3, 20, 2000]) {
    const graph = Array.from({ length: count }, (_, i) => [i - 1, i + 1].filter(j => j >= 0 && j < count));
    const layout = resolve(count, graph, {}, 512);
    assert.deepStrictEqual(layout, resolve(count, graph, {}, 512));
    for (const index of [...Object.values(layout.captains), layout.bossSegment, layout.exitSegment, ...layout.checkpoints.map(p => p.segmentIndex)]) {
        assert(index >= 0 && index < count);
    }
    assert.strictEqual(layout.reachable.length, count);
}
// Storage order deliberately differs from travel order, with a disconnected island.
const graph = [[4], [], [4, 3], [2], [0, 2]];
const layout = resolve(5, graph, { captains: { crimson: 1, cobalt: 2 }, bossSegment: 1, exitSegment: 3,
    checkpoints: [{ id: 'entry', segmentIndex: 4 }, { id: 'entry', segmentIndex: 1 }] });
assert.deepStrictEqual(layout.reachable, [0, 4, 2, 3]);
assert.strictEqual(layout.bossSegment, 3);
assert.strictEqual(layout.exitSegment, 3);
assert.strictEqual(layout.captains.cobalt, 2);
assert.notStrictEqual(layout.captains.crimson, 1);
assert.strictEqual(layout.checkpoints.length, 1);
assert(layout.warnings.length >= 3);
assert.throws(() => resolve(0, []));
assert.throws(() => resolve(2001, []));
assert.deepStrictEqual(parseEditor({ crimson: '1', bossSegment: '5', checkpoints: '2, 4' }, 5),
    { captains: { crimson: 0 }, bossSegment: 4, checkpoints: [{ id: 'checkpoint-1', segmentIndex: 1 }, { id: 'checkpoint-2', segmentIndex: 3 }] });
for (const value of ['0', '-1', '1.5', '6', 'oops']) assert.throws(() => parseEditor({ amber: value }, 5));
assert.throws(() => parseEditor({ checkpoints: '1,,2' }, 5));
assert.deepStrictEqual(parseEditor({}, 5), { captains: {}, checkpoints: [] });
console.log('Mission layout: tiny/large maps, stable placement, travel order, unreachable overrides and checkpoint identifiers passed.');
