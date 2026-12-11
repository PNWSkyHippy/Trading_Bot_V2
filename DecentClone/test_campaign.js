'use strict';
(async () => {
const assert = require('assert');
const fs = require('fs');
const path = require('path');
const campaign = require('./campaign.js');
let state = campaign.stage();
const labels = [], counts = { galaga: [], gullet: [], defender: [] };
while (!state.complete) {
    const info = campaign.describe(state);
    labels.push(info.label);
    if (info.kind === 'bonus') counts[info.bonus].push(info.difficulty);
    state = campaign.next(state);
}
assert.strictEqual(labels.length, 90);
assert.deepStrictEqual(labels.slice(0, 7), ['1a', '1b', '1c', '2a', '2b', '2c', '3a']);
assert.strictEqual(labels[89], '30c');
assert.throws(() => campaign.next(state), /already complete/);
for (const tiers of Object.values(counts)) assert.deepStrictEqual(tiers, [1,2,3,4,5,6,7,8,9,10]);
for (const bad of [0, 31, -1, NaN, 1.5, '1']) assert.throws(() => campaign.stage(bad));
assert.throws(() => campaign.stage(1, 'd'));
assert.throws(() => campaign.validateConfig({ version: 2, tunnels: [] }));
const cryptoFiles = require('./crypto_files')(require('crypto').webcrypto);
const config = campaign.validateConfig(JSON.parse(await cryptoFiles.openCampaign(fs.readFileSync(path.join(__dirname, 'data/campaign.json'), 'utf8'), require('./campaign_trust'))));
const badConfig = structuredClone(config);
badConfig.tunnels[0].path = 'data/../secret.json';
assert.throws(() => campaign.validateConfig(badConfig));
let previousSize = 0;
for (let chapter = 1; chapter <= 30; chapter++) {
    const map = JSON.parse(fs.readFileSync(path.join(__dirname, config.tunnels[chapter - 1].path)));
    assert.deepStrictEqual(map, campaign.generateTunnel(chapter), 'Generated assets must reproduce exactly');
    const elevations = new Set(map.segments.flatMap(seg => [seg.from.y, seg.to.y]));
    assert.strictEqual(elevations.size === 1, chapter === 1, 'only introductory sector remains flat');
    assert(map.segments.every(seg => Math.abs(seg.forward.y) <= 0.4), 'ramps stay below 24 degrees');
    if (chapter > 1) {
        assert(map.segments.some(seg => seg.forward.y > 0));
        assert(map.segments.some(seg => seg.forward.y < 0));
    }
    const size = map.generator.width * map.generator.height;
    assert(size >= previousSize, 'Map size must not decrease');
    previousSize = size;
    const key = p => `${p.x},${p.y},${p.z}`;
    const adjacency = new Map();
    for (const seg of map.segments) {
        const from = key(seg.from), to = key(seg.to);
        if (!adjacency.has(from)) adjacency.set(from, []);
        if (!adjacency.has(to)) adjacency.set(to, []);
        adjacency.get(from).push(to); adjacency.get(to).push(from);
        for (const axis of ['forward', 'right', 'down']) assert(Math.abs(Math.hypot(...Object.values(seg[axis])) - 1) < 1e-12);
        for (const axis of ['x', 'y', 'z']) assert(Math.abs(seg.to[axis] - seg.from[axis] - seg.forward[axis] * seg.length) < 1e-9);
        const dot = (a, b) => a.x * b.x + a.y * b.y + a.z * b.z;
        assert(Math.abs(dot(seg.forward, seg.right)) < 1e-12);
        assert(Math.abs(dot(seg.forward, seg.down)) < 1e-12);
        assert(Math.abs(dot(seg.right, seg.down)) < 1e-12);
        assert(seg.down.y > 0, 'consistent down direction on ramps and reverse stash entrances');
    }
    const reached = new Set([key(map.segments[0].from)]), queue = [...reached];
    for (let i = 0; i < queue.length; i++) {
        for (const other of adjacency.get(queue[i])) if (!reached.has(other)) { reached.add(other); queue.push(other); }
    }
    assert.strictEqual(reached.size, adjacency.size, 'Every corridor must be reachable');
    assert.strictEqual(reached.size, map.generator.width * map.generator.height + map.mission.stashSegments.length);
    for (const index of [...Object.values(map.mission.captains), map.mission.bossSegment,
        map.mission.exitSegment, ...map.mission.checkpoints.map(c => c.segmentIndex), ...map.mission.stashSegments]) {
        assert(Number.isInteger(index) && index >= 0 && index < map.segments.length);
    }
    assert.strictEqual(new Set(Object.values(map.mission.captains)).size, 3);
    assert.strictEqual(new Set(map.mission.checkpoints.map(c => c.segmentIndex)).size, 4);
    assert.strictEqual(map.sentries.length, campaign.difficulty(chapter).guards);
    assert.strictEqual(map.rocketCaches.length, campaign.difficulty(chapter).loot);
    assert(map.mission.stashSegments.length >= 1 && map.mission.stashSegments.length <= 8);
    for (const index of map.mission.stashSegments) {
        const room = map.segments[index];
        assert(room.rectRoom && room.roomWidth > 2 * map.radius && room.roomHeight > 2 * map.radius);
        assert.strictEqual(room.capStart, false); assert.strictEqual(room.capEnd, true);
        const parent = map.segments.find((seg, i) => i !== index &&
            (key(seg.to) === key(room.from) || key(seg.from) === key(room.from)));
        assert(parent, 'stash entrance shares a reachable corridor endpoint');
        assert.strictEqual(key(parent.to) === key(room.from) ? parent.capEnd : parent.capStart, false);
        assert(map.rocketCaches.some(cache => cache.segmentIndex === index), 'every stash room has loot');
    }
    for (const cache of map.rocketCaches) {
        const segment = map.segments[cache.segmentIndex];
        const along = (cache.point.x - segment.from.x) * segment.forward.x + (cache.point.y - segment.from.y) * segment.forward.y + (cache.point.z - segment.from.z) * segment.forward.z;
        assert(along > 0 && along < segment.length, 'loot is inside the actual room length');
    }
    for (const guard of map.sentries) {
        assert(guard.spawn.segmentIndex > 0 && guard.spawn.segmentIndex < map.segments.length);
        assert(reached.has(key(map.segments[guard.spawn.segmentIndex].from)));
        const segment = map.segments[guard.spawn.segmentIndex];
        for (const axis of ['x', 'y', 'z']) assert(Math.abs(guard.spawn.point[axis] - segment.from[axis] - segment.forward[axis] * segment.length * guard.spawn.segmentT) < 1e-9);
    }
    for (const cache of map.rocketCaches) {
        const segment = map.segments[cache.segmentIndex];
        const offset = { x: cache.point.x - segment.from.x, y: cache.point.y - segment.from.y, z: cache.point.z - segment.from.z };
        for (const basis of [segment.right, segment.down]) assert(Math.abs(offset.x * basis.x + offset.y * basis.y + offset.z * basis.z) < 1e-9, 'loot follows 3D room centerline');
    }
}
console.log('Campaign: 90 stages, ten tiers per bonus, invalid states/paths rejected, all thirty maps reproducible and connected.');

})().catch(error => { console.error(error); process.exitCode = 1; });
